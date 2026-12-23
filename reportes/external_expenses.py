import json
import re
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from dashboard.models import ReportExpense


EXTERNAL_SOURCE = 'comprobaciones_viaje'
VALID_CATEGORIES = {choice[0] for choice in ReportExpense.CATEGORY_CHOICES}


class ExternalExpensesError(Exception):
    """Error controlado al consultar o procesar comprobaciones externas."""


def resolve_endpoint_url(base_url=None, filters=None):
    """Construye y valida la URL completa hacia /api/v1/comprobaciones-viaje/."""
    raw_base = (base_url or getattr(settings, 'EXTERNAL_EXPENSES_API_BASE_URL', '') or '').strip().rstrip('/')
    if not raw_base:
        raise ExternalExpensesError(
            'Falta la URL base del otro sistema (por ejemplo https://sistema.empresa.com o http://192.168.x.x:8000). '
            'Captúrala arriba o configúrala en EXTERNAL_EXPENSES_API_BASE_URL dentro de .env.'
        )

    parsed = urllib.parse.urlparse(raw_base)
    if parsed.scheme not in ('http', 'https') or not parsed.netloc:
        raise ExternalExpensesError(
            'La URL base del sistema externo debe incluir http:// o https:// y un host válido.'
        )

    path = (getattr(settings, 'EXTERNAL_EXPENSES_API_PATH', '') or '/api/v1/comprobaciones-viaje/').strip()
    if not path.startswith('/'):
        path = f'/{path}'

    # Si ya pegaron la ruta completa en el campo base, evitar duplicarla.
    base_path = parsed.path.rstrip('/')
    if base_path.endswith(path.rstrip('/')):
        full_base = raw_base
    else:
        full_base = f'{raw_base}{path}'

    query_params = {
        k: str(v).strip()
        for k, v in (filters or {}).items()
        if v is not None and str(v).strip()
    }
    if not query_params:
        return full_base
    sep = '&' if '?' in full_base else '?'
    return f'{full_base}{sep}{urllib.parse.urlencode(query_params)}'


def _extract_records(payload):
    """Extrae la lista de comprobaciones desde distintos formatos estándar de API."""
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        raise ExternalExpensesError('La API externa devolvió un JSON no compatible (se esperaba lista u objeto).')

    for key in ('results', 'data', 'items', 'comprobaciones', 'comprobaciones_viaje', 'records'):
        val = payload.get(key)
        if isinstance(val, list):
            return val
    if isinstance(payload.get('data'), dict):
        for key in ('results', 'items', 'comprobaciones', 'records'):
            val = payload['data'].get(key)
            if isinstance(val, list):
                return val

    raise ExternalExpensesError(
        'No se encontró una lista de comprobaciones en la respuesta JSON de la API externa.'
    )


def _pick_first(raw, keys):
    for key in keys:
        if key in raw and raw[key] not in (None, ''):
            return raw[key]
    return None


def _extract_person(value):
    if not value:
        return None
    if isinstance(value, dict):
        return str(_pick_first(value, ('name', 'nombre', 'full_name', 'username', 'email')) or '').strip() or None
    return str(value).strip() or None


def _parse_amount(value):
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value.quantize(Decimal('0.01'))
    cleaned = re.sub(r'[^0-9.-]', '', str(value).replace(',', ''))
    if not cleaned:
        return None
    try:
        return Decimal(cleaned).quantize(Decimal('0.01'))
    except (InvalidOperation, ValueError):
        return None


def _parse_expense_date(value):
    if not value:
        return timezone.localdate()
    text = str(value).strip()
    parsed_dt = parse_datetime(text)
    if parsed_dt:
        if timezone.is_aware(parsed_dt):
            parsed_dt = timezone.localtime(parsed_dt)
        return parsed_dt.date()
    parsed_d = parse_date(text[:10])
    if parsed_d:
        return parsed_d
    return timezone.localdate()


def _infer_category(raw, concept_text):
    raw_cat = _pick_first(raw, ('categoria', 'category', 'tipo', 'tipo_gasto', 'rubro', 'concepto_tipo'))
    haystack = f'{raw_cat or ""} {concept_text or ""}'.lower()

    if any(tok in haystack for tok in ('caseta', 'peaje', 'tag', 'iave', 'pase', 'televia', 'televía', 'autopista')):
        return ReportExpense.CATEGORY_TOLLS
    if any(tok in haystack for tok in ('gasolina', 'combustible', 'diesel', 'diésel', 'magna', 'premium', 'litros', 'carga')):
        return ReportExpense.CATEGORY_FUEL
    if any(tok in haystack for tok in ('alimento', 'comida', 'desayuno', 'cena')):
        return ReportExpense.CATEGORY_FOOD
    if any(tok in haystack for tok in ('hospedaje', 'hotel')):
        return ReportExpense.CATEGORY_LODGING
    if any(tok in haystack for tok in ('estacionamiento', 'pension', 'pensión')):
        return ReportExpense.CATEGORY_PARKING
    if any(tok in haystack for tok in ('transporte', 'uber', 'taxi', 'autobus', 'autobús', 'boleto')):
        return ReportExpense.CATEGORY_TRANSPORT
    if _pick_first(raw, ('caseta', 'tag', 'numero_tag', 'tag_numero', 'plaza_cobro')):
        return ReportExpense.CATEGORY_TOLLS
    return ReportExpense.CATEGORY_OTHER


def _normalize_external_item(raw, index):
    if not isinstance(raw, dict):
        return None

    ext_id = _pick_first(raw, ('id', 'folio', 'uuid', 'codigo', 'comprobacion_id', 'referencia'))
    if ext_id is None:
        ext_id = f'row-{index + 1}'
    ext_id_str = str(ext_id).strip()[:120]

    amount = _parse_amount(_pick_first(raw, ('monto', 'total', 'importe', 'amount', 'costo', 'subtotal')))
    if amount is None or amount <= 0:
        return None

    caseta_name = _pick_first(raw, ('caseta', 'plaza_cobro', 'plaza', 'tramo'))
    tag_name = _pick_first(raw, ('tag', 'numero_tag', 'tag_numero', 'dispositivo'))
    concept = _pick_first(raw, ('concepto', 'descripcion', 'description', 'nombre', 'titulo', 'motivo'))
    if not concept:
        if caseta_name and tag_name:
            concept = f'Caseta {caseta_name} (TAG {tag_name})'
        elif caseta_name:
            concept = f'Caseta {caseta_name}'
        elif tag_name:
            concept = f'TAG {tag_name}'
        else:
            concept = f'Comprobación externa #{ext_id_str}'

    concept = str(concept).strip()[:255]
    category = _infer_category(raw, concept)
    expense_date = _parse_expense_date(
        _pick_first(raw, ('fecha', 'fecha_gasto', 'fecha_comprobacion', 'fecha_cruce', 'expense_date', 'created_at'))
    )
    recipient = _extract_person(
        _pick_first(raw, ('usuario', 'tecnico', 'conductor', 'empleado', 'solicitante', 'responsable', 'recipient'))
    )

    notes_parts = [f'Importado vía API ({EXTERNAL_SOURCE} #{ext_id_str})']
    for label, keys in (
        ('TAG', ('tag', 'numero_tag', 'tag_numero')),
        ('Caseta', ('caseta', 'plaza_cobro')),
        ('Vehículo/Placas', ('placas', 'vehiculo', 'unidad')),
        ('Folio', ('folio', 'referencia')),
        ('Observaciones', ('notas', 'observaciones', 'comentarios')),
        ('Comprobante externo', ('comprobante_url', 'comprobante', 'factura_url', 'evidencia_url')),
    ):
        val = _pick_first(raw, keys)
        if val:
            if isinstance(val, dict):
                val = _pick_first(val, ('nombre', 'name', 'placas', 'numero')) or json.dumps(val, ensure_ascii=False)
            notes_parts.append(f'{label}: {val}')

    return {
        'external_id': ext_id_str,
        'category': category,
        'category_label': dict(ReportExpense.CATEGORY_CHOICES).get(category, category),
        'concept': concept,
        'amount': str(amount),
        'expense_date': expense_date.isoformat(),
        'recipient': (recipient or '')[:255],
        'notes': '\n'.join(notes_parts),
    }


def _extract_http_error_detail(exc):
    try:
        raw = exc.read().decode('utf-8', errors='replace').strip()
    except Exception:
        return ''
    if not raw:
        return ''
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            for key in ('detail', 'message', 'error', 'msg'):
                if data.get(key):
                    return str(data[key]).strip()[:220]
    except Exception:
        pass
    return raw[:220]


def fetch_external_expenses(base_url=None, filters=None, token=None):
    """Consulta GET /api/v1/comprobaciones-viaje/ con Bearer token y normaliza resultados."""
    endpoint_url = resolve_endpoint_url(base_url=base_url, filters=filters)
    resolved_token = (token or getattr(settings, 'EXTERNAL_EXPENSES_API_TOKEN', '') or '').strip()
    if not resolved_token:
        raise ExternalExpensesError(
            'No está configurado el token EXTERNAL_EXPENSES_API_TOKEN en .env.'
        )

    timeout = int(getattr(settings, 'EXTERNAL_EXPENSES_API_TIMEOUT', 15) or 15)
    req = urllib.request.Request(
        endpoint_url,
        headers={
            'Authorization': f'Bearer {resolved_token}',
            'Accept': 'application/json',
        },
        method='GET',
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_body = resp.read().decode('utf-8', errors='replace')
    except urllib.error.HTTPError as exc:
        detail = _extract_http_error_detail(exc)
        detail_suffix = f' ({detail})' if detail else ''
        if exc.code in (401, 403):
            raise ExternalExpensesError(
                f'El sistema externo rechazó el token Bearer (HTTP {exc.code}){detail_suffix}. Verifica el token copiado en texto.'
            ) from exc
        raise ExternalExpensesError(
            f'El sistema externo respondió con error HTTP {exc.code}{detail_suffix}.'
        ) from exc
    except urllib.error.URLError as exc:
        raise ExternalExpensesError(
            f'No se pudo conectar con el sistema externo ({exc.reason}). Verifica que la URL y red sean accesibles.'
        ) from exc
    except Exception as exc:
        raise ExternalExpensesError(f'Error al consultar la API externa: {exc}') from exc

    try:
        payload = json.loads(raw_body or '[]')
    except json.JSONDecodeError as exc:
        raise ExternalExpensesError('La respuesta del sistema externo no es JSON válido.') from exc

    records = _extract_records(payload)
    normalized = []
    for index, raw in enumerate(records):
        item = _normalize_external_item(raw, index)
        if item:
            normalized.append(item)

    ext_ids = [item['external_id'] for item in normalized]
    existing_map = dict(
        ReportExpense.objects.filter(
            external_source=EXTERNAL_SOURCE,
            external_id__in=ext_ids,
        ).values_list('external_id', 'report_id')
    )

    for item in normalized:
        imported_report_id = existing_map.get(item['external_id'])
        item['already_imported'] = imported_report_id is not None
        item['imported_report_id'] = imported_report_id

    return {
        'endpoint_url': endpoint_url,
        'items': normalized,
    }


def import_external_items(report, items, user):
    """Guarda las comprobaciones seleccionadas en ReportExpense evitando duplicados."""
    if not isinstance(items, list) or not items:
        raise ExternalExpensesError('Selecciona al menos una comprobación para importar.')

    created_ids = []
    skipped_count = 0

    with transaction.atomic():
        for raw_item in items:
            if not isinstance(raw_item, dict):
                skipped_count += 1
                continue

            ext_id = str(raw_item.get('external_id') or '').strip()[:120]
            if not ext_id:
                skipped_count += 1
                continue

            if ReportExpense.objects.filter(
                external_source=EXTERNAL_SOURCE,
                external_id=ext_id,
            ).exists():
                skipped_count += 1
                continue

            amount = _parse_amount(raw_item.get('amount'))
            if amount is None or amount <= 0:
                skipped_count += 1
                continue

            category = str(raw_item.get('category') or ReportExpense.CATEGORY_TOLLS).strip()
            if category not in VALID_CATEGORIES:
                category = ReportExpense.CATEGORY_OTHER

            concept = str(raw_item.get('concept') or f'Comprobación externa #{ext_id}').strip()[:255]
            expense_date = _parse_expense_date(raw_item.get('expense_date'))
            recipient = str(raw_item.get('recipient') or '').strip()[:255] or None
            notes = str(raw_item.get('notes') or '').strip() or None

            try:
                expense = ReportExpense.objects.create(
                    report=report,
                    category=category,
                    concept=concept,
                    amount=amount,
                    expense_date=expense_date,
                    recipient=recipient,
                    notes=notes,
                    external_source=EXTERNAL_SOURCE,
                    external_id=ext_id,
                    created_by=user,
                )
                created_ids.append(expense.id)
            except IntegrityError:
                skipped_count += 1

    return {
        'created_count': len(created_ids),
        'skipped_count': skipped_count,
        'created_ids': created_ids,
    }
