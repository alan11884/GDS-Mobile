import json
import ssl
import http.client
import re
import urllib.error
import urllib.parse
import urllib.request
from decimal import Decimal, InvalidOperation

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from dashboard.models import ReportExpense


EXTERNAL_SOURCE = 'comprobaciones_viaje'
VALID_CATEGORIES = {choice[0] for choice in ReportExpense.CATEGORY_CHOICES}


class ExternalExpensesError(Exception):
    """Error controlado al consultar o procesar comprobaciones externas."""


def resolve_endpoint_url(base_url=None, filters=None):
    """Construye y valida la URL completa hacia /api/v1/comprobaciones-viaje/."""
    if base_url is not None:
        raise ExternalExpensesError('No se permite cambiar la URL de integración.')
    raw_base = getattr(settings, 'EXTERNAL_EXPENSES_API_BASE_URL', '').rstrip('/')
    path = getattr(settings, 'EXTERNAL_EXPENSES_API_PATH', '')
    if raw_base != 'https://parque-api-interna' or path != '/api/v1/comprobaciones-viaje/':
        raise ExternalExpensesError('Destino de integración no autorizado.')
    full_base = raw_base + path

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


def _money(value):
    if not re.fullmatch(r'-?[0-9]{1,15}(?:[.][0-9]{1,2})?', str(value)):
        raise ExternalExpensesError('Importe inválido en la comprobación.')
    return Decimal(str(value)).quantize(Decimal('0.01'))


def _positive_id(value):
    if type(value) is not int or not 0 < value < 2**63:
        raise ExternalExpensesError('Identificador inválido en Parque Vehicular.')
    return value


def _trip_preview(records):
    trips, items, seen = [], [], set()
    for record in records:
        if not isinstance(record, dict) or not isinstance(record.get('gastos'), list):
            raise ExternalExpensesError('Comprobación sin desglose válido.')
        trip_id = _positive_id(record.get('viaje_id'))
        receipt = _positive_id(record.get('id'))
        funds = record.get('fondos_entregados')
        if not isinstance(funds, dict):
            raise ExternalExpensesError('Fondos del viaje inválidos.')
        total = _money(record.get('gasto_total'))
        detail = Decimal('0.00')
        for row in record['gastos']:
            if not isinstance(row, dict) or row.get('origen') not in (
                'recarga', 'gasto', 'caseta_anterior', 'viatico_anterior'
            ):
                raise ExternalExpensesError('Origen de gasto no reconocido.')
            key = f"{row['origen']}:{_positive_id(row.get('id'))}"
            if key in seen:
                raise ExternalExpensesError('Gasto duplicado en la página de comprobaciones.')
            seen.add(key)
            amount = _money(row.get('monto'))
            try:
                date = parse_date(str(row.get('fecha')))
            except ValueError:
                date = None
            if not date or amount <= 0:
                raise ExternalExpensesError('Revisa la fecha y el monto del gasto en Parque Vehicular.')
            item = _normalize_external_item({**row, 'id': key, 'monto': amount}, 0)
            item.update(receipt_id=receipt, trip_id=trip_id, origin=row['origen'],
                        payment=row.get('forma_pago'), source_category=row.get('categoria'))
            item['notes'] += (
                f"\nViaje #{trip_id} · Comprobación #{receipt} · Placas {record.get('placas') or '—'}"
                f"\nPago: {row.get('forma_pago') or 'Sin especificar'}"
            )
            items.append(item)
            detail += amount
        trips.append({
            'id': receipt, 'trip_id': trip_id, 'plates': record.get('placas'),
            'departure': record.get('fecha_salida'), 'state': record.get('estado_viaje'),
            'funds': str(_money(funds.get('efectivo')) + _money(funds.get('transferencia'))),
            'total': str(total), 'balance': str(_money(record.get('saldo'))),
            'legacy_fuel': str(_money(record.get('gasolina_del_formato_anterior') or 0)),
            'detail': str(detail), 'difference': str(total - detail),
        })
    return trips, items


def fetch_external_expenses(base_url=None, filters=None, token=None):
    """Consulta GET /api/v1/comprobaciones-viaje/ con Bearer token y normaliza resultados."""
    endpoint_url = resolve_endpoint_url(base_url=base_url, filters=filters)
    if token is not None:
        raise ExternalExpensesError('No se permite cambiar el token de integración.')
    resolved_token = getattr(settings, 'EXTERNAL_EXPENSES_API_TOKEN', '').strip()
    if not resolved_token:
        raise ExternalExpensesError(
            'No está configurado el token EXTERNAL_EXPENSES_API_TOKEN en .env.'
        )

    timeout = int(getattr(settings, 'EXTERNAL_EXPENSES_API_TIMEOUT', 15) or 15)
    # HTTPSConnection no sigue redirecciones ni usa proxies del entorno.
    conn = None
    try:
        context = ssl.create_default_context(cafile='/etc/gds-tls/parque-api.crt')
        parsed = urllib.parse.urlsplit(endpoint_url)
        conn = http.client.HTTPSConnection('parque-api-interna', 443, timeout=timeout, context=context)
        target = parsed.path + ('?' + parsed.query if parsed.query else '')
        conn.request('GET', target, headers={'Authorization': 'Bearer ' + resolved_token, 'Accept': 'application/json'})
        with conn.getresponse() as resp:
            if resp.status != 200:
                raise ExternalExpensesError(f'Parque Vehicular respondió HTTP {resp.status}.')
            body = resp.read(8 * 1024 * 1024 + 1)
            if len(body) > 8 * 1024 * 1024:
                raise ExternalExpensesError('Respuesta demasiado grande.')
            raw_body = body.decode('utf-8')
    except (OSError, http.client.HTTPException, UnicodeError, ValueError) as exc:
        raise ExternalExpensesError('No se pudo consultar Parque Vehicular mediante HTTPS seguro.') from exc
    finally:
        if conn is not None:
            conn.close()

    try:
        payload = json.loads(raw_body or '[]')
    except json.JSONDecodeError as exc:
        raise ExternalExpensesError('La respuesta del sistema externo no es JSON válido.') from exc

    records = _extract_records(payload)
    trips, cursor = [], None
    if isinstance(payload, dict) and 'comprobaciones' in payload:
        if payload.get('moneda') != 'MXN' or not isinstance(payload['comprobaciones'], list):
            raise ExternalExpensesError('Se esperaba una lista de comprobaciones en MXN.')
        trips, normalized = _trip_preview(payload['comprobaciones'])
        cursor = payload.get('siguiente_despues_de')
        if cursor is not None:
            if _positive_id(cursor) <= int((filters or {}).get('despues_de', 0)) or not trips or cursor != trips[-1]['id']:
                raise ExternalExpensesError('Paginación inválida en Parque Vehicular.')
    else:
        normalized = [item for index, raw in enumerate(records)
                      if (item := _normalize_external_item(raw, index))]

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
        'items': normalized, 'trips': trips, 'next_cursor': str(cursor) if cursor else None,
    }


def selection_data(report_id, user_id, item):
    fields = ('receipt_id', 'trip_id', 'external_id', 'amount', 'expense_date',
              'concept', 'category', 'source_category', 'payment', 'notes')
    return [report_id, user_id, *[item[k] for k in fields]]


def selection_signature(report_id, user_id, item):
    return signing.dumps(selection_data(report_id, user_id, item), salt='reportes.expense-selection')


def import_selection(report, user, payload):
    if not isinstance(payload, dict) or set(payload) != {'receipt', 'selection'}:
        raise ExternalExpensesError('Selecciona los gastos desde la vista previa.')
    receipt = _positive_id(payload['receipt'])
    selection = payload['selection']
    if not isinstance(selection, dict) or not selection:
        raise ExternalExpensesError('Selecciona al menos un gasto.')
    page = fetch_external_expenses(filters={'despues_de': receipt - 1, 'limite': 1})
    current = {row['external_id']: row for row in page['items'] if row.get('receipt_id') == receipt}
    items = []
    for key, signature in selection.items():
        row = current.get(key)
        if row is None or not isinstance(signature, str):
            raise ExternalExpensesError('Gasto no disponible. Actualiza los viajes.')
        try:
            original = signing.loads(signature, salt='reportes.expense-selection', max_age=900)
        except signing.BadSignature as exc:
            raise ExternalExpensesError('Selección inválida o vencida. Actualiza los viajes.') from exc
        if original != selection_data(report.pk, user.pk, row):
            raise ExternalExpensesError('La selección cambió. Actualiza los viajes antes de importar.')
        if _money(row['amount']) > Decimal('9999999999.99'):
            raise ExternalExpensesError('El importe supera el máximo permitido para el reporte.')
        items.append(row)
    return import_external_items(report, items, user)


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

            expense, created = ReportExpense.objects.get_or_create(
                external_source=EXTERNAL_SOURCE, external_id=ext_id,
                defaults=dict(report=report, category=category, concept=concept, amount=amount,
                              expense_date=expense_date, recipient=recipient, notes=notes, created_by=user),
            )
            if created:
                created_ids.append(expense.id)
            else:
                skipped_count += 1

    return {
        'created_count': len(created_ids),
        'skipped_count': skipped_count,
        'created_ids': created_ids,
    }
