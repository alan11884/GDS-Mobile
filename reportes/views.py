from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth import get_user_model
from django.contrib import messages
from django.http import JsonResponse, Http404, HttpResponse, HttpResponseForbidden, FileResponse
import logging
import hashlib
import binascii

from django.db import transaction
from django.db.models import Q, Sum
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.conf import settings
from django.core.files.storage import default_storage
from dashboard.models import Report, Vehicle, SiteSurvey, ReportPhoto, ReportMaterial, ReportExpense, ReporteVisita, ReportGPSPing, ReportTechnicalMemory, ReporteFotografico, ReporteFotograficoFoto, Cotizacion, ReportOfflineEvent
from dashboard.notifications import admins_and, notify_users, report_people, users_by_names
from dashboard.document_images import docx_image_stream
from .forms import ReportExpenseForm


logger = logging.getLogger(__name__)
import json, os, base64, time, subprocess, re
from datetime import date as date_type, time as time_type, datetime as datetime_type, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from io import BytesIO
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
# pyrefly: ignore [missing-import]
from docx.oxml.ns import qn


def _report_signature_version(signature):
    if not signature:
        return ''
    return hashlib.sha256(signature.encode('utf-8')).hexdigest()[:16]


MEMORY_SERVICE_OPTIONS = [
    ('networking', 'Redes / Switching / Routing'),
    ('wireless', 'Wireless / Access Points'),
    ('cctv', 'CCTV / Videovigilancia'),
    ('firewall', 'Firewall / Seguridad'),
    ('telefonia', 'Telefonia IP'),
    ('cableado', 'Cableado estructurado'),
    ('energia', 'Energia / UPS / Tierra fisica'),
    ('control_acceso', 'Control de acceso'),
    ('voceo', 'Voceo / Audio'),
    ('otro', 'Otro servicio tecnico'),
]

MEMORY_TABLE_FIELDS = [
    'vlan_table',
    'equipment_table',
    'wireless_table',
    'camera_table',
    'phone_table',
    'links_table',
]

MEMORY_IMAGE_SECTIONS = [
    ('intro', 'Introduccion / contexto'),
    ('architecture', 'Arquitectura de la solucion'),
    ('physical', 'Conectividad fisica'),
    ('technologies', 'Tecnologias / configuracion'),
    ('security', 'Seguridad / administracion'),
    ('materials', 'Materiales / equipos'),
    ('closure', 'Cierre documental'),
    ('annex', 'Anexo fotografico'),
]

DEFAULT_MEMORY_SECTIONS = [
    'portada',
    'intro',
    'servicio',
    'solucion',
    'seguridad',
    'modulos',
    'tablas',
    'evidencia',
    'cierre',
]


class _EmptyRelation:
    def all(self):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def exists(self):
        return False

    def __iter__(self):
        return iter(())

    def __getitem__(self, key):
        return [] if isinstance(key, slice) else None


class _StandaloneReportContext:
    """Report-like context used by the existing editor/exporter without a DB report."""
    id = None
    tecnicos = None
    proyectista = None
    cotizado_por = None
    validado_por = None
    validado_ref = None
    firma_cliente = None
    forma_pago = None
    vehicle = None
    hora_inicio = None
    hora_fin = None
    cotizacion_numero = None
    inst_especificacion = None
    falla_comun = None
    falla_otro = None
    lat = None
    lng = None

    def __init__(self, memory):
        self.cliente = memory.client_name
        self.direccion = memory.client_address
        self.cliente_telefono = memory.client_phone
        self.cliente_contacto = memory.client_contact
        self.ciudad = memory.client_city
        self.fecha = memory.service_date
        self.tipo_servicio = memory.service_type
        self.inst_descripcion = None
        self.solucion = None
        self.notas = None
        self.materiales_extras = None
        self.photos = memory.photos if hasattr(memory, 'photos') else _EmptyRelation()
        self.materials = _EmptyRelation()
        self.visitas = _EmptyRelation()


def _standalone_memory_for_user(user, pk):
    query = ReportTechnicalMemory.objects.filter(report__isnull=True, pk=pk)
    if user.role != 'admin':
        query = query.filter(created_by=user)
    return query.first()

MEMORY_SECTION_CATALOG = [
    {'id': 'portada', 'name': 'Portada', 'desc': 'Nombre del proyecto y responsables', 'icon': 'file-text', 'required': True},
    {'id': 'intro', 'name': 'Introducción', 'desc': 'Contexto, objetivo y limitantes', 'icon': 'book-open', 'required': False},
    {'id': 'servicio', 'name': 'Servicio', 'desc': 'Categorías y alcance técnico', 'icon': 'wrench', 'required': False},
    {'id': 'solucion', 'name': 'Solución', 'desc': 'Arquitectura, conectividad y red', 'icon': 'cpu', 'required': False},
    {'id': 'seguridad', 'name': 'Seguridad', 'desc': 'Accesos, credenciales y notas', 'icon': 'shield-check', 'required': False},
    {'id': 'modulos', 'name': 'Módulos Extra', 'desc': 'Bloques y apartados personalizados', 'icon': 'layers', 'required': False},
    {'id': 'tablas', 'name': 'Tablas', 'desc': 'Datos estructurados (VLANs, IPs, etc.)', 'icon': 'table-properties', 'required': False},
    {'id': 'evidencia', 'name': 'Evidencia', 'desc': 'Fotografías y anotaciones', 'icon': 'images', 'required': False},
    {'id': 'cierre', 'name': 'Cierre', 'desc': 'Inventario y anexos finales', 'icon': 'check-square', 'required': False},
]

MEMORY_AUTOFILL_TEMPLATES = {
    'networking': {
        'objective': 'Documentar la arquitectura, configuracion y parametros principales de la infraestructura de red implementada, dejando una referencia tecnica para operacion, soporte y futuras ampliaciones.',
        'audience': 'Personal de TI, administradores de red, soporte tecnico y responsables autorizados de la operacion de la infraestructura.',
        'limitations': 'Este documento describe la solucion implementada y sus parametros relevantes. No sustituye manuales oficiales de fabricante ni procedimientos internos de seguridad del cliente.',
        'architecture': 'La solucion considera una arquitectura jerarquica compuesta por equipos de acceso, distribucion/core y borde, con segmentacion logica para separar trafico y facilitar administracion.',
        'technologies': 'VLANs, enlaces troncales, puertos de acceso, direccionamiento IP, servicios DHCP, administracion de equipos, PoE y politicas basicas de disponibilidad.',
        'network_services': 'Registrar segmentos IP, VLANs, gateways, rutas, servicios DHCP/DNS, puertos troncales, VLAN nativa, VLANs permitidas y parametros de administracion.',
    },
    'wireless': {
        'architecture': 'La red inalambrica se integra a la infraestructura cableada mediante puntos de acceso distribuidos por area, asociados a SSIDs y VLANs segun el perfil de uso.',
        'technologies': 'SSID, seguridad WPA2/WPA3, asignacion por VLAN, control de trafico, administracion centralizada, roaming y monitoreo de estado de puntos de acceso.',
        'network_services': 'Documentar SSIDs, VLAN asociada, metodo de seguridad, limitaciones de ancho de banda, ubicacion de APs y criterios de cobertura.',
    },
    'cctv': {
        'objective': 'Documentar la instalacion, direccionamiento, ubicacion y parametros principales del sistema de videovigilancia implementado.',
        'architecture': 'La solucion de CCTV contempla camaras IP conectadas a la red, sistema de grabacion/monitoreo y segmentacion de trafico de video cuando aplica.',
        'technologies': 'Camaras IP, NVR/DVR, PoE, direccionamiento IP, almacenamiento de video, usuarios de administracion y monitoreo remoto.',
        'security_notes': 'Se recomienda conservar credenciales en resguardo autorizado, limitar accesos administrativos y mantener respaldo de configuraciones.',
    },
    'firewall': {
        'architecture': 'La seguridad perimetral se basa en un equipo de borde/firewall encargado de controlar trafico, reglas de acceso, VPN, NAT y salida a internet.',
        'technologies': 'Reglas de firewall, VPN, NAT, rutas, segmentacion, filtrado y monitoreo de eventos.',
        'security_notes': 'Documentar politicas aplicadas, usuarios administrativos, respaldos de configuracion y criterios de acceso remoto.',
    },
    'telefonia': {
        'architecture': 'El sistema de telefonia IP opera sobre la red de datos con segmentacion de voz, extensiones asignadas y equipos registrados por usuario o area.',
        'technologies': 'Telefonos IP, extensiones, VLAN de voz, SIP, PoE, conmutador/IP PBX y parametros de registro.',
        'network_services': 'Registrar extensiones, IPs, usuarios, modelos, ubicaciones, VLAN de voz y parametros relevantes de comunicacion.',
    },
}

MEMORY_CATEGORY_KEYWORDS = {
    'networking': ['red', 'switch', 'router', 'vlan', 'dhcp', 'ip ', 'lan', 'wan', 'rack', 'fibra', 'utp'],
    'wireless': ['wifi', 'wireless', 'ssid', 'access point', 'ap ', 'inalambric'],
    'cctv': ['cctv', 'camara', 'nvr', 'dvr', 'videovigilancia', 'grabacion'],
    'firewall': ['firewall', 'vpn', 'seguridad perimetral', 'nat', 'filtrado'],
    'telefonia': ['telefonia', 'telefono', 'extension', 'sip', 'voip', 'conmutador'],
    'cableado': ['cableado', 'nodo', 'patch panel', 'canalizacion', 'charola', 'conduit'],
    'energia': ['ups', 'energia', 'tierra fisica', 'electrico', 'bateria'],
    'control_acceso': ['biometrico', 'control de acceso', 'tarjeta', 'chapa', 'torniquete'],
    'voceo': ['voceo', 'audio', 'bocina', 'amplificador', 'bogen'],
}


def _split_site_materials(value):
    materials = []
    if value:
        for line in str(value).splitlines():
            clean = line.strip().lstrip('•-* ').strip()
            if clean:
                materials.append(clean)
    return materials


def _report_survey_payload(survey):
    if not survey:
        return None
    return {
        'id': survey.id,
        'titulo_proyecto': survey.titulo_proyecto,
        'fecha': survey.fecha.isoformat() if survey.fecha else None,
        'cliente_nombre': survey.cliente_nombre,
        'cliente_direccion': survey.cliente_direccion,
        'cliente_telefono': survey.cliente_telefono,
        'cliente_contacto': survey.cliente_contacto,
        'ciudad': survey.ciudad,
        'lat': float(survey.lat) if survey.lat else None,
        'lng': float(survey.lng) if survey.lng else None,
        'proyectista': survey.proyectista,
        'tecnico_nombre': survey.tecnico_nombre or survey.personal_ejecucion,
        'cotizador_nombre': survey.cotizador_nombre,
        'descripcion': survey.descripcion,
        'servicios_propuestos': survey.servicios_propuestos,
        'materiales_sugeridos': survey.materiales_sugeridos,
        'materiales': _split_site_materials(survey.materiales_sugeridos),
    }


def _survey_for_report_user(user, survey_id):
    if not survey_id:
        return None
    try:
        survey_pk = int(survey_id)
    except (TypeError, ValueError):
        return None
    queryset = SiteSurvey.objects.all() if user.role == 'admin' else SiteSurvey.for_user(user)
    return queryset.filter(pk=survey_pk).first()


def _first_value(*values):
    for value in values:
        if value is None:
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def _can_create_report(user):
    return user.is_authenticated and user.role not in [
        'proyectista', 'proyectistas', 'cotizadores', 'cliente',
        'tecnico', 'tecnicos',
    ]


def _can_manage_payment_method(user):
    return user.is_authenticated and user.role in {
        'admin', 'admin_ventas', 'cotizadores',
    }


def _can_edit_report(user, report=None):
    if not user.is_authenticated:
        return False
    if user.role in ['proyectista', 'proyectistas', 'cotizadores', 'cliente']:
        return False
    if report and hasattr(report, 'esta_bloqueado_para_usuario'):
        if report.esta_bloqueado_para_usuario(user):
            return False
    return True


def _can_delete_report(user, report=None):
    return user.is_authenticated and user.role == 'admin'


def _can_assign_report_personnel(user):
    return user.is_authenticated and user.role in [
        'admin', 'admin_ventas', 'proyectistas', 'proyectista', 'tecnicos', 'tecnico'
    ]


def _can_manage_report_expenses(user):
    return user.is_authenticated and user.role == 'admin'


def _photo_uploader_name(photo):
    user = getattr(photo, 'user', None)
    if not user:
        return 'Sin autor'
    return (getattr(user, 'name', None) or getattr(user, 'username', None) or getattr(user, 'email', None) or '').strip() or 'Usuario'


def _can_delete_report_photo(user, photo):
    if not user or not user.is_authenticated:
        return False
    report = getattr(photo, 'report', None)
    if report:
        for summary in report.visitas.exclude(resumen_diario={}).values_list('resumen_diario', flat=True):
            if any(str(item.get('id')) == str(photo.id) for item in (summary or {}).get('fotos', [])):
                return False
    if user.role == 'admin':
        return True
    return photo.user_id is not None and photo.user_id == user.id


def _post_list(request, name):
    return request.POST.getlist(name) + request.POST.getlist(f'{name}[]')


def _visit_driver_options():
    return (
        get_user_model().objects
        .filter(is_active=True)
        .exclude(role='cliente')
        .order_by('name', 'id')
    )


def _visit_driver_from_id(value):
    if not value:
        return None
    try:
        driver_id = int(value)
    except (TypeError, ValueError):
        return None
    return _visit_driver_options().filter(pk=driver_id).first()


def _visit_personal_with_driver(personal, driver):
    names = [item.strip() for item in str(personal or '').split(',') if item.strip()]
    if driver and driver.name and driver.name.casefold() not in {item.casefold() for item in names}:
        names.append(driver.name)
    return ', '.join(names) or None


def _date_or_none(value):
    try:
        return date_type.fromisoformat(str(value).strip()) if value else None
    except (TypeError, ValueError):
        return None


def _time_or_none(value):
    try:
        return time_type.fromisoformat(str(value).strip()) if value else None
    except (TypeError, ValueError):
        return None


def _datetime_or_none(value):
    if not value:
        return None
    try:
        clean_val = str(value).strip().replace('Z', '')
        dt = parse_datetime(clean_val)
        if dt:
            if timezone.is_naive(dt):
                dt = timezone.make_aware(dt, timezone.get_current_timezone())
            return dt
        dt = datetime_type.fromisoformat(clean_val)
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        return dt
    except (TypeError, ValueError):
        return None


def _decimal_or_none(value):
    try:
        return Decimal(str(value).strip()) if value not in (None, '') else None
    except (InvalidOperation, TypeError, ValueError):
        return None


def _extract_offline_metadata(request, data=None):
    event_id = None
    captured_at_str = None
    if isinstance(data, dict):
        event_id = data.get('_offline_event_id')
        captured_at_str = data.get('_offline_captured_at')
    if not event_id:
        event_id = request.POST.get('_offline_event_id')
    if not event_id:
        event_id = request.headers.get('X-GDS-Event-ID') or request.META.get('HTTP_X_GDS_EVENT_ID')
    if not captured_at_str:
        captured_at_str = request.POST.get('_offline_captured_at')
    if not captured_at_str:
        captured_at_str = request.headers.get('X-GDS-Captured-At') or request.META.get('HTTP_X_GDS_CAPTURED_AT')
    captured_dt = None
    if captured_at_str:
        try:
            captured_dt = parse_datetime(str(captured_at_str).strip())
        except Exception:
            captured_dt = None
    return event_id, captured_dt


def _visit_for_actual_times(report, user, visit_id, actual_date=None, actual_start=None, actual_end=None):
    """Resolve a scheduled visit or create an actual-only record when none exists."""
    if str(visit_id) != 'unscheduled':
        return report.visitas.filter(pk=visit_id).first()
    if not (actual_date or actual_start or actual_end):
        return None

    visit = report.visitas.filter(
        fecha__isnull=True,
        hora_inicio__isnull=True,
        hora_fin__isnull=True,
    ).order_by('id').first()
    if visit:
        return visit

    if actual_date:
        visit = report.visitas.filter(fecha=actual_date).order_by('hora_inicio', 'id').first()
        if visit:
            return visit

    return ReporteVisita.objects.create(
        reporte=report,
        personal=getattr(user, 'name', None) or None,
    )


def _pending_service_visits(report):
    """Visits still requiring a service cycle, including the currently active one."""
    return report.visitas.filter(hora_regreso_oficina__isnull=True).filter(
        Q(hora_salida_oficina__isnull=False) | Q(hora_fin_real__isnull=True)
    )


def _current_service_visit(report):
    active = report.visitas.filter(
        hora_salida_oficina__isnull=False,
        hora_regreso_oficina__isnull=True,
    ).order_by('-fecha_salida_oficina', '-hora_salida_oficina', '-id').first()
    if active:
        return active
    return report.visitas.filter(
        hora_salida_oficina__isnull=False,
    ).order_by('-fecha_salida_oficina', '-hora_salida_oficina', '-id').first()


def _next_service_visit(report, user, service_date):
    active = report.visitas.filter(
        hora_salida_oficina__isnull=False,
        hora_regreso_oficina__isnull=True,
    ).order_by('-fecha_salida_oficina', '-hora_salida_oficina', '-id').first()
    if active:
        return active

    candidates = list(_pending_service_visits(report))
    if candidates:
        candidates.sort(key=lambda visit: (
            0 if visit.fecha and visit.fecha >= service_date else (1 if visit.fecha is None else 2),
            visit.fecha or service_date,
            visit.hora_inicio or time_type.min,
            visit.id,
        ))
        return candidates[0]

    return ReporteVisita.objects.create(
        reporte=report,
        personal=getattr(user, 'name', None) or None,
    )


def _build_visit_summary(report, visit, user, closed_at):
    previous_close = report.visitas.filter(
        finalizada_at__isnull=False,
        finalizada_at__lt=closed_at,
    ).exclude(pk=visit.pk).order_by('-finalizada_at').values_list('finalizada_at', flat=True).first()
    photos = report.photos.filter(
        incluir_documento=True,
        descartada=False,
        created_at__lte=closed_at,
    ).select_related('user').order_by('created_at', 'id')
    if previous_close:
        photos = photos.filter(created_at__gt=previous_close)
    # GDS 0.7: evidence explicitly assigned to an earlier closed visit must
    # not appear again in a later visit, even if uploaded after its close.
    prior_photo_ids = set()
    for summary in report.visitas.exclude(pk=visit.pk).exclude(resumen_diario={}).values_list('resumen_diario', flat=True):
        for photo in ((summary or {}).get('fotos') or []):
            if isinstance(photo, dict) and type(photo.get('id')) is int:
                prior_photo_ids.add(photo['id'])
    if prior_photo_ids:
        photos = photos.exclude(pk__in=prior_photo_ids)

    return {
        'tipo_servicio': report.tipo_servicio or '',
        'cotizacion_numero': report.cotizacion_numero or '',
        'descripcion': report.inst_descripcion or '',
        'falla_comun': report.falla_comun or '',
        'falla_otro': report.falla_otro or '',
        'solucion': report.solucion or '',
        'notas': report.notas or '',
        'materiales_extras': report.materiales_extras or '',
        'validado_por': report.validado_por or '',
        'validado_ref': report.validado_ref or '',
        'firma_cliente': report.firma_cliente or '',
        'cerrada_por': getattr(user, 'name', None) or getattr(user, 'username', None) or '',
        'cerrada_at': timezone.localtime(closed_at).isoformat(),
        'materiales': [
            {'nombre': material.nombre, 'cantidad': material.cantidad}
            for material in report.materials.all().order_by('id')
        ],
        'fotos': [
            {
                'id': photo.id,
                'path': photo.path,
                'descripcion': photo.descripcion or '',
                'autor': _photo_uploader_name(photo),
            }
            for photo in photos
        ],
    }


def _clear_report_daily_capture(report):
    daily_fields = [
        'falla_comun', 'falla_otro', 'solucion', 'notas', 'materiales_extras',
        'firma_cliente', 'validado_por', 'validado_ref',
    ]
    for field in daily_fields:
        setattr(report, field, None)
    report.save(update_fields=[*daily_fields, 'updated_at'])
    report.materials.all().delete()


def _snapshot_legacy_completed_visit(report, user):
    if report.visitas.filter(resumen_diario__isnull=False).exclude(resumen_diario={}).exists():
        return None
    visit = report.visitas.filter(
        hora_regreso_oficina__isnull=False,
    ).order_by('-fecha_regreso_oficina', '-hora_regreso_oficina', '-id').first()
    if not visit or visit.resumen_diario:
        return None
    closed_at = timezone.now()
    visit.resumen_diario = _build_visit_summary(report, visit, user, closed_at)
    visit.estado_documentacion = ReporteVisita.ESTADO_FINALIZADA
    visit.finalizada_at = closed_at
    visit.finalizada_por = user
    visit.save(update_fields=[
        'resumen_diario', 'estado_documentacion', 'finalizada_at',
        'finalizada_por', 'updated_at',
    ])
    return visit


def _visit_summaries(report):
    return [
        {'visit': visit, 'data': visit.resumen_diario or {}}
        for visit in report.visitas.all().order_by('fecha', 'id')
        if visit.resumen_diario
    ]


def _fmt_decimal_qty(value):
    try:
        from decimal import Decimal
        d = Decimal(str(value)).normalize()
        text = format(d, 'f')
        return text if text else '0'
    except Exception:
        return str(value)


def _parse_numeric_qty(raw):
    import re
    from decimal import Decimal
    if raw is None:
        return None
    text = str(raw).strip().replace(',', '.')
    if not text:
        return None
    m = re.fullmatch(r'([0-9]+(?:\.[0-9]+)?)', text)
    if not m:
        return None
    try:
        return Decimal(m.group(1))
    except Exception:
        return None


def _build_consolidated_materials(report, visit_summaries):
    """Consolida materiales usados en todas las jornadas y devoluciones registradas en Almacén."""
    from collections import OrderedDict
    from decimal import Decimal

    used_map = OrderedDict()
    extras = []

    def add_used(name, qty_raw, source_label):
        clean_name = (str(name or '')).strip()
        if not clean_name:
            return
        key = clean_name.casefold()
        entry = used_map.get(key)
        if not entry:
            entry = {
                'nombre': clean_name,
                'numeric_total': Decimal('0'),
                'has_numeric': False,
                'raw_parts': [],
                'jornadas': [],
            }
            used_map[key] = entry
        num = _parse_numeric_qty(qty_raw)
        qty_text = str(qty_raw or '').strip()
        if num is not None:
            entry['numeric_total'] += num
            entry['has_numeric'] = True
        elif qty_text:
            entry['raw_parts'].append(qty_text)
        if source_label and source_label not in entry['jornadas']:
            entry['jornadas'].append(source_label)

    for idx, item in enumerate(visit_summaries, start=1):
        data = item.get('data') or {}
        visit = item.get('visit')
        visit_date = (visit.fecha_real or visit.fecha) if visit else None
        label = f'J{idx} ({visit_date.strftime("%d/%m")})' if visit_date else f'J{idx}'
        for mat in (data.get('materiales') or []):
            if isinstance(mat, dict):
                add_used(mat.get('nombre'), mat.get('cantidad'), label)
        extra_text = str(data.get('materiales_extras') or '').strip()
        if extra_text:
            extras.append({'jornada': label, 'texto': extra_text})

    # Fallback: materiales generales capturados en el reporte (si no hubo en jornadas)
    if not used_map:
        for mat in report.materials.all():
            add_used(mat.nombre, mat.cantidad, 'General')

    used_rows = []
    for entry in used_map.values():
        parts = []
        if entry['has_numeric']:
            parts.append(_fmt_decimal_qty(entry['numeric_total']))
        parts.extend(entry['raw_parts'])
        used_rows.append({
            'nombre': entry['nombre'],
            'cantidad': ' + '.join(parts) if parts else '—',
            'jornadas': ', '.join(entry['jornadas']) if entry['jornadas'] else 'General',
            'numeric_total': entry['numeric_total'] if entry['has_numeric'] else None,
        })

    # Devoluciones registradas en Almacén (MaterialReturn)
    returned_rows = []
    returned_by_key = OrderedDict()
    try:
        from mobile_api.models import MaterialReturn
        returns_qs = (
            MaterialReturn.objects
            .filter(receipt__document__report=report)
            .select_related('receipt', 'confirmation')
            .order_by('created', 'pk')
        )
        for ret in returns_qs:
            conf = getattr(ret, 'confirmation', None)
            qty_str = _fmt_decimal_qty(ret.quantity)
            unit_str = (ret.unit or '').strip()
            returned_rows.append({
                'material': ret.material,
                'cantidad': qty_str,
                'unidad': unit_str,
                'tecnico': ret.receipt.name if ret.receipt else '—',
                'fecha': ret.created.strftime('%d/%m/%Y %H:%M') if ret.created else '—',
                'confirmado': bool(conf),
                'confirmado_por': conf.name if conf else None,
                'confirmado_en': conf.confirmed_at.strftime('%d/%m/%Y %H:%M') if conf and conf.confirmed_at else None,
            })
            key = (ret.material or '').strip().casefold()
            if key:
                bucket = returned_by_key.setdefault(key, {
                    'material': ret.material,
                    'total': Decimal('0'),
                    'unit': unit_str,
                    'confirmados': 0,
                    'pendientes': 0,
                })
                bucket['total'] += ret.quantity
                if conf:
                    bucket['confirmados'] += 1
                else:
                    bucket['pendientes'] += 1
    except Exception:
        logger.warning('No se pudieron consultar devoluciones de almacén para el reporte %s', report.id)

    # Resumen cruzado (usado vs devuelto) por material
    balance_rows = []
    seen_keys = set()
    for row in used_rows:
        key = row['nombre'].casefold()
        seen_keys.add(key)
        ret_info = returned_by_key.get(key)
        if ret_info:
            dev_text = f"{_fmt_decimal_qty(ret_info['total'])} {ret_info['unit']}".strip()
            estado = 'Confirmado en Almacén' if ret_info['pendientes'] == 0 else 'Devolución pendiente de confirmar'
        else:
            dev_text = '0'
            estado = 'Usado en obra'
        balance_rows.append({
            'material': row['nombre'],
            'usado': row['cantidad'],
            'devuelto': dev_text,
            'jornadas': row['jornadas'],
            'estado': estado,
        })
    for key, ret_info in returned_by_key.items():
        if key in seen_keys:
            continue
        dev_text = f"{_fmt_decimal_qty(ret_info['total'])} {ret_info['unit']}".strip()
        estado = 'Confirmado en Almacén' if ret_info['pendientes'] == 0 else 'Devolución pendiente de confirmar'
        balance_rows.append({
            'material': ret_info['material'],
            'usado': '—',
            'devuelto': dev_text,
            'jornadas': 'Almacén',
            'estado': estado,
        })

    # Verificar si hubo lista de almacén cargada
    has_warehouse_list = False
    try:
        has_warehouse_list = report.material_lists.exists()
    except Exception:
        pass

    return {
        'has_data': bool(used_rows or extras or returned_rows),
        'used_rows': used_rows,
        'extras': extras,
        'returned_rows': returned_rows,
        'balance_rows': balance_rows,
        'has_warehouse_list': has_warehouse_list,
    }



@login_required
def index(request):
    user = request.user
    reports = Report.for_user(user).select_related('vehicle').prefetch_related('photos')
    reports_count = reports.count()
    report_filters = {
        'q': (request.GET.get('q') or '').strip(),
        'fecha': (request.GET.get('fecha') or '').strip(),
        'estado': (request.GET.get('estado') or '').strip(),
    }
    if report_filters['q']:
        reports = reports.filter(cliente__icontains=report_filters['q'])
    if report_filters['fecha']:
        try:
            filter_date = datetime_type.strptime(report_filters['fecha'], '%Y-%m-%d').date()
            reports = reports.filter(fecha=filter_date)
        except ValueError:
            report_filters['fecha'] = ''
    valid_statuses = {value for value, _label in Report.STATUS_CHOICES}
    if report_filters['estado'] == 'vencido':
        reports = reports.filter(
            Q(bloqueado_por_retraso=True)
            | Q(fecha_limite_entrega__lt=timezone.now())
        ).exclude(status=Report.STATUS_COMPLETADO)
    elif report_filters['estado'] in valid_statuses:
        reports = reports.filter(status=report_filters['estado'])
    elif report_filters['estado']:
        report_filters['estado'] = ''
    reports = reports.order_by('-created_at')
    filtered_reports_count = reports.count()
    standalone_memories = ReportTechnicalMemory.objects.filter(report__isnull=True)
    if user.role != 'admin':
        standalone_memories = standalone_memories.filter(created_by=user)
    standalone_memories = standalone_memories.order_by('-updated_at')
    return render(request, 'reportes/index.html', {
        'reports': reports,
        'reports_count': reports_count,
        'filtered_reports_count': filtered_reports_count,
        'report_filters': report_filters,
        'report_filters_active': any(report_filters.values()),
        'report_status_choices': [
            *Report.STATUS_CHOICES,
            ('vencido', 'Vencido'),
        ],
        'standalone_memories': standalone_memories,
    })


SPANISH_MONTHS = ['', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']


def _fotografico_queryset_for_user(user):
    queryset = ReporteFotografico.objects.select_related('report', 'site_survey', 'created_by').prefetch_related('fotos')
    if user.role == 'admin':
        return queryset
    return queryset.filter(created_by=user)


def _fotografico_prefill(user, report_id=None, survey_id=None):
    report = Report.for_user(user).filter(pk=report_id).first() if report_id else None
    survey = _survey_for_report_user(user, survey_id) if survey_id else None
    source = report or survey
    if not source:
        return {'report': None, 'survey': None, 'cliente': '', 'direccion': '', 'fecha': '', 'servicio': '', 'available_photos': []}

    available_photos = []
    if report:
        for p in report.photos.all():
            available_photos.append({
                'id': p.id,
                'path': p.path,
                'url': f'/media/{p.path}',
                'caption': p.descripcion or '',
            })
        return {
            'report': report,
            'survey': None,
            'cliente': report.cliente or '',
            'direccion': report.direccion or '',
            'fecha': report.fecha.isoformat() if report.fecha else '',
            'servicio': report.tipo_servicio or report.inst_descripcion or '',
            'available_photos': available_photos,
        }
    for p in survey.photos.all():
        available_photos.append({
            'id': p.id,
            'path': p.path,
            'url': f'/media/{p.path}',
            'caption': getattr(p, 'descripcion', '') or getattr(p, 'titulo', '') or '',
        })
    return {
        'report': None,
        'survey': survey,
        'cliente': survey.cliente_nombre or '',
        'direccion': survey.cliente_direccion or '',
        'fecha': survey.fecha.isoformat() if survey.fecha else '',
        'servicio': survey.titulo_proyecto or survey.descripcion or survey.servicios_propuestos or '',
        'available_photos': available_photos,
    }


def _fotografico_sections_from_post(request):
    indices = set()
    for key in request.POST.keys():
        if key.startswith('section_title_'):
            try:
                indices.add(int(key.replace('section_title_', '')))
            except ValueError:
                pass
    try:
        count = max(0, min(int(request.POST.get('section_count', '0')), 60))
        for i in range(count):
            indices.add(i)
    except (TypeError, ValueError):
        pass

    sorted_indices = sorted(indices)
    sections = []
    for target_idx, orig_idx in enumerate(sorted_indices):
        title = (request.POST.get(f'section_title_{orig_idx}') or '').strip()
        description = (request.POST.get(f'section_description_{orig_idx}') or '').strip()
        columns = request.POST.get(f'section_columns_{orig_idx}') or '2'
        if columns not in ('2', '3'):
            columns = '2'
        sections.append({
            'title': title or f'Sección {target_idx + 1}',
            'description': description,
            'columns': int(columns),
            '_orig_index': orig_idx,
        })
    return sections


def _save_fotografico_uploaded_photos(reporte, request, sections):
    from django.utils.text import get_valid_filename
    for index, section in enumerate(sections):
        orig_idx = section.get('_orig_index', index)
        files = request.FILES.getlist(f'section_photos_{orig_idx}') or request.FILES.getlist(f'section_photos_{index}')
        captions_raw = request.POST.get(f'section_captions_{orig_idx}') or request.POST.get(f'section_captions_{index}') or ''
        captions = captions_raw.splitlines()
        existing_count = reporte.fotos.filter(section_index=index).count()
        for order, uploaded in enumerate(files):
            safe_name = get_valid_filename(os.path.basename(uploaded.name))
            path = default_storage.save(
                f'reportes-fotograficos/{reporte.id}/seccion-{index}/{existing_count + order + 1}-{safe_name}',
                uploaded,
            )
            caption = captions[order].strip() if order < len(captions) else ''
            ReporteFotograficoFoto.objects.create(
                reporte=reporte,
                path=path,
                caption=caption or None,
                section_index=index,
                orden=existing_count + order,
            )


@login_required
def fotografico_index(request):
    reportes = _fotografico_queryset_for_user(request.user)
    total_fotos = sum(r.fotos.count() for r in reportes)
    return render(request, 'reportes/fotografico_index.html', {
        'reportes_fotograficos': reportes,
        'total_reportes': reportes.count(),
        'total_fotos': total_fotos,
    })


@login_required
def fotografico_create(request):
    if not _can_create_report(request.user):
        messages.error(request, 'Tu rol no tiene permisos para crear reportes fotográficos.')
        return redirect('reportes.fotografico.index')
    prefill = _fotografico_prefill(request.user, request.GET.get('report_id'), request.GET.get('site_survey_id'))
    reportes = Report.for_user(request.user).order_by('-created_at')[:80]
    surveys = SiteSurvey.for_user(request.user).order_by('-created_at')[:80]
    return render(request, 'reportes/fotografico_form.html', {
        'reporte_fotografico': None,
        'prefill': prefill,
        'reportes': reportes,
        'surveys': surveys,
        'form_action': 'reportes.fotografico.store',
        'sections_json': '[]',
    })


@login_required
def fotografico_store(request):
    if request.method != 'POST' or not _can_create_report(request.user):
        messages.error(request, 'No tienes permiso para crear reportes fotográficos.')
        return redirect('reportes.fotografico.index')
    prefill = _fotografico_prefill(request.user, request.POST.get('report_id'), request.POST.get('site_survey_id'))
    reporte = ReporteFotografico.objects.create(
        report=prefill['report'],
        site_survey=prefill['survey'],
        created_by=request.user,
        fecha=request.POST.get('fecha') or None,
        cliente=request.POST.get('cliente') or None,
        direccion=request.POST.get('direccion') or None,
        servicio=request.POST.get('servicio') or None,
        introduccion=request.POST.get('introduccion') or None,
        preparado_por=request.POST.get('preparado_por') or request.user.name,
        revisado_por=request.POST.get('revisado_por') or None,
        firma_nombre=request.POST.get('firma_nombre') or None,
        firma_cargo=request.POST.get('firma_cargo') or None,
    )
    raw_sections = _fotografico_sections_from_post(request)
    cleaned_sections = [{'title': s['title'], 'description': s['description'], 'columns': s['columns']} for s in raw_sections]
    reporte.sections = cleaned_sections
    reporte.save(update_fields=['sections', 'updated_at'])
    _save_fotografico_uploaded_photos(reporte, request, raw_sections)

    if request.POST.get('import_linked_photos') == '1':
        if reporte.report:
            for idx, r_photo in enumerate(reporte.report.photos.all()):
                if r_photo.path and not reporte.fotos.filter(path=r_photo.path).exists():
                    ReporteFotograficoFoto.objects.create(
                        reporte=reporte,
                        path=r_photo.path,
                        caption=r_photo.descripcion or None,
                        section_index=0,
                        orden=idx,
                    )
        elif reporte.site_survey:
            for idx, s_photo in enumerate(reporte.site_survey.photos.all()):
                if s_photo.path and not reporte.fotos.filter(path=s_photo.path).exists():
                    ReporteFotograficoFoto.objects.create(
                        reporte=reporte,
                        path=s_photo.path,
                        caption=getattr(s_photo, 'descripcion', '') or getattr(s_photo, 'titulo', '') or None,
                        section_index=0,
                        orden=idx,
                    )

    messages.success(request, 'Reporte fotográfico creado correctamente.')
    notify_users(
        admins_and(report_people(reporte.report) if reporte.report else []),
        title=f'Nuevo reporte fotográfico #{reporte.id}',
        body=f'{request.user.name} creó un reporte fotográfico para {reporte.cliente or "Sin cliente"}.',
        link_url=f'/reportes/fotografico/{reporte.id}/edit/',
        level='info',
        category='fotograficos',
        target_type='reporte_fotografico',
        target_id=reporte.id,
        actor=request.user,
        exclude_actor=True,
    )
    if request.POST.get('action') == 'download':
        return redirect('reportes.fotografico.export', pk=reporte.id)
    return redirect('reportes.fotografico.edit', pk=reporte.id)


@login_required
def fotografico_edit(request, pk):
    reporte = get_object_or_404(_fotografico_queryset_for_user(request.user), pk=pk)
    if request.method == 'POST':
        linked_report = Report.for_user(request.user).filter(pk=request.POST.get('report_id')).first() if request.POST.get('report_id') else None
        linked_survey = _survey_for_report_user(request.user, request.POST.get('site_survey_id'))
        reporte.report = linked_report
        reporte.site_survey = linked_survey
        reporte.fecha = request.POST.get('fecha') or None
        reporte.cliente = request.POST.get('cliente') or None
        reporte.direccion = request.POST.get('direccion') or None
        reporte.servicio = request.POST.get('servicio') or None
        reporte.introduccion = request.POST.get('introduccion') or None
        reporte.preparado_por = request.POST.get('preparado_por') or request.user.name
        reporte.revisado_por = request.POST.get('revisado_por') or None
        reporte.firma_nombre = request.POST.get('firma_nombre') or None
        reporte.firma_cargo = request.POST.get('firma_cargo') or None

        deleted_ids = request.POST.getlist('deleted_photo_ids')
        for pid in deleted_ids:
            try:
                photo_to_del = reporte.fotos.filter(pk=int(pid)).first()
                if photo_to_del:
                    try:
                        if photo_to_del.path and default_storage.exists(photo_to_del.path):
                            default_storage.delete(photo_to_del.path)
                    except Exception:
                        pass
                    photo_to_del.delete()
            except (TypeError, ValueError):
                pass

        raw_sections = _fotografico_sections_from_post(request)
        cleaned_sections = [{'title': s['title'], 'description': s['description'], 'columns': s['columns']} for s in raw_sections]
        reporte.sections = cleaned_sections
        reporte.save()

        for photo in reporte.fotos.all():
            new_caption = request.POST.get(f'existing_caption_{photo.id}')
            new_sec = request.POST.get(f'existing_section_{photo.id}')
            updated_fields = []
            if new_caption is not None and new_caption.strip() != (photo.caption or ''):
                photo.caption = new_caption.strip() or None
                updated_fields.append('caption')
            if new_sec is not None:
                try:
                    s_idx = int(new_sec)
                    if s_idx != photo.section_index:
                        photo.section_index = s_idx
                        updated_fields.append('section_index')
                except (TypeError, ValueError):
                    pass
            if updated_fields:
                photo.save(update_fields=updated_fields)

        _save_fotografico_uploaded_photos(reporte, request, raw_sections)

        if request.POST.get('import_linked_photos') == '1':
            target_sec = 0
            if reporte.report:
                for idx, r_photo in enumerate(reporte.report.photos.all()):
                    if r_photo.path and not reporte.fotos.filter(path=r_photo.path).exists():
                        ReporteFotograficoFoto.objects.create(
                            reporte=reporte,
                            path=r_photo.path,
                            caption=r_photo.descripcion or None,
                            section_index=target_sec,
                            orden=idx,
                        )
            elif reporte.site_survey:
                for idx, s_photo in enumerate(reporte.site_survey.photos.all()):
                    if s_photo.path and not reporte.fotos.filter(path=s_photo.path).exists():
                        ReporteFotograficoFoto.objects.create(
                            reporte=reporte,
                            path=s_photo.path,
                            caption=getattr(s_photo, 'descripcion', '') or getattr(s_photo, 'titulo', '') or None,
                            section_index=target_sec,
                            orden=idx,
                        )

        messages.success(request, 'Reporte fotográfico actualizado correctamente.')
        notify_users(
            admins_and(report_people(reporte.report) if reporte.report else []),
            title=f'Reporte fotográfico #{reporte.id} actualizado',
            body=f'{request.user.name} actualizó el reporte fotográfico de {reporte.cliente or "Sin cliente"}.',
            link_url=f'/reportes/fotografico/{reporte.id}/edit/',
            level='info',
            category='fotograficos',
            target_type='reporte_fotografico',
            target_id=reporte.id,
            actor=request.user,
            exclude_actor=True,
        )
        if request.POST.get('action') == 'download':
            return redirect('reportes.fotografico.export', pk=reporte.id)
        return redirect('reportes.fotografico.edit', pk=reporte.id)

    reportes = Report.for_user(request.user).order_by('-created_at')[:80]
    surveys = SiteSurvey.for_user(request.user).order_by('-created_at')[:80]

    photos_by_section = {}
    for photo in reporte.fotos.all():
        photos_by_section.setdefault(photo.section_index, []).append({
            'id': photo.id,
            'url': f'/media/{photo.path}',
            'caption': photo.caption or '',
            'section_index': photo.section_index,
            'orden': photo.orden,
        })

    sections_list = reporte.sections or []
    if not sections_list and photos_by_section:
        max_idx = max(photos_by_section.keys())
        sections_list = [{'title': f'Sección {i + 1}', 'description': '', 'columns': 2} for i in range(max_idx + 1)]

    sections_with_photos = []
    for idx, sec in enumerate(sections_list):
        s_dict = dict(sec)
        s_dict['photos'] = photos_by_section.get(idx, [])
        sections_with_photos.append(s_dict)

    orphaned = []
    for sec_idx, p_list in photos_by_section.items():
        if sec_idx >= len(sections_list):
            orphaned.extend(p_list)
    if orphaned:
        if not sections_with_photos:
            sections_with_photos.append({'title': 'Evidencias', 'description': '', 'columns': 2, 'photos': orphaned})
        else:
            sections_with_photos[0]['photos'].extend(orphaned)

    prefill_data = _fotografico_prefill(request.user, reporte.report_id, reporte.site_survey_id)
    return render(request, 'reportes/fotografico_form.html', {
        'reporte_fotografico': reporte,
        'prefill': {
            'report': reporte.report,
            'survey': reporte.site_survey,
            'cliente': reporte.cliente or '',
            'direccion': reporte.direccion or '',
            'fecha': reporte.fecha.isoformat() if reporte.fecha else '',
            'servicio': reporte.servicio or '',
            'available_photos': prefill_data.get('available_photos', []),
        },
        'reportes': reportes,
        'surveys': surveys,
        'form_action': 'reportes.fotografico.update',
        'sections_json': json.dumps(sections_with_photos),
    })


@login_required
def fotografico_delete(request, pk):
    if request.method != 'POST':
        messages.error(request, 'Método no permitido.')
        return redirect('reportes.fotografico.index')
    reporte = get_object_or_404(_fotografico_queryset_for_user(request.user), pk=pk)
    for photo in reporte.fotos.all():
        try:
            if photo.path and default_storage.exists(photo.path):
                default_storage.delete(photo.path)
        except Exception:
            pass
    reporte_id = reporte.id
    reporte_cliente = reporte.cliente or 'Sin cliente'
    reporte.delete()
    notify_users(
        admins_and([]),
        title=f'Reporte fotográfico #{reporte_id} eliminado',
        body=f'{request.user.name} eliminó el reporte fotográfico de {reporte_cliente}.',
        link_url='/reportes/fotografico/',
        level='warning',
        category='fotograficos',
        target_type='reporte_fotografico',
        target_id=reporte_id,
        actor=request.user,
        exclude_actor=True,
    )
    messages.success(request, 'Reporte fotográfico eliminado correctamente.')
    return redirect('reportes.fotografico.index')


@login_required
def fotografico_delete_photo(request, pk, photo_id):
    if request.method != 'POST':
        return JsonResponse({'ok': False, 'error': 'Método no permitido'}, status=405)
    reporte = get_object_or_404(_fotografico_queryset_for_user(request.user), pk=pk)
    photo = get_object_or_404(reporte.fotos, pk=photo_id)
    try:
        if photo.path and default_storage.exists(photo.path):
            default_storage.delete(photo.path)
    except Exception:
        pass
    photo.delete()
    notify_users(
        admins_and(report_people(reporte.report) if reporte.report else []),
        title=f'Foto eliminada en reporte fotográfico #{reporte.id}',
        body=f'{request.user.name} eliminó una fotografía del reporte fotográfico de {reporte.cliente or "Sin cliente"}.',
        link_url=f'/reportes/fotografico/{reporte.id}/edit/',
        level='warning',
        category='fotograficos',
        target_type='reporte_fotografico',
        target_id=reporte.id,
        actor=request.user,
        exclude_actor=True,
    )
    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('accept', ''):
        return JsonResponse({'ok': True, 'photo_id': photo_id})
    messages.success(request, 'Fotografía eliminada.')
    return redirect('reportes.fotografico.edit', pk=pk)


def _fotografico_photo_path(photo):
    try:
        if default_storage.exists(photo.path):
            return default_storage.path(photo.path)
    except Exception:
        pass
    candidate = os.path.join(settings.MEDIA_ROOT, photo.path)
    return candidate if os.path.exists(candidate) else None


@login_required
def fotografico_export(request, pk):
    reporte = get_object_or_404(_fotografico_queryset_for_user(request.user), pk=pk)
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.4)
    section.bottom_margin = Inches(0.4)
    section.left_margin = Inches(0.45)
    section.right_margin = Inches(0.45)
    styles = document.styles
    styles['Normal'].font.name = 'Arial'
    styles['Normal'].font.size = Pt(10)

    logo_path = os.path.join(settings.BASE_DIR, 'static', 'assets', 'img', 'gds-logo-styled.png')
    header = document.add_table(rows=1, cols=3)
    header.autofit = False
    header.columns[0].width = Inches(1.6)
    header.columns[1].width = Inches(4.3)
    header.columns[2].width = Inches(1.3)
    if os.path.exists(logo_path):
        header.cell(0, 0).paragraphs[0].add_run().add_picture(logo_path, width=Inches(1.4))

    center = header.cell(0, 1)
    title = center.paragraphs[0]
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run('REPORTE FOTOGRÁFICO')
    run.bold = True
    run.font.size = Pt(13)

    if reporte.fecha:
        fecha_str = f"{reporte.fecha.day} de {SPANISH_MONTHS[reporte.fecha.month]} de {reporte.fecha.year}"
    else:
        fecha_str = 'Sin fecha registrada'

    info = [
        ('FECHA:', fecha_str),
        ('CLIENTE:', reporte.cliente or 'No especificado'),
        ('DIRECCIÓN:', reporte.direccion or 'No especificada'),
        ('SERVICIO:', reporte.servicio or 'No especificado'),
    ]
    info_table = center.add_table(rows=len(info), cols=2)
    info_table.autofit = False
    info_table.columns[0].width = Inches(1.1)
    info_table.columns[1].width = Inches(3.2)
    for r_idx, (label, val) in enumerate(info):
        c0 = info_table.cell(r_idx, 0)
        c1 = info_table.cell(r_idx, 1)
        c0.text = label
        c1.text = str(val)
        c0.paragraphs[0].runs[0].font.bold = True
        c0.paragraphs[0].runs[0].font.size = Pt(9)
        c1.paragraphs[0].runs[0].font.size = Pt(9)
        c0.paragraphs[0].paragraph_format.space_after = Pt(2)
        c1.paragraphs[0].paragraph_format.space_after = Pt(2)

    document.add_paragraph()

    if reporte.introduccion:
        p_intro = document.add_paragraph(reporte.introduccion)
        p_intro.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p_intro.paragraph_format.space_after = Pt(12)

    photos_by_section = {}
    for photo in reporte.fotos.all():
        photos_by_section.setdefault(photo.section_index, []).append(photo)

    sections_data = reporte.sections or []
    if not sections_data and photos_by_section:
        sections_data = [{'title': 'Evidencias del Servicio', 'description': '', 'columns': 2}]

    for index, section_data in enumerate(sections_data):
        if index > 0:
            document.add_page_break()
        heading = document.add_paragraph()
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        heading.paragraph_format.space_after = Pt(8)
        heading_run = heading.add_run(section_data.get('title') or f'Sección {index + 1}')
        heading_run.bold = True
        heading_run.font.size = Pt(13)

        if section_data.get('description'):
            desc = document.add_paragraph(section_data['description'])
            desc.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            desc.paragraph_format.space_after = Pt(8)

        photos = photos_by_section.get(index, [])
        columns = int(section_data.get('columns') or 2)
        if columns not in (2, 3):
            columns = 2

        for offset in range(0, len(photos), columns):
            row_photos = photos[offset:offset + columns]
            table = document.add_table(rows=1, cols=columns)
            table.autofit = False
            col_width = Inches(7.0 / columns)
            for col in range(columns):
                cell = table.cell(0, col)
                cell.width = col_width
                if col < len(row_photos):
                    p_photo = row_photos[col]
                    path = _fotografico_photo_path(p_photo)
                    if path and os.path.exists(path):
                        try:
                            p_img = cell.paragraphs[0]
                            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            p_img.paragraph_format.space_after = Pt(3)
                            p_img.add_run().add_picture(path, width=Inches(6.8 / columns))
                        except Exception:
                            cell.paragraphs[0].text = '[Imagen no disponible]'
                            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                    else:
                        cell.paragraphs[0].text = '[Imagen pendiente]'
                        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER

                    caption_text = (p_photo.caption or 'Evidencia fotográfica').strip()
                    caption_p = cell.add_paragraph()
                    caption_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    caption_p.paragraph_format.space_after = Pt(6)
                    c_run = caption_p.add_run(caption_text)
                    c_run.font.size = Pt(9)
                    c_run.font.italic = True
                else:
                    cell.text = ''
            document.add_paragraph()

    if reporte.firma_nombre or reporte.firma_cargo or reporte.firma_path or reporte.preparado_por:
        document.add_paragraph().paragraph_format.space_before = Pt(14)
        p_atn = document.add_paragraph('ATENTAMENTE')
        p_atn.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_atn.runs[0].bold = True
        p_atn.paragraph_format.space_after = Pt(6)

        if reporte.firma_path:
            firma_img_path = os.path.join(settings.MEDIA_ROOT, reporte.firma_path)
            if not os.path.exists(firma_img_path) and default_storage.exists(reporte.firma_path):
                firma_img_path = default_storage.path(reporte.firma_path)
            if os.path.exists(firma_img_path):
                try:
                    p_sig = document.add_paragraph()
                    p_sig.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_sig.paragraph_format.space_after = Pt(3)
                    p_sig.add_run().add_picture(firma_img_path, width=Inches(1.8))
                except Exception:
                    pass
        else:
            p_line = document.add_paragraph('_________________________________')
            p_line.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_line.paragraph_format.space_after = Pt(3)

        p_name = document.add_paragraph(reporte.firma_nombre or reporte.preparado_por or 'Representante GDS')
        p_name.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_name.runs[0].bold = True
        p_name.paragraph_format.space_after = Pt(2)

        p_cargo = document.add_paragraph(reporte.firma_cargo or 'REPRESENTANTE LEGAL DE GDS')
        p_cargo.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cargo.runs[0].font.size = Pt(9)

    buffer = BytesIO()
    document.save(buffer)
    buffer.seek(0)
    response = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    response['Content-Disposition'] = f'attachment; filename=Reporte_Fotografico_{reporte.id:05d}.docx'
    return response


@login_required
def create(request):
    user = request.user
    if not _can_create_report(user):
        messages.error(request, 'Tu rol no tiene permisos para crear reportes.')
        return redirect('reportes.index')
    vehiculos = Vehicle.objects.order_by('nombre')
    recent_surveys = SiteSurvey.for_user(user).order_by('-created_at').values(
        'id', 'cliente_nombre', 'titulo_proyecto', 'fecha', 'ciudad'
    )[:20]

    preloaded_survey = None
    if request.GET.get('site_survey_id'):
        preloaded_survey = _survey_for_report_user(user, request.GET['site_survey_id'])

    return render(request, 'reportes/create.html', {
        'vehiculos': vehiculos,
        'conductores': _visit_driver_options(),
        'recent_surveys': list(recent_surveys),
        'preloaded_survey': preloaded_survey,
        'preloaded_survey_payload': json.dumps(_report_survey_payload(preloaded_survey)),
    })


def _extract_materials_from_quote_pdf(pdf_path):
    from cotizaciones.pdf_vista_tecnica import _find_executable
    pdftotext = _find_executable('pdftotext.exe') or _find_executable('pdftotext')
    if not pdftotext:
        raise RuntimeError("No se encontró el ejecutable pdftotext para procesar el PDF.")

    res = subprocess.run(
        [pdftotext, '-layout', str(pdf_path), '-'],
        capture_output=True,
        text=True,
        encoding='utf-8',
        errors='ignore',
        timeout=30,
    )
    if res.returncode != 0 and not res.stdout:
        raise RuntimeError("pdftotext no pudo procesar el archivo PDF.")

    lines = (res.stdout or '').splitlines()
    units = r'(?:PZA|PZAS|MTS|METROS|SERV|SERVICIO|SERVICIOS|PAQ|PAQUETE|JGO|JUEGO|LOTE|PIEZA|PIEZAS|MT|M|KG|BOBINA|TRAMO|CJA|CAJA)'
    row_re = re.compile(
        rf'^\s*(\d+)\s+(\d+(?:\.\d+)?)\s+(.+?)\s+({units})\b',
        re.IGNORECASE
    )
    fallback_re = re.compile(
        r'^\s*(\d+)\s+(\d+(?:\.\d+)?)\s+(.+?)(?:\s+(?:M\.N\.|USD|MXN|\$|\d+\.\d{2}))',
        re.IGNORECASE
    )

    materials = []
    seen_partidas = set()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue

        upper_stripped = stripped.upper()
        if 'PARTIDA' in upper_stripped and 'CANTIDAD' in upper_stripped:
            continue
        if 'CONMUTADORES | CABLEADO' in upper_stripped:
            continue
        if 'GRUPO DESARROLLADOR DE SISTEMAS' in upper_stripped:
            continue
        if 'SUBTOTAL' in upper_stripped or 'TOTAL' in upper_stripped or 'I.V.A.' in upper_stripped or 'IVA' in upper_stripped:
            continue

        m = row_re.match(line)
        if m:
            partida, qty_str, desc, unit = m.groups()
            partida_num = int(partida)
            if partida_num not in seen_partidas:
                seen_partidas.add(partida_num)
                qty = float(qty_str)
                qty_val = int(qty) if qty.is_integer() else qty
                clean_name = desc.strip()
                if clean_name:
                    materials.append({
                        'partida': partida_num,
                        'name': clean_name,
                        'qty': qty_val,
                        'unit': unit.strip().upper(),
                    })
        else:
            m2 = fallback_re.match(line)
            if m2:
                partida, qty_str, desc = m2.groups()
                partida_num = int(partida)
                if partida_num not in seen_partidas:
                    seen_partidas.add(partida_num)
                    qty = float(qty_str)
                    qty_val = int(qty) if qty.is_integer() else qty
                    clean_name = desc.strip()
                    if clean_name:
                        materials.append({
                            'partida': partida_num,
                            'name': clean_name,
                            'qty': qty_val,
                            'unit': '',
                        })

    return materials


@login_required
def quote_materials(request, survey_id):
    user = request.user
    survey = _survey_for_report_user(user, survey_id)
    if not survey:
        return JsonResponse({
            'success': False,
            'error': 'Site Survey no encontrado o no tienes permisos para consultarlo.',
        }, status=404)

    cotizaciones = Cotizacion.objects.filter(site_survey=survey)
    valid_statuses = [
        Cotizacion.STATUS_VALIDADA_ADMIN,
        Cotizacion.STATUS_VALIDADA_PROYECTISTA,
    ]
    cotizacion = (
        cotizaciones.filter(status__in=valid_statuses).exclude(archivo_path__isnull=True).exclude(archivo_path='').order_by('-id').first()
        or cotizaciones.exclude(archivo_path__isnull=True).exclude(archivo_path='').order_by('-id').first()
    )

    if not cotizacion or not cotizacion.archivo_path:
        return JsonResponse({
            'success': False,
            'error': 'El Site Survey seleccionado no tiene una cotización vinculada con archivo.',
        }, status=404)

    try:
        file_path = Path(default_storage.path(cotizacion.archivo_path))
    except Exception:
        file_path = Path(settings.MEDIA_ROOT) / cotizacion.archivo_path

    if not file_path.exists():
        return JsonResponse({
            'success': False,
            'error': f'El archivo de la cotización #{cotizacion.id} no se encuentra en el servidor.',
        }, status=404)

    if not str(file_path).lower().endswith('.pdf'):
        return JsonResponse({
            'success': False,
            'error': 'El archivo de la cotización no está en formato PDF (solo se admiten cotizaciones en PDF).',
        }, status=400)

    try:
        materials = _extract_materials_from_quote_pdf(file_path)
    except Exception as exc:
        return JsonResponse({
            'success': False,
            'error': f'No fue posible leer el archivo de la cotización: {str(exc)}',
        }, status=500)

    return JsonResponse({
        'success': True,
        'cotizacion_id': cotizacion.id,
        'cotizacion_nombre': cotizacion.archivo_nombre,
        'materials': materials,
    })



@login_required
def store(request):
    if request.method != 'POST':
        return redirect('reportes.create')

    user = request.user
    if not _can_create_report(user):
        messages.error(request, 'Tu rol no tiene permisos para crear reportes.')
        return redirect('reportes.index')

    try:
        with transaction.atomic():
            # Build the main report data
            def _json_or_str(val):
                """Normalize falla_comun: may be JSON array or plain string."""
                if not val:
                    return val
                try:
                    decoded = json.loads(val)
                    if isinstance(decoded, list):
                        return ', '.join(decoded)
                except (json.JSONDecodeError, TypeError):
                    pass
                return val

            can_assign_personnel = _can_assign_report_personnel(user)
            visita_fechas = _post_list(request, 'visita_fecha') if can_assign_personnel else []
            visita_inicios = _post_list(request, 'visita_inicio') if can_assign_personnel else []
            visita_fines = _post_list(request, 'visita_fin') if can_assign_personnel else []
            visita_personal = _post_list(request, 'visita_personal') if can_assign_personnel else []
            visita_conductores = _post_list(request, 'visita_conductor_id') if user.role == 'admin' else []
            visita_colaboradores = _post_list(request, 'visita_colaboradores_externos') if can_assign_personnel else []
            all_visita_techs = [p.strip() for vp in visita_personal if vp for p in vp.split(',') if p.strip()]
            unique_visita_techs = ', '.join(dict.fromkeys(all_visita_techs)) if all_visita_techs else None
            site_survey = _survey_for_report_user(user, request.POST.get('site_survey_id'))
            survey_materials_text = '\n'.join(_split_site_materials(site_survey.materiales_sugeridos)) if site_survey else None
            survey_service_text = _first_value(
                getattr(site_survey, 'servicios_propuestos', None),
                getattr(site_survey, 'descripcion', None),
            ) if site_survey else None

            
            data = {
                
                'fecha': _date_or_none(visita_fechas[0]) if visita_fechas else None,
                # Estas horas corresponden al traslado completo del servicio
                # (salida y regreso a oficina), no al horario programado de la visita.
                'hora_inicio': None,
                'hora_fin': None,
                'cliente': _first_value(request.POST.get('cliente'), getattr(site_survey, 'cliente_nombre', None)),
                'direccion': _first_value(request.POST.get('direccion'), getattr(site_survey, 'cliente_direccion', None)),
                'cliente_telefono': _first_value(request.POST.get('cliente_telefono'), request.POST.get('telefono'), getattr(site_survey, 'cliente_telefono', None)),
                'cliente_contacto': _first_value(request.POST.get('cliente_contacto'), request.POST.get('contacto'), getattr(site_survey, 'cliente_contacto', None)),
                'ciudad': _first_value(request.POST.get('ciudad'), request.POST.get('municipio'), getattr(site_survey, 'ciudad', None)),
                'tecnicos': _first_value(
                    request.POST.get('tecnicos'),
                    unique_visita_techs,
                    getattr(site_survey, 'tecnico_nombre', None),
                    getattr(site_survey, 'personal_ejecucion', None),
                ) if can_assign_personnel else None,
                'proyectista': _first_value(request.POST.get('proyectista'), getattr(site_survey, 'proyectista', None)) if can_assign_personnel else None,
                'cotizado_por': getattr(site_survey, 'cotizador_nombre', None) if site_survey else None,
                'tipo_servicio': request.POST.get('tipo_servicio') or None,
                'cotizacion_numero': _first_value(request.POST.get('cotizacion_numero'), f'Site Survey #{site_survey.id}' if site_survey else None),
                'inst_especificacion': request.POST.get('inst_especificacion') or None,
                'inst_descripcion': _first_value(request.POST.get('inst_descripcion'), survey_service_text),
                'falla_comun': _json_or_str(request.POST.get('falla_comun')),
                'falla_otro': request.POST.get('falla_otro') or None,
                'solucion': request.POST.get('solucion') or None,
                'materiales_extras': _first_value(request.POST.get('materiales_extras'), survey_materials_text),
                'validado_por': request.POST.get('validado_por') or None,
                'validado_ref': request.POST.get('validado_ref') or None,
                'firma_cliente': request.POST.get('firma_cliente') or None,
                'lat': _decimal_or_none(_first_value(request.POST.get('lat'), getattr(site_survey, 'lat', None))),
                'lng': _decimal_or_none(_first_value(request.POST.get('lng'), getattr(site_survey, 'lng', None))),
                'forma_pago': (
                    request.POST.get('forma_pago') or None
                ) if _can_manage_payment_method(user) else None,
                'notas': request.POST.get('notas') or None,
                'site_survey': site_survey,
                'created_by': user,
                'fecha_limite_entrega': _datetime_or_none(request.POST.get('fecha_limite_entrega')) if user.role == 'admin' else None,
                # El alta administrativa es una asignación inicial. Puede
                # guardarse sin datos completos para que el técnico la
                # continúe durante el servicio y la cierre después.
                'status': Report.STATUS_ASIGNADO if user.role == 'admin' else Report.STATUS_COMPLETADO,
                'ultima_actividad': timezone.now(),
                
            }

            vehicle_id = request.POST.get('vehicle_id')
            if vehicle_id:
                try:
                    data['vehicle_id'] = int(vehicle_id)
                except (ValueError, TypeError):
                    pass

            report = Report.objects.create(**data)
            if (report.cliente or '').strip():
                from mobile_api.client_history import register_report_client
                register_report_client(report)

            # Save visit records
            for i, fecha in enumerate(visita_fechas):
                hora_inicio = visita_inicios[i] if i < len(visita_inicios) else None
                hora_fin = visita_fines[i] if i < len(visita_fines) else None
                parsed_fecha = _date_or_none(fecha)
                parsed_inicio = _time_or_none(hora_inicio)
                parsed_fin = _time_or_none(hora_fin)
                personal_str = (visita_personal[i] if i < len(visita_personal) else None) or None
                driver = _visit_driver_from_id(
                    visita_conductores[i] if i < len(visita_conductores) else None
                )
                personal_str = _visit_personal_with_driver(personal_str, driver)
                colab_str = (visita_colaboradores[i] if i < len(visita_colaboradores) else None) or None
                if parsed_fecha or parsed_inicio or parsed_fin or personal_str or driver or colab_str:
                    ReporteVisita.objects.create(
                        reporte=report,
                        conductor=driver,
                        fecha=parsed_fecha,
                        hora_inicio=parsed_inicio,
                        hora_fin=parsed_fin,
                        personal=personal_str,
                        colaboradores_externos=colab_str,
                    )


            mat_nombres = request.POST.getlist('mat_nombre')
            mat_qtys = request.POST.getlist('mat_qty')
            for i, nombre in enumerate(mat_nombres):
                if nombre.strip():
                    try:
                        cantidad = int(mat_qtys[i]) if i < len(mat_qtys) and mat_qtys[i] else 1
                    except (TypeError, ValueError):
                        cantidad = 1
                    cantidad = max(cantidad, 1)
                    ReportMaterial.objects.create(
                        report=report,
                        nombre=nombre,
                        cantidad=cantidad,
                        user=user,
                    )

            # Save photos
            fotos = request.FILES.getlist('fotos')
            foto_descs = request.POST.getlist('foto_descripcion')
            for i, foto in enumerate(fotos):
                desc = foto_descs[i] if i < len(foto_descs) else None
                # Save to media/reportes/
                # pyrefly: ignore [missing-import]
                from django.core.files.storage import default_storage
                path = default_storage.save(f'reportes/{foto.name}', foto)
                ReportPhoto.objects.create(
                    report=report,
                    path=path,
                    descripcion=desc,
                    user=user,
                )

        # Las notificaciones no deben invalidar un reporte ya guardado. Si el
        # servicio de notificaciones tiene un problema, el admin debe seguir
        # viendo el reporte y recibir un aviso claro para reintentar después.
        try:
            # Primero usamos los valores del POST porque son la selección más
            # reciente del admin; el reporte conserva esos mismos valores como
            # texto para mantener compatibilidad con registros existentes.
            selected_people = [
                request.POST.get('tecnicos'),
                request.POST.get('proyectista'),
                *visita_personal,
            ]
            assigned_users = users_by_names(*selected_people)
            if not assigned_users:
                assigned_users = report_people(report)
            notify_users(
                admins_and(assigned_users + [user]),
                title=f'Nuevo Reporte #{report.id}',
                body=f'{report.cliente or "Sin cliente"} fue creado por {user.name}.',
                link_url=f'/reportes/{report.id}/edit/',
                level='info',
                category='reportes',
                target_type='reporte',
                target_id=report.id,
                actor=user,
            )
            if any(value for value in selected_people) and not assigned_users:
                messages.warning(
                    request,
                    'El reporte se guardó, pero no se encontró una cuenta activa para alguno de los nombres asignados.'
                )
        except Exception:
            logger.exception('No se pudo notificar la asignación del reporte %s', report.id)
            messages.warning(
                request,
                f'Reporte #{report.id} guardado, pero no se pudieron generar las notificaciones del personal asignado.'
            )
        messages.success(request, f'Reporte #{report.id} guardado con éxito.')
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'success': True, 'id': report.id}, status=201)
        return redirect('reportes.index')

    except Exception as e:
        logger.exception('Error al guardar el reporte desde el formulario de creación')
        if request.headers.get('x-requested-with') == 'XMLHttpRequest':
            return JsonResponse({'success': False, 'error': str(e)}, status=400)
        messages.error(request, f'Error al guardar el reporte: {e}')
        return redirect('reportes.create')

@login_required
def admin_expenses(request, pk):
    if not _can_manage_report_expenses(request.user):
        return HttpResponseForbidden('Solo el administrador puede consultar los gastos del reporte.')

    report = get_object_or_404(Report.objects.all(), pk=pk)
    expense = None
    expense_id = request.POST.get('expense_id') if request.method == 'POST' else request.GET.get('edit')
    if expense_id:
        expense = get_object_or_404(ReportExpense, pk=expense_id, report=report)

    if request.method == 'POST':
        old_receipt_name = expense.receipt.name if expense and expense.receipt else None
        form = ReportExpenseForm(request.POST, request.FILES, instance=expense)
        if form.is_valid():
            saved_expense = form.save(commit=False)
            saved_expense.report = report
            if not saved_expense.pk:
                saved_expense.created_by = request.user

            remove_receipt = request.POST.get('remove_receipt') == '1'
            if remove_receipt:
                saved_expense.receipt = None
            saved_expense.save()

            receipt_replaced = bool(request.FILES.get('receipt'))
            if old_receipt_name and (remove_receipt or receipt_replaced):
                if old_receipt_name != getattr(saved_expense.receipt, 'name', None):
                    default_storage.delete(old_receipt_name)

            action = 'actualizado' if expense else 'registrado'
            notify_users(
                admins_and(report_people(report)),
                title=f'Gasto {action} en Reporte #{report.pk}',
                body=f'{request.user.name} ha {action} un gasto ({saved_expense.get_category_display()}: {saved_expense.concept} por ${saved_expense.amount}) en {report.cliente or "Sin cliente"}.',
                link_url=f'/reportes/{report.pk}/gastos/',
                level='info',
                category='gastos',
                target_type='reporte',
                target_id=report.pk,
                actor=request.user,
                exclude_actor=True,
            )
            messages.success(request, f'Gasto {action} correctamente.')
            return redirect('reportes.admin_expenses', pk=report.pk)
    else:
        form = ReportExpenseForm(instance=expense)

    expenses = report.admin_expenses.select_related('created_by').all()
    total = expenses.aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
    return render(request, 'reportes/admin_expenses.html', {
        'report': report,
        'expenses': expenses,
        'expenses_total': total,
        'expense_form': form,
        'editing_expense': expense,
        'external_api_base_url': getattr(settings, 'EXTERNAL_EXPENSES_API_BASE_URL', ''),
        'external_api_path': getattr(settings, 'EXTERNAL_EXPENSES_API_PATH', '/api/v1/comprobaciones-viaje/'),
        'external_api_has_token': bool(getattr(settings, 'EXTERNAL_EXPENSES_API_TOKEN', '')),
    })


@login_required
def admin_expenses_external_preview(request, pk):
    if not _can_manage_report_expenses(request.user):
        return JsonResponse({'success': False, 'error': 'Solo el administrador puede consultar gastos externos.'}, status=403)
    if request.method not in ('GET', 'POST'):
        return JsonResponse({'success': False, 'error': 'Método no permitido.'}, status=405)

    get_object_or_404(Report.objects.all(), pk=pk)
    from .external_expenses import ExternalExpensesError, fetch_external_expenses, selection_signature

    if request.method == 'POST':
        try:
            body = json.loads(request.body.decode('utf-8') or '{}')
        except (json.JSONDecodeError, UnicodeDecodeError):
            body = {}
        if not isinstance(body, dict) or 'base_url' in body or 'token' in body:
            return JsonResponse({'success': False, 'error': 'Configuración externa no permitida.'}, status=400)
    else:
        body = request.GET
    if 'base_url' in body or 'token' in body or 'X-External-Token' in request.headers:
        return JsonResponse({'success': False, 'error': 'Configuración externa no permitida.'}, status=400)
    filters = {}
    for name, low, high in (('despues_de', 0, 2**63 - 1), ('limite', 1, 50)):
        if name in body:
            value = str(body[name])
            if not value.isascii() or not value.isdigit() or len(value) > 19 or not low <= int(value) <= high:
                return JsonResponse({'success': False, 'error': 'Paginación inválida.'}, status=400)
            filters[name] = int(value)
    try:
        result = fetch_external_expenses(filters=filters)
        for item in result['items']:
            if item.get('receipt_id') and not item['already_imported']:
                item['signature'] = selection_signature(pk, request.user.pk, item)
        response = JsonResponse({'success': True, 'count': len(result['items']), **result})
        response['Cache-Control'] = 'private, no-store'
        return response
    except ExternalExpensesError as exc:
        return JsonResponse({'success': False, 'error': str(exc)}, status=400)


@login_required
def admin_expenses_external_import(request, pk):
    if not _can_manage_report_expenses(request.user):
        return JsonResponse({'success': False, 'error': 'Solo el administrador puede importar gastos externos.'}, status=403)
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido.'}, status=405)

    report = get_object_or_404(Report.objects.all(), pk=pk)
    from .external_expenses import ExternalExpensesError, import_selection

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse({'success': False, 'error': 'Payload JSON inválido.'}, status=400)

    try:
        summary = import_selection(report, request.user, payload)
        return JsonResponse({
            'success': True,
            **summary,
            'message': f"Se importaron {summary['created_count']} gasto(s) y se omitieron {summary['skipped_count']} duplicado(s) o inválidos.",
        })
    except ExternalExpensesError as exc:
        return JsonResponse({'success': False, 'error': str(exc)}, status=400)


@login_required
def admin_expense_receipt(request, pk, expense_id):
    if not _can_manage_report_expenses(request.user):
        return HttpResponseForbidden('Solo el administrador puede consultar comprobantes.')

    expense = get_object_or_404(ReportExpense, pk=expense_id, report_id=pk)
    if not expense.receipt:
        raise Http404('Este gasto no tiene comprobante.')

    try:
        receipt_file = expense.receipt.open('rb')
    except FileNotFoundError as exc:
        raise Http404('No se encontró el comprobante.') from exc
    return FileResponse(
        receipt_file,
        as_attachment=True,
        filename=Path(expense.receipt.name).name,
    )


@login_required
def admin_expense_delete(request, pk, expense_id):
    if not _can_manage_report_expenses(request.user):
        return HttpResponseForbidden('Solo el administrador puede eliminar gastos.')
    if request.method != 'POST':
        return redirect('reportes.admin_expenses', pk=pk)

    expense = get_object_or_404(ReportExpense, pk=expense_id, report_id=pk)
    receipt_name = expense.receipt.name if expense.receipt else None
    report = expense.report
    expense_summary = f'{expense.get_category_display()}: {expense.concept} por ${expense.amount}'
    expense.delete()
    if receipt_name:
        default_storage.delete(receipt_name)
    notify_users(
        admins_and(report_people(report)),
        title=f'Gasto eliminado en Reporte #{report.pk}',
        body=f'{request.user.name} eliminó un gasto ({expense_summary}) en {report.cliente or "Sin cliente"}.',
        link_url=f'/reportes/{report.pk}/gastos/',
        level='warning',
        category='gastos',
        target_type='reporte',
        target_id=report.pk,
        actor=request.user,
        exclude_actor=True,
    )
    messages.success(request, 'Gasto eliminado correctamente.')
    return redirect('reportes.admin_expenses', pk=pk)


@login_required
def edit(request, pk):
    user = request.user
    report = get_object_or_404(
        Report.for_user(user).prefetch_related('photos__user', 'materials', 'visitas'),
        pk=pk
    )
    is_locked = report.esta_bloqueado_para_usuario(user)
    vehiculos = Vehicle.objects.order_by('nombre')
    return render(request, 'reportes/edit.html', {
        'report': report,
        'vehiculos': vehiculos,
        'conductores': _visit_driver_options(),
        'is_locked': is_locked,
    })



@login_required
def update(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if user.role in ('admin_ventas', 'cotizadores'):
        if report.status == Report.STATUS_CANCELADO:
            messages.error(request, 'Este reporte está cancelado.')
            return redirect('reportes.edit', pk=pk)
        report.cliente = request.POST.get('cliente') or None
        report.direccion = request.POST.get('direccion') or None
        report.cliente_telefono = request.POST.get('cliente_telefono') or request.POST.get('telefono') or None
        report.cliente_contacto = request.POST.get('cliente_contacto') or request.POST.get('contacto') or None
        report.ciudad = request.POST.get('ciudad') or request.POST.get('municipio') or None
        report.lat = _decimal_or_none(request.POST.get('lat'))
        report.lng = _decimal_or_none(request.POST.get('lng'))
        if 'forma_pago' in request.POST:
            report.forma_pago = request.POST.get('forma_pago') or None
        report.inst_descripcion = request.POST.get('inst_descripcion') or None
        report.notas = request.POST.get('notas') or None
        report.ultima_actividad = timezone.now()
        report.save(update_fields=[
            'cliente', 'direccion', 'cliente_telefono', 'cliente_contacto',
            'ciudad', 'lat', 'lng', 'forma_pago', 'inst_descripcion', 'notas',
            'ultima_actividad', 'updated_at',
        ])
        notify_users(
            admins_and(report_people(report)),
            title=f'Datos del cliente y ubicación actualizados #{report.id}',
            body=f'{user.name} actualizó los datos del cliente y ubicación para {report.cliente or "Sin cliente"} (Contacto: {report.cliente_contacto or "Sin especificar"}).',
            link_url=f'/reportes/{report.id}/edit/',
            level='info',
            category='reportes',
            target_type='reporte',
            target_id=report.id,
            actor=user,
            exclude_actor=True,
        )
        messages.success(request, f'Datos del cliente y ubicación del reporte #{report.id} actualizados.')
        return redirect('reportes.edit', pk=report.id)

    if not _can_edit_report(user, report):
        if report.esta_bloqueado_para_usuario(user):
            messages.error(request, 'Este reporte se encuentra bloqueado porque venció el tiempo límite de entrega. Solicita a administración que lo desbloquee.')
        else:
            messages.error(request, 'Tu rol no permite editar este reporte.')
        return redirect('reportes.edit', pk=pk)

    report_reopened_for_visit = False
    try:
        with transaction.atomic():
            def _json_or_str(val):
                if not val:
                    return val
                try:
                    decoded = json.loads(val)
                    if isinstance(decoded, list):
                        return ', '.join(decoded)
                except (json.JSONDecodeError, TypeError):
                    pass
                return val

            is_schedule_admin = request.user.role == 'admin'
            visita_ids = _post_list(request, 'visita_id')
            visita_fechas = _post_list(request, 'visita_fecha') if is_schedule_admin else []
            visita_inicios = _post_list(request, 'visita_inicio') if is_schedule_admin else []
            visita_fines = _post_list(request, 'visita_fin') if is_schedule_admin else []
            visita_personal = _post_list(request, 'visita_personal') if is_schedule_admin else []
            visita_conductores = _post_list(request, 'visita_conductor_id') if request.user.role == 'admin' else []
            visita_colaboradores = _post_list(request, 'visita_colaboradores_externos') if is_schedule_admin else []
            visita_fechas_reales = _post_list(request, 'visita_fecha_real')
            visita_inicios_reales = _post_list(request, 'visita_inicio_real')
            visita_fines_reales = _post_list(request, 'visita_fin_real')
            existing_visits = list(report.visitas.all().order_by('id'))
            existing_visits_by_id = {str(visit.id): visit for visit in existing_visits}

            # Update main fields
            if is_schedule_admin and visita_fechas:
                report.fecha = _date_or_none(visita_fechas[0])
            report.cliente = request.POST.get('cliente') or None
            report.direccion = request.POST.get('direccion') or None
            report.cliente_telefono = request.POST.get('cliente_telefono') or request.POST.get('telefono') or None
            report.cliente_contacto = request.POST.get('cliente_contacto') or request.POST.get('contacto') or None
            report.ciudad = request.POST.get('ciudad') or request.POST.get('municipio') or None
            # Creating a service and rescheduling an existing one have different permissions.
            if is_schedule_admin:
                if 'tecnicos' in request.POST:
                    names = [name.strip() for row in visita_personal for name in row.split(',') if name.strip()]
                    report.tecnicos = _first_value(request.POST.get('tecnicos'), ', '.join(dict.fromkeys(names)))
                if 'proyectista' in request.POST:
                    report.proyectista = request.POST.get('proyectista') or None
            if request.user.role == 'admin' and 'fecha_limite_entrega' in request.POST:
                report.fecha_limite_entrega = _datetime_or_none(request.POST.get('fecha_limite_entrega'))
            report.tipo_servicio = request.POST.get('tipo_servicio') or None
            report.cotizacion_numero = request.POST.get('cotizacion_numero') or None
            report.inst_especificacion = request.POST.get('inst_especificacion') or None
            report.inst_descripcion = request.POST.get('inst_descripcion') or None
            report.falla_comun = _json_or_str(request.POST.get('falla_comun'))
            report.falla_otro = request.POST.get('falla_otro') or None
            report.solucion = request.POST.get('solucion') or None
            report.materiales_extras = request.POST.get('materiales_extras') or None
            report.validado_por = request.POST.get('validado_por') or None
            report.validado_ref = request.POST.get('validado_ref') or None
            if 'firma_cliente' in request.POST:
                report.firma_cliente = request.POST.get('firma_cliente') or None
            report.lat = request.POST.get('lat') or None
            report.lng = request.POST.get('lng') or None
            if _can_manage_payment_method(user) and 'forma_pago' in request.POST:
                report.forma_pago = request.POST.get('forma_pago') or None
            report.notas = request.POST.get('notas') or None
            # El vehículo ya no forma parte del formulario de cierre. Si un
            # reporte antiguo conserva uno, no lo borremos al guardar otros
            # datos del reporte.
            if 'vehicle_id' in request.POST:
                vehicle_id = request.POST.get('vehicle_id')
                report.vehicle_id = int(vehicle_id) if vehicle_id else None
            requested_status = request.POST.get('status')
            if requested_status == Report.STATUS_EN_PROGRESO:
                report.status = Report.STATUS_EN_PROGRESO
            elif requested_status == Report.STATUS_COMPLETADO:
                report.status = Report.STATUS_COMPLETADO
                if report.esta_vencido or report.bloqueado_por_retraso:
                    report.fue_retrasado = True
            # Un guardado parcial no debe iniciar ni concluir el servicio.
            # El cierre se realiza con el control explícito de monitoreo.
            report.ultima_actividad = timezone.now()
            report.save()

            if is_schedule_admin:
                # Missing rows in a partial form must never be interpreted as deletions.
                removed = {int(v) for v in _post_list(request, 'visita_eliminar') if v.isdecimal()}
                removed.difference_update(int(v) for v in visita_ids if v.isdecimal())
                for i, fecha_value in enumerate(visita_fechas):
                    visit_id = visita_ids[i] if i < len(visita_ids) else ''
                    visit = existing_visits_by_id.get(str(visit_id))
                    if visit:
                        if visit.estado_documentacion == ReporteVisita.ESTADO_FINALIZADA:
                            continue

                    fecha = _date_or_none(fecha_value)
                    hora_inicio = _time_or_none(visita_inicios[i] if i < len(visita_inicios) else None)
                    hora_fin = _time_or_none(visita_fines[i] if i < len(visita_fines) else None)
                    personal = visita_personal[i] if i < len(visita_personal) else (visit.personal if visit else None)
                    driver = visit.conductor if visit else None
                    if i < len(visita_conductores):
                        driver = _visit_driver_from_id(visita_conductores[i])
                    personal = _visit_personal_with_driver(personal, driver)
                    colaboradores = visita_colaboradores[i] if i < len(visita_colaboradores) else (visit.colaboradores_externos if visit else None)
                    if not (fecha or hora_inicio or hora_fin or personal or driver or colaboradores):
                        continue
                    if visit:
                        visit.fecha = fecha
                        visit.hora_inicio = hora_inicio
                        visit.hora_fin = hora_fin
                        visit.personal = personal or None
                        visit.conductor = driver
                        visit.colaboradores_externos = colaboradores or None
                        visit.save(update_fields=[
                            'fecha', 'hora_inicio', 'hora_fin', 'personal', 'conductor',
                            'colaboradores_externos', 'updated_at'
                        ])
                    else:
                        ReporteVisita.objects.create(
                            reporte=report,
                            conductor=driver,
                            fecha=fecha,
                            hora_inicio=hora_inicio,
                            hora_fin=hora_fin,
                            personal=personal or None,
                            colaboradores_externos=colaboradores or None,
                        )

                if removed:
                    report.visitas.filter(pk__in=removed, estado_documentacion=ReporteVisita.ESTADO_PENDIENTE).delete()
                if report.status == Report.STATUS_COMPLETADO and _pending_service_visits(report).exists():
                    _snapshot_legacy_completed_visit(report, user)
                    _clear_report_daily_capture(report)
                    report.status = Report.STATUS_ASIGNADO
                    report.hora_inicio = None
                    report.hora_fin = None
                    report.ultima_actividad = timezone.now()
                    report.save(update_fields=[
                        'status', 'hora_inicio', 'hora_fin', 'ultima_actividad', 'updated_at'
                    ])
                    report_reopened_for_visit = True
            elif request.user.role in ['tecnico', 'tecnicos']:
                for i, visit_id in enumerate(visita_ids):
                    if i >= max(len(visita_fechas_reales), len(visita_inicios_reales), len(visita_fines_reales)):
                        continue
                    fecha_real = _date_or_none(
                        visita_fechas_reales[i] if i < len(visita_fechas_reales) else None
                    )
                    hora_inicio_real = _time_or_none(
                        visita_inicios_reales[i] if i < len(visita_inicios_reales) else None
                    )
                    hora_fin_real = _time_or_none(
                        visita_fines_reales[i] if i < len(visita_fines_reales) else None
                    )
                    visit = existing_visits_by_id.get(str(visit_id)) or _visit_for_actual_times(
                        report,
                        request.user,
                        visit_id,
                        fecha_real,
                        hora_inicio_real,
                        hora_fin_real,
                    )
                    if not visit:
                        continue
                    if visit.estado_documentacion == ReporteVisita.ESTADO_FINALIZADA:
                        continue
                    if (hora_inicio_real or hora_fin_real) and not fecha_real:
                        fecha_real = visit.fecha_real or timezone.localdate()
                    visit.fecha_real = fecha_real
                    visit.hora_inicio_real = hora_inicio_real
                    visit.hora_fin_real = hora_fin_real
                    visit.save(update_fields=[
                        'fecha_real', 'hora_inicio_real', 'hora_fin_real', 'updated_at'
                    ])

            # Rebuild materials
            report.materials.all().delete()
            mat_nombres = request.POST.getlist('mat_nombre')
            mat_qtys = request.POST.getlist('mat_qty')
            for i, nombre in enumerate(mat_nombres):
                if nombre.strip():
                    ReportMaterial.objects.create(
                        report=report,
                        nombre=nombre,
                        cantidad=int(mat_qtys[i]) if i < len(mat_qtys) and mat_qtys[i] else 1,
                        user=user,
                    )

            # Delete marked photos (only own photos unless admin)
            for photo_id in request.POST.getlist('deleted_photos'):
                try:
                    photo = ReportPhoto.objects.get(pk=photo_id, report=report)
                    if not _can_delete_report_photo(user, photo):
                        continue
                    from django.core.files.storage import default_storage
                    if default_storage.exists(photo.path):
                        default_storage.delete(photo.path)
                    photo.delete()
                except ReportPhoto.DoesNotExist:
                    pass

            # Update existing photo descriptions
            for photo_id, desc in request.POST.items():
                if photo_id.startswith('existing_foto_descripcion['):
                    pid = photo_id.replace('existing_foto_descripcion[', '').replace(']', '')
                    ReportPhoto.objects.filter(pk=pid, report=report).update(descripcion=desc)

            # Save new photos
            fotos = request.FILES.getlist('fotos')
            foto_descs = request.POST.getlist('foto_descripcion')
            for i, foto in enumerate(fotos):
                desc = foto_descs[i] if i < len(foto_descs) else None
                from django.core.files.storage import default_storage
                path = default_storage.save(f'reportes/{foto.name}', foto)
                ReportPhoto.objects.create(
                    report=report,
                    path=path,
                    descripcion=desc,
                    user=user,
                )

        pending_visit_users = users_by_names(
            *_pending_service_visits(report).values_list('personal', flat=True)
        )
        notify_users(
            admins_and(report_people(report) + pending_visit_users + [user]),
            title=(
                f'Nueva visita pendiente en reporte #{report.id}'
                if report_reopened_for_visit else f'Reporte #{report.id} actualizado'
            ),
            body=(
                f'{report.cliente or "Sin cliente"} tiene una nueva visita programada.'
                if report_reopened_for_visit
                else f'{report.cliente or "Sin cliente"} tuvo movimientos de edicion.'
            ),
            link_url=f'/reportes/{report.id}/edit/',
            level='info',
            category='reportes',
            target_type='reporte',
            target_id=report.id,
            actor=user,
        )
        messages.success(request, 'Reporte actualizado con éxito.')
        return redirect('dashboard')

    except Exception as e:
        messages.error(request, f'Error al actualizar: {e}')
        return redirect('reportes.edit', pk=pk)



@login_required
def destroy(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    user = request.user
    if not _can_delete_report(user):
        messages.error(request, 'Tu rol no permite eliminar reportes.')
        return redirect('reportes.index')

    report = get_object_or_404(
        Report.for_user(user).prefetch_related('photos'),
        pk=pk
    )

    try:
        report_id = report.id
        report_cliente = report.cliente or 'Sin cliente'
        recipients = admins_and(report_people(report) + [user])
        with transaction.atomic():
            from django.core.files.storage import default_storage
            for photo in report.photos.all():
                if default_storage.exists(photo.path):
                    default_storage.delete(photo.path)
            report.materials.all().delete()
            report.photos.all().delete()
            report.delete()
        notify_users(
            recipients,
            title=f'Reporte #{report_id} eliminado',
            body=f'{report_cliente} fue eliminado por {user.name}.',
            link_url='/reportes/',
            level='danger',
            category='reportes',
            target_type='reporte',
            target_id=report_id,
            actor=user,
        )
        messages.success(request, 'Reporte eliminado correctamente.')
    except Exception as e:
        messages.error(request, f'Error al eliminar el reporte: {e}')

    return redirect('reportes.index')


@login_required
def desbloquear_reporte(request, pk):
    if request.method != 'POST':
        return HttpResponseForbidden('Método no permitido.')

    if request.user.role not in ('admin', 'admin_ventas'):
        messages.error(request, 'Solo un administrador puede desbloquear reportes.')
        return redirect('reportes.edit', pk=pk)

    report = get_object_or_404(Report, pk=pk)
    horas_adicionales = request.POST.get('horas_adicionales')
    nueva_fecha_raw = request.POST.get('nueva_fecha_limite')
    motivo = (request.POST.get('motivo_desbloqueo') or '').strip()

    report.fue_retrasado = True  # Marca permanente de que hubo retraso
    report.bloqueado_por_retraso = False
    report.desbloqueado_por = request.user
    report.desbloqueado_at = timezone.now()
    if motivo:
        report.motivo_desbloqueo = motivo

    nueva_fecha = _datetime_or_none(nueva_fecha_raw)
    if nueva_fecha:
        report.fecha_limite_entrega = nueva_fecha
    elif horas_adicionales:
        try:
            hrs = max(1, int(horas_adicionales))
            report.fecha_limite_entrega = timezone.now() + timedelta(hours=hrs)
        except (ValueError, TypeError):
            report.fecha_limite_entrega = timezone.now() + timedelta(hours=24)
    else:
        report.fecha_limite_entrega = timezone.now() + timedelta(hours=24)

    report.save()

    assigned_techs = report_people(report)
    if assigned_techs:
        notify_users(
            assigned_techs,
            title=f'Reporte #{report.id} Desbloqueado',
            body=f'{request.user.name} otorgó una prórroga para entregar el reporte hasta el {timezone.localtime(report.fecha_limite_entrega).strftime("%d/%m/%Y %H:%M")}.',
            link_url=f'/reportes/{report.id}/edit/',
            level='warning',
            category='reportes',
            target_type='reporte',
            target_id=report.id,
            actor=request.user,
        )

    messages.success(
        request,
        f'Reporte #{report.id} desbloqueado exitosamente. Prórroga fijada hasta el {timezone.localtime(report.fecha_limite_entrega).strftime("%d/%m/%Y %H:%M")}.'
    )
    return redirect('reportes.edit', pk=pk)


@login_required
def export_pdf(request, pk):
    report = get_object_or_404(
        Report.for_user(request.user).prefetch_related(
            'photos__user', 'materials', 'vehicle', 'visitas__finalizada_por'
        ),
        pk=pk
    )
    visit_summaries = _visit_summaries(report)
    return render(request, 'reportes/export_pdf.html', {
        'report': report,
        'visit_summaries': visit_summaries,
        'visits_for_document': report.visitas.all().order_by('fecha', 'id'),
        'is_daily_document': False,
        'consolidated_materials': _build_consolidated_materials(report, visit_summaries),
    })


@login_required
def export_visit_pdf(request, pk, visit_id):
    report = get_object_or_404(
        Report.for_user(request.user).prefetch_related('visitas__finalizada_por'),
        pk=pk,
    )
    visit = get_object_or_404(report.visitas, pk=visit_id)
    if not visit.resumen_diario:
        return HttpResponse('La visita todavía no tiene un cierre diario.', status=409)
    return render(request, 'reportes/export_pdf.html', {
        'report': report,
        'visit_summaries': [{'visit': visit, 'data': visit.resumen_diario}],
        'visits_for_document': [visit],
        'daily_visit': visit,
        'is_daily_document': True,
    })


def _safe_text(value, fallback='No especificado'):
    if value is None:
        return fallback
    text = str(value).strip()
    return text or fallback


def _format_date(value):
    if not value:
        return 'No especificada'
    return value.strftime('%d/%m/%Y')


def _format_time(value):
    if not value:
        return 'No especificada'
    return value.strftime('%H:%M')


def _set_cell_text(cell, text, bold=False, font_size=9, font_color=None):
    cell.text = ''
    paragraph = cell.paragraphs[0]
    run = paragraph.add_run(_safe_text(text, ''))
    run.bold = bold
    run.font.name = 'Arial'
    run.font.size = Pt(font_size)
    if font_color:
        run.font.color.rgb = RGBColor(*font_color)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def _set_cell_margins(cell, top=80, start=90, bottom=80, end=90):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in('w:tcMar')
    if tc_mar is None:
        tc_mar = OxmlElement('w:tcMar')
        tc_pr.append(tc_mar)
    for margin_name, value in {
        'top': top,
        'start': start,
        'bottom': bottom,
        'end': end,
    }.items():
        element = tc_mar.find(qn(f'w:{margin_name}'))
        if element is None:
            element = OxmlElement(f'w:{margin_name}')
            tc_mar.append(element)
        element.set(qn('w:w'), str(value))
        element.set(qn('w:type'), 'dxa')


def _shade_cell(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn('w:shd'))
    if shd is None:
        shd = OxmlElement('w:shd')
        tc_pr.append(shd)
    shd.set(qn('w:fill'), fill)


def _set_table_borders(table, color='7F7F7F', size='6'):
    tbl_pr = table._tbl.tblPr
    borders = tbl_pr.first_child_found_in('w:tblBorders')
    if borders is None:
        borders = OxmlElement('w:tblBorders')
        tbl_pr.append(borders)
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        tag = f'w:{edge}'
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn('w:val'), 'single')
        element.set(qn('w:sz'), size)
        element.set(qn('w:space'), '0')
        element.set(qn('w:color'), color)


def _set_table_fixed_width(table, column_widths):
    table.autofit = False
    for row in table.rows:
        for idx, cell in enumerate(row.cells):
            if idx < len(column_widths):
                cell.width = column_widths[idx]
                tc_pr = cell._tc.get_or_add_tcPr()
                tc_w = tc_pr.find(qn('w:tcW'))
                if tc_w is None:
                    tc_w = OxmlElement('w:tcW')
                    tc_pr.append(tc_w)
                tc_w.set(qn('w:w'), str(column_widths[idx].twips))
                tc_w.set(qn('w:type'), 'dxa')


def _style_memory_document(doc):
    normal = doc.styles['Normal']
    normal.font.name = 'Arial'
    normal._element.rPr.rFonts.set(qn('w:eastAsia'), 'Arial')
    normal.font.size = Pt(11)
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    normal.paragraph_format.line_spacing = 1.15
    normal.paragraph_format.space_after = Pt(8)

    for style_name, size in (('Heading 1', 15), ('Heading 2', 12)):
        try:
            style = doc.styles[style_name]
            style.font.name = 'Arial'
            style._element.rPr.rFonts.set(qn('w:eastAsia'), 'Arial')
            style.font.bold = True
            style.font.size = Pt(size)
            style.font.color.rgb = RGBColor(0, 0, 0)
            style.paragraph_format.space_before = Pt(12)
            style.paragraph_format.space_after = Pt(8)
            style.paragraph_format.keep_with_next = True
        except KeyError:
            pass


def _set_memory_header_footer(doc, report, memory):
    fallback = f'Reporte #{report.id:05d}' if report.id else 'Memoria técnica independiente'
    project = _safe_text(memory.project_name if memory else None, fallback)
    section = doc.sections[0]
    header = section.header
    footer = section.footer

    hp = header.paragraphs[0] if header.paragraphs else header.add_paragraph()
    hp.text = ''
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = hp.add_run('GDS | MEMORIA TECNICA')
    run.bold = True
    run.font.name = 'Arial'
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(90, 90, 90)
    hp.paragraph_format.space_after = Pt(0)

    fp = footer.paragraphs[0] if footer.paragraphs else footer.add_paragraph()
    fp.text = ''
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fr = fp.add_run(f'{project} | Documento tecnico generado por GDS')
    fr.font.name = 'Arial'
    fr.font.size = Pt(8)
    fr.font.color.rgb = RGBColor(100, 100, 100)
    fp.paragraph_format.space_before = Pt(0)


def _add_info_table(doc, rows):
    table = doc.add_table(rows=0, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    for label, value in rows:
        cells = table.add_row().cells
        _set_cell_text(cells[0], label, bold=True)
        _set_cell_text(cells[1], value)
        _shade_cell(cells[0], 'EAF1F8')
        _set_cell_margins(cells[0])
        _set_cell_margins(cells[1])
        cells[0].width = Inches(1.65)
        cells[1].width = Inches(4.85)
    _set_table_borders(table, color='9A9A9A', size='4')
    _set_table_fixed_width(table, [Inches(1.75), Inches(4.75)])
    doc.add_paragraph()
    return table


def _parse_table_text(text):
    if not text:
        return []

    rows = []
    for raw in text.replace('\r', '\n').split('\n'):
        line = raw.strip()
        if not line:
            continue
        if '|' in line:
            parts = [part.strip() for part in line.split('|')]
        elif '\t' in line:
            parts = [part.strip() for part in line.split('\t')]
        else:
            parts = [part.strip() for part in line.split(',')]
        rows.append([part for part in parts if part])
    return rows


def _add_dynamic_table(doc, title, text):
    rows = _parse_table_text(text)
    if not rows:
        return

    _add_section_title(doc, title)
    columns = max(len(row) for row in rows)
    table = doc.add_table(rows=0, cols=columns)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = 'Table Grid'
    table.autofit = False

    title_cells = table.add_row().cells
    title_cell = title_cells[0]
    for extra_cell in title_cells[1:]:
        title_cell = title_cell.merge(extra_cell)
    _set_cell_text(title_cell, title.upper(), bold=True, font_size=9, font_color=(255, 255, 255))
    title_cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
    _shade_cell(title_cell, '1F1F1F')
    _set_cell_margins(title_cell, top=90, start=90, bottom=90, end=90)

    for row_index, row in enumerate(rows):
        cells = table.add_row().cells
        for idx in range(columns):
            value = row[idx] if idx < len(row) else ''
            _set_cell_text(
                cells[idx],
                value,
                bold=row_index == 0,
                font_size=8 if columns >= 6 else 9,
                font_color=(255, 255, 255) if row_index == 0 else None,
            )
            if row_index == 0:
                cells[idx].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            if row_index == 0:
                _shade_cell(cells[idx], '3B3B3B')
            elif row_index % 2 == 1:
                _shade_cell(cells[idx], 'F2F2F2')
            _set_cell_margins(cells[idx], top=85, start=95, bottom=85, end=95)
    if columns == 5:
        widths = [Inches(0.75), Inches(1.35), Inches(1.55), Inches(1.05), Inches(1.8)]
    elif columns == 6:
        widths = [Inches(1.05), Inches(1.25), Inches(1.0), Inches(1.1), Inches(1.45), Inches(1.35)]
    else:
        widths = [Inches(6.5 / max(columns, 1))] * columns
    _set_table_borders(table, color='7A7A7A', size='4')
    _set_table_fixed_width(table, widths)
    doc.add_paragraph()


def _add_section_title(doc, title):
    try:
        paragraph = doc.add_paragraph(style='Heading 1')
    except KeyError:
        paragraph = doc.add_paragraph()
    run = paragraph.add_run(title.upper())
    run.bold = True
    run.font.name = 'Arial'
    run.font.size = Pt(15)
    run.font.color.rgb = RGBColor(0x00, 0x00, 0x00)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.space_before = Pt(12)
    paragraph.paragraph_format.space_after = Pt(8)
    paragraph.paragraph_format.keep_with_next = True


def _add_subsection_title(doc, title):
    try:
        paragraph = doc.add_paragraph(style='Heading 2')
    except KeyError:
        paragraph = doc.add_paragraph()
    run = paragraph.add_run(title)
    run.bold = True
    run.font.name = 'Arial'
    run.font.size = Pt(12)
    run.font.color.rgb = RGBColor(0, 0, 0)
    paragraph.paragraph_format.space_before = Pt(8)
    paragraph.paragraph_format.space_after = Pt(6)
    paragraph.paragraph_format.keep_with_next = True


def _add_report_section_title(doc, title):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(13)
    paragraph.paragraph_format.space_after = Pt(7)
    paragraph.paragraph_format.keep_with_next = True
    p_pr = paragraph._p.get_or_add_pPr()
    shading = OxmlElement('w:shd')
    shading.set(qn('w:fill'), '1A5CB0')
    p_pr.append(shading)
    run = paragraph.add_run(f'  {title.upper()}')
    run.bold = True
    run.font.name = 'Arial'
    run.font.size = Pt(10)
    run.font.color.rgb = RGBColor(255, 255, 255)


def _add_report_visits_table(doc, visits):
    table = doc.add_table(rows=1, cols=5)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    headers = ['Visita / Fecha', 'Programado', 'Traslado oficina', 'En sitio', 'Personal / externos']
    widths = [Inches(1.05), Inches(1.1), Inches(1.35), Inches(1.35), Inches(1.65)]

    for index, header in enumerate(headers):
        cell = table.rows[0].cells[index]
        _set_cell_text(cell, header, bold=True, font_size=8, font_color=(255, 255, 255))
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        _shade_cell(cell, '1A5CB0')
        _set_cell_margins(cell, top=95, start=70, bottom=95, end=70)

    for visit_index, visit in enumerate(visits, start=1):
        row = table.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
        time_value = lambda value: value.strftime('%H:%M') if value else 'Pendiente'
        office_date = _format_date(visit.fecha_salida_oficina) if visit.fecha_salida_oficina else 'Pendiente'
        site_date = _format_date(visit.fecha_real) if visit.fecha_real else 'Pendiente'
        values = [
            f'Visita {visit_index}\n{_format_date(visit.fecha)}',
            f'{time_value(visit.hora_inicio)}\n{time_value(visit.hora_fin)}',
            f'{office_date}\n{time_value(visit.hora_salida_oficina)} - '
            f'{time_value(visit.hora_regreso_oficina)}',
            f'{site_date}\n{time_value(visit.hora_inicio_real)} - '
            f'{time_value(visit.hora_fin_real)}',
            f'{_safe_text(visit.personal)}\nExternos: '
            f'{_safe_text(visit.colaboradores_externos, "Ninguno")}',
        ]
        for column, value in enumerate(values):
            cell = row.cells[column]
            _set_cell_text(cell, value, bold=column == 0, font_size=8)
            if column < 4:
                cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
            _set_cell_margins(cell, top=105, start=75, bottom=105, end=75)
            if visit_index % 2 == 0:
                _shade_cell(cell, 'F5F8FC')

    _set_table_borders(table, color='AFC2D8', size='5')
    _set_table_fixed_width(table, widths)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)
    return table


def _add_page_number(paragraph):
    paragraph.add_run('Página ')
    field_run = paragraph.add_run()
    begin = OxmlElement('w:fldChar')
    begin.set(qn('w:fldCharType'), 'begin')
    instruction = OxmlElement('w:instrText')
    instruction.set(qn('xml:space'), 'preserve')
    instruction.text = ' PAGE '
    separate = OxmlElement('w:fldChar')
    separate.set(qn('w:fldCharType'), 'separate')
    value = OxmlElement('w:t')
    value.text = '1'
    end = OxmlElement('w:fldChar')
    end.set(qn('w:fldCharType'), 'end')
    field_run._r.append(begin)
    field_run._r.append(instruction)
    field_run._r.append(separate)
    field_run._r.append(value)
    field_run._r.append(end)


def _fit_docx_picture_kwargs(image_stream, max_width=2.95, max_height=2.25):
    """Calcula ancho/alto proporcionales para no deformar fotos verticales u horizontales."""
    try:
        from PIL import Image as PILImage
        pos = image_stream.tell()
        with PILImage.open(image_stream) as img:
            w, h = img.size
        image_stream.seek(pos)
        if not w or not h:
            return {'width': Inches(max_width)}
        aspect = w / h
        box_aspect = max_width / max_height
        if aspect >= box_aspect:
            return {'width': Inches(max_width)}
        return {'height': Inches(max_height)}
    except Exception:
        try:
            image_stream.seek(0)
        except Exception:
            pass
        return {'width': Inches(max_width)}


def _add_visit_summary_word(doc, visit, data, report, include_client=False):
    visit_date = visit.fecha_real or visit.fecha
    _add_report_section_title(
        doc,
        f'Jornada del {_format_date(visit_date)}',
    )
    rows = [
        ('Estado', visit.get_estado_documentacion_display()),
        ('Personal', visit.personal),
        ('Colaboradores externos', visit.colaboradores_externos),
        ('Traslado oficina', f'{_format_time(visit.hora_salida_oficina)} - {_format_time(visit.hora_regreso_oficina)}'),
        ('Trabajo en sitio', f'{_format_time(visit.hora_inicio_real)} - {_format_time(visit.hora_fin_real)}'),
    ]
    if include_client:
        rows = [
            ('Cliente', report.cliente),
            ('Dirección', report.direccion),
            ('Tipo de servicio', data.get('tipo_servicio') or report.tipo_servicio),
        ] + rows
    _add_info_table(doc, rows)

    _add_report_section_title(doc, 'Trabajo realizado')
    failure = ' - '.join(filter(None, [data.get('falla_comun'), data.get('falla_otro')]))
    _add_info_table(doc, [
        ('Descripción', data.get('descripcion')),
        ('Falla / diagnóstico', failure),
        ('Solución / avance', data.get('solucion')),
        ('Notas y pendientes', data.get('notas')),
    ])

    materials = data.get('materiales') or []
    if materials or data.get('materiales_extras'):
        _add_report_section_title(doc, 'Materiales utilizados en la jornada')
        material_rows = [
            (item.get('nombre'), item.get('cantidad')) for item in materials
        ]
        if data.get('materiales_extras'):
            material_rows.append(('Materiales adicionales', data.get('materiales_extras')))
        _add_info_table(doc, material_rows)

    signature = data.get('firma_cliente')
    if signature:
        _add_report_section_title(doc, 'Aceptación del cliente')
        try:
            signature_bytes = base64.b64decode(signature.split(',', 1)[-1])
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.add_run().add_picture(BytesIO(signature_bytes), width=Inches(2.8))
            paragraph.add_run(
                f'\n{_safe_text(data.get("validado_por"), "Firma del cliente")}'
            )
        except Exception:
            logger.warning('No se pudo insertar la firma de la visita %s', visit.id)

    photos = data.get('fotos') or []
    if photos:
        _add_report_section_title(doc, 'Evidencia fotográfica de la jornada')
        table = doc.add_table(rows=0, cols=2)
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        table.autofit = False
        for offset in range(0, len(photos), 2):
            row = table.add_row()
            row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
            for column in range(2):
                cell = row.cells[column]
                _set_cell_margins(cell, top=110, start=110, bottom=110, end=110)
                index = offset + column
                if index >= len(photos):
                    _shade_cell(cell, 'F7FAFD')
                    continue
                photo = photos[index]
                paragraph = cell.paragraphs[0]
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                stream = docx_image_stream(photo.get('path'))
                if stream:
                    paragraph.add_run().add_picture(
                        stream, **_fit_docx_picture_kwargs(stream, max_width=2.95, max_height=2.2)
                    )
                caption = cell.add_paragraph()
                caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
                caption.add_run(
                    f'Foto {index + 1}. {_safe_text(photo.get("descripcion"), "Evidencia técnica")}\n'
                ).font.size = Pt(8.5)
                author = caption.add_run(
                    f'Subida por: {_safe_text(photo.get("autor"), "Sin autor registrado")}'
                )
                author.bold = True
                author.font.size = Pt(8)
        _set_table_borders(table, color='C8D9EE', size='5')
        _set_table_fixed_width(table, [Inches(3.25), Inches(3.25)])


def _word_response(doc, filename):
    buffer = BytesIO()
    doc.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    response['Content-Disposition'] = f'attachment; filename={filename}'
    return response


@login_required
def export_visit_word(request, pk, visit_id):
    report = get_object_or_404(Report.for_user(request.user), pk=pk)
    visit = get_object_or_404(report.visitas.select_related('finalizada_por'), pk=visit_id)
    if not visit.resumen_diario:
        return HttpResponse('La visita todavía no tiene un cierre diario.', status=409)

    doc = Document()
    _style_memory_document(doc)
    section = doc.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title.add_run('REPORTE DIARIO DE SERVICIO')
    run.bold = True
    run.font.name = 'Arial'
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor(18, 38, 63)
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.add_run(
        f'{_safe_text(report.cliente)} | GDS-RT-{report.id:05d}-V{visit.id:03d}'
    )
    _add_visit_summary_word(doc, visit, visit.resumen_diario, report, include_client=True)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run(f'GDS | GDS-RT-{report.id:05d}-V{visit.id:03d} | ')
    _add_page_number(footer)
    return _word_response(
        doc,
        f'Reporte_Diario_{report.id:05d}_Visita_{visit.id:03d}.docx',
    )


@login_required
def export_word(request, pk):
    report = get_object_or_404(
        Report.for_user(request.user).select_related('vehicle').prefetch_related(
            'visitas', 'materials', 'photos__user'
        ),
        pk=pk,
    )

    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)
    section.left_margin = Inches(0.65)
    section.right_margin = Inches(0.65)
    _style_memory_document(doc)

    logo_path = os.path.join(
        settings.BASE_DIR, 'static', 'assets', 'img', 'gds-logo-styled.png'
    )
    header = section.header
    header.paragraphs[0].text = ''
    header_table = header.add_table(rows=1, cols=2, width=Inches(6.9))
    header_table.autofit = False
    header_table.columns[0].width = Inches(1.65)
    header_table.columns[1].width = Inches(5.25)
    if os.path.exists(logo_path):
        logo_paragraph = header_table.cell(0, 0).paragraphs[0]
        logo_paragraph.add_run().add_picture(logo_path, width=Inches(1.35))
    header_copy = header_table.cell(0, 1).paragraphs[0]
    header_copy.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header_title = header_copy.add_run('REPORTE TÉCNICO DE SERVICIO\n')
    header_title.bold = True
    header_title.font.name = 'Arial'
    header_title.font.size = Pt(10)
    header_title.font.color.rgb = RGBColor(26, 92, 176)
    header_meta = header_copy.add_run(
        f'FOLIO GDS-RT-{report.id:05d}  |  {_format_date(report.fecha)}'
    )
    header_meta.font.name = 'Arial'
    header_meta.font.size = Pt(8)
    header_meta.font.color.rgb = RGBColor(90, 100, 115)
    header_rule = header.add_paragraph()
    header_rule.paragraph_format.space_before = Pt(0)
    header_rule.paragraph_format.space_after = Pt(2)
    rule_run = header_rule.add_run('━' * 76)
    rule_run.font.color.rgb = RGBColor(26, 92, 176)
    rule_run.font.size = Pt(7)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(18)
    title.paragraph_format.space_after = Pt(5)
    title_run = title.add_run('REPORTE DE SERVICIO')
    title_run.bold = True
    title_run.font.name = 'Arial'
    title_run.font.size = Pt(22)
    title_run.font.color.rgb = RGBColor(18, 38, 63)
    client_title = doc.add_paragraph()
    client_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    client_title.paragraph_format.space_after = Pt(5)
    client_run = client_title.add_run(_safe_text(report.cliente, 'Cliente no especificado'))
    client_run.bold = True
    client_run.font.name = 'Arial'
    client_run.font.size = Pt(14)
    client_run.font.color.rgb = RGBColor(26, 92, 176)
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_after = Pt(14)
    subtitle_run = subtitle.add_run(
        f'Folio GDS-RT-{report.id:05d}  |  '
        f'{_safe_text(report.tipo_servicio, "Servicio técnico")}  |  '
        f'{report.get_status_display()}'
    )
    subtitle_run.font.name = 'Arial'
    subtitle_run.font.size = Pt(9)
    subtitle_run.font.color.rgb = RGBColor(96, 110, 128)

    _add_report_section_title(doc, 'Información del cliente')
    _add_info_table(doc, [
        ('Cliente', report.cliente),
        ('Dirección', report.direccion),
        ('Ciudad', report.ciudad),
        ('Teléfono', report.cliente_telefono),
        ('Contacto', report.cliente_contacto),
        ('Forma de pago', report.forma_pago),
        ('Ubicación', f'{report.lat}, {report.lng}' if report.lat is not None and report.lng is not None else None),
    ])

    _add_report_section_title(doc, 'Personal asignado')
    _add_info_table(doc, [
        ('Técnicos', report.tecnicos),
        ('Proyectista', report.proyectista),
        ('Validado por', report.validado_por),
        ('Referencia / Puesto', report.validado_ref),
        ('Vehículo', report.vehicle.nombre if report.vehicle else None),
    ])

    visits = report.visitas.all().order_by('fecha', 'hora_inicio')
    if visits:
        _add_report_section_title(doc, 'Visitas registradas')
        _add_report_visits_table(doc, visits)

    visit_summaries = _visit_summaries(report)
    if visit_summaries:
        consolidated = _build_consolidated_materials(report, visit_summaries)
        if consolidated['has_data']:
            _add_report_section_title(doc, 'Resumen consolidado de materiales (todas las jornadas)')
            if consolidated['balance_rows']:
                bal_table = doc.add_table(rows=1, cols=4)
                bal_table.alignment = WD_TABLE_ALIGNMENT.CENTER
                bal_table.autofit = False
                headers = ('Material', 'Usado en obra', 'Devuelto a Almacén', 'Jornadas / Estado')
                widths = [Inches(2.45), Inches(1.15), Inches(1.25), Inches(1.85)]
                hdr_cells = bal_table.rows[0].cells
                for idx_col, text in enumerate(headers):
                    cell = hdr_cells[idx_col]
                    _shade_cell(cell, 'EAF1FB')
                    _set_cell_margins(cell, top=90, start=100, bottom=90, end=100)
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(0)
                    r = p.add_run(text)
                    r.bold = True
                    r.font.name = 'Arial'
                    r.font.size = Pt(8.5)
                    r.font.color.rgb = RGBColor(26, 58, 92)
                for row_data in consolidated['balance_rows']:
                    tr = bal_table.add_row()
                    tr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
                    vals = (
                        row_data['material'],
                        row_data['usado'],
                        row_data['devuelto'],
                        f"{row_data['jornadas']} · {row_data['estado']}",
                    )
                    for idx_col, val in enumerate(vals):
                        cell = tr.cells[idx_col]
                        _set_cell_margins(cell, top=80, start=100, bottom=80, end=100)
                        p = cell.paragraphs[0]
                        p.paragraph_format.space_after = Pt(0)
                        r = p.add_run(_safe_text(val, '—'))
                        r.font.name = 'Arial'
                        r.font.size = Pt(8.5)
                        if idx_col == 0:
                            r.bold = True
                _set_table_borders(bal_table, color='C8D9EE', size='5')
                _set_table_fixed_width(bal_table, widths)

            if consolidated['extras']:
                _add_info_table(
                    doc,
                    [(f"Adicionales {ex['jornada']}", ex['texto']) for ex in consolidated['extras']],
                )

            if consolidated['returned_rows']:
                _add_report_section_title(doc, 'Detalle de devoluciones a Almacén')
                ret_rows = []
                for ret in consolidated['returned_rows']:
                    status_txt = (
                        f"Confirmado por {ret['confirmado_por']} ({ret['confirmado_en']})"
                        if ret['confirmado']
                        else 'Pendiente de confirmación en Almacén'
                    )
                    ret_rows.append((
                        f"{ret['material']} ({ret['cantidad']} {ret['unidad']})".strip(),
                        f"Devolvió: {ret['tecnico']} · {ret['fecha']} — {status_txt}",
                    ))
                _add_info_table(doc, ret_rows)

        for index, item in enumerate(visit_summaries):
            doc.add_page_break()
            _add_visit_summary_word(doc, item['visit'], item['data'], report)
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.add_run(f'GDS  |  GDS-RT-{report.id:05d}  |  ')
        _add_page_number(footer)
        return _word_response(doc, f'Reporte_Tecnico_{report.id:05d}.docx')

    _add_report_section_title(doc, 'Descripción del servicio')
    service_rows = [('Tipo de servicio', report.tipo_servicio)]
    if report.tipo_servicio == 'Programado':
        service_rows.extend([
            ('No. cotización', report.cotizacion_numero),
            ('Descripción', report.inst_descripcion),
        ])
    else:
        failure = ' - '.join(filter(None, [report.falla_comun, report.falla_otro]))
        service_rows.extend([
            ('Falla', failure),
            ('Solución', report.solucion),
        ])
    service_rows.append(('Notas', report.notas))
    _add_info_table(doc, service_rows)

    materials = list(report.materials.all())
    if materials or report.materiales_extras:
        _add_report_section_title(doc, 'Materiales utilizados')
        material_rows = [(material.nombre, material.cantidad) for material in materials]
        if report.materiales_extras:
            material_rows.append(('Materiales adicionales', report.materiales_extras))
        _add_info_table(doc, material_rows)

    if report.firma_cliente:
        _add_report_section_title(doc, 'Cierre y aceptación del cliente')
        try:
            signature_data = report.firma_cliente.split(',', 1)[-1]
            signature_bytes = base64.b64decode(signature_data)
            signature_paragraph = doc.add_paragraph()
            signature_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            signature_paragraph.add_run().add_picture(BytesIO(signature_bytes), width=Inches(2.8))
            signature_paragraph.add_run(f'\n{_safe_text(report.validado_por, "Firma del cliente")}')
        except Exception:
            logger.warning('No se pudo insertar la firma del cliente en el reporte Word %s', report.id)

    photos = list(report.photos.filter(incluir_documento=True, descartada=False).order_by('id'))
    if photos:
        _add_report_section_title(doc, 'Evidencia fotográfica')
        photo_table = doc.add_table(rows=0, cols=2)
        photo_table.alignment = WD_TABLE_ALIGNMENT.CENTER
        photo_table.autofit = False
        for offset in range(0, len(photos), 2):
            row = photo_table.add_row()
            tr_pr = row._tr.get_or_add_trPr()
            cant_split = OxmlElement('w:cantSplit')
            tr_pr.append(cant_split)
            for column in range(2):
                cell = row.cells[column]
                cell.width = Inches(3.25)
                _set_cell_margins(cell, top=110, start=110, bottom=110, end=110)
                photo_index = offset + column
                if photo_index >= len(photos):
                    _shade_cell(cell, 'F7FAFD')
                    continue

                photo = photos[photo_index]
                image_paragraph = cell.paragraphs[0]
                image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                image_paragraph.paragraph_format.space_after = Pt(5)
                image_stream = docx_image_stream(photo.path)
                if image_stream:
                    image_paragraph.add_run().add_picture(
                        image_stream,
                        **_fit_docx_picture_kwargs(image_stream, max_width=2.95, max_height=2.2),
                    )
                else:
                    missing_run = image_paragraph.add_run('Evidencia no disponible')
                    missing_run.italic = True
                    missing_run.font.size = Pt(9)
                    missing_run.font.color.rgb = RGBColor(120, 130, 144)

                caption = cell.add_paragraph()
                caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
                caption.paragraph_format.space_after = Pt(0)
                title_run = caption.add_run(
                    f'Foto {photo_index + 1}. '
                    f'{_safe_text(photo.descripcion, "Evidencia técnica")}\n'
                )
                title_run.font.size = Pt(8.5)
                title_run.font.color.rgb = RGBColor(80, 94, 112)
                author_run = caption.add_run(f'Subida por: {_photo_uploader_name(photo)}')
                author_run.bold = True
                author_run.font.size = Pt(8)
                author_run.font.color.rgb = RGBColor(26, 92, 176)

        _set_table_borders(photo_table, color='C8D9EE', size='5')
        _set_table_fixed_width(photo_table, [Inches(3.25), Inches(3.25)])

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_run = footer.add_run(f'GDS  |  GDS-RT-{report.id:05d}  |  ')
    footer_run.font.name = 'Arial'
    footer_run.font.size = Pt(8)
    footer_run.font.color.rgb = RGBColor(100, 100, 100)
    _add_page_number(footer)

    buffer = BytesIO()
    doc.save(buffer)
    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    response['Content-Disposition'] = (
        f'attachment; filename=Reporte_Tecnico_{report.id:05d}.docx'
    )
    return response


def _add_cover_spacer(doc, count=1):
    for _ in range(count):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)


def _template_path():
    path = os.path.join(settings.BASE_DIR, 'templates', 'reportes', 'memoria_tecnica_template.docx')
    return path if os.path.exists(path) else None


def _clear_document_body(doc):
    body = doc._body._element
    for child in list(body):
        if child.tag == qn('w:sectPr'):
            continue
        body.remove(child)


def _new_memory_document():
    path = _template_path()
    doc = Document(path) if path else Document()
    if path:
        _clear_document_body(doc)
    _style_memory_document(doc)
    section = doc.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    return doc


def _add_memory_cover(doc, report, memory):
    project = memory.project_name if memory and memory.project_name else (f'Reporte #{report.id:05d}' if report.id else 'Memoria técnica independiente')
    client = report.cliente or 'Cliente no especificado'

    _add_cover_spacer(doc, 8)

    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(14)
    run = title.add_run('MEMORIA T\u00c9CNICA')
    run.bold = True
    run.font.name = 'Arial'
    run.font.size = Pt(24)
    run.font.color.rgb = RGBColor(0, 0, 0)

    client_p = doc.add_paragraph()
    client_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    client_p.paragraph_format.space_after = Pt(0)
    client_run = client_p.add_run(client.upper())
    client_run.bold = True
    client_run.font.name = 'Arial'
    client_run.font.size = Pt(22)
    client_run.font.color.rgb = RGBColor(0, 0, 0)

    project_p = doc.add_paragraph()
    project_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    project_p.paragraph_format.space_after = Pt(18)
    project_run = project_p.add_run(project.upper())
    project_run.bold = True
    project_run.font.name = 'Arial'
    project_run.font.size = Pt(18)
    project_run.font.color.rgb = RGBColor(0, 0, 0)

    meta = doc.add_paragraph()
    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
    meta.paragraph_format.line_spacing = 1.2
    meta_label = f'REPORTE #{report.id:05d}' if report.id else 'MEMORIA INDEPENDIENTE'
    meta_run = meta.add_run(f'{meta_label}\n{_format_date(report.fecha)}')
    meta_run.font.name = 'Arial'
    meta_run.font.size = Pt(11)
    meta_run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    _add_cover_spacer(doc, 6)
    prepared = doc.add_paragraph()
    prepared.alignment = WD_ALIGN_PARAGRAPH.CENTER
    prepared_run = prepared.add_run(f'Elaboro: {_safe_text(memory.prepared_by if memory else None, "GDS")}')
    prepared_run.font.name = 'Arial'
    prepared_run.font.size = Pt(10)
    prepared_run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)

    doc.add_page_break()


def _add_memory_index(doc, sections):
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_after = Pt(14)
    run = title.add_run('\u00cdNDICE')
    run.bold = True
    run.font.name = 'Arial'
    run.font.size = Pt(16)
    run.font.color.rgb = RGBColor(0, 0, 0)

    for idx, section in enumerate(sections, start=1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.35)
        p.paragraph_format.space_after = Pt(7)
        r = p.add_run(f'{idx}. {section.upper()}')
        r.font.name = 'Arial'
        r.font.size = Pt(11)
        r.bold = True
    doc.add_page_break()


def _add_memory_paragraph(doc, text):
    paragraph = doc.add_paragraph()
    run = paragraph.add_run(_safe_text(text, 'Sin informacion capturada.'))
    run.font.name = 'Arial'
    run.font.size = Pt(11)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    paragraph.paragraph_format.line_spacing = 1.18
    paragraph.paragraph_format.space_after = Pt(9)


def _add_memory_bullets(doc, items):
    for item in items:
        paragraph = doc.add_paragraph(style='List Paragraph')
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        paragraph.paragraph_format.left_indent = Inches(0.32)
        paragraph.paragraph_format.first_line_indent = Inches(-0.12)
        paragraph.paragraph_format.space_after = Pt(5)
        run = paragraph.add_run(item)
        run.font.name = 'Arial'
        run.font.size = Pt(10.5)


def _photo_abs_path(photo, memory=None, annotated_path=None):
    if not annotated_path and memory and memory.image_placements:
        saved = memory.image_placements.get(str(photo.id), {})
        annotated_path = saved.get('annotated_path')
    
    if annotated_path:
        candidate = os.path.join(settings.MEDIA_ROOT, annotated_path)
        if os.path.exists(candidate):
            return candidate

    try:
        if default_storage.exists(photo.path):
            return default_storage.path(photo.path)
    except Exception:
        pass

    candidate = os.path.join(settings.MEDIA_ROOT, photo.path)
    return candidate if os.path.exists(candidate) else None


def _get_memory_all_photos(report, memory=None):
    photos = []
    seen_ids = set()
    if isinstance(report, Report):
        for p in report.photos.all().order_by('id'):
            if p.id not in seen_ids:
                seen_ids.add(p.id)
                photos.append(p)
    elif report and hasattr(report, 'photos') and hasattr(report.photos, 'all'):
        for p in report.photos.all():
            if p.id not in seen_ids:
                seen_ids.add(p.id)
                photos.append(p)
    if memory and hasattr(memory, 'photos') and hasattr(memory.photos, 'all'):
        for p in memory.photos.all().order_by('id'):
            if p.id not in seen_ids:
                seen_ids.add(p.id)
                photos.append(p)
    return photos


def _memory_photo_cards(report, memory):
    placements = memory.image_placements or {}
    cards = []
    photos = _get_memory_all_photos(report, memory)
    for index, photo in enumerate(photos, start=1):
        saved = placements.get(str(photo.id), {})
        ann_path = saved.get('annotated_path')
        ann_url = None
        if ann_path:
            abs_ann = os.path.join(settings.MEDIA_ROOT, ann_path)
            if os.path.exists(abs_ann):
                ann_url = f'/media/{ann_path}'

        cards.append({
            'id': photo.id,
            'url': ann_url or f'/media/{photo.path}',
            'original_url': f'/media/{photo.path}',
            'annotated_url': ann_url,
            'annotations_json': json.dumps(saved.get('annotations') or []),
            'description': photo.descripcion or f'Evidencia {index}',
            'caption': saved.get('caption') or photo.descripcion or f'Evidencia {index}',
            'section': saved.get('section') or 'annex',
            'order': saved.get('order') or index,
            'include': saved.get('include', True),
            'include_annex': saved.get('include_annex', True),
        })
    return cards


def _collect_memory_image_placements(request, memory=None):
    existing_placements = (memory.image_placements or {}) if memory else {}
    included_ids = set(request.POST.getlist('memory_photo_include'))
    annex_ids = set(request.POST.getlist('memory_photo_include_annex'))
    placements = {}
    for raw_id in request.POST.getlist('memory_photo_id'):
        photo_id = str(raw_id)
        try:
            order = int(request.POST.get(f'memory_photo_order_{photo_id}') or 999)
        except (TypeError, ValueError):
            order = 999
        
        prev_saved = existing_placements.get(photo_id, {})
        placements[photo_id] = {
            'include': photo_id in included_ids,
            'include_annex': photo_id in annex_ids,
            'section': request.POST.get(f'memory_photo_section_{photo_id}') or 'annex',
            'caption': request.POST.get(f'memory_photo_caption_{photo_id}') or '',
            'order': order,
            'annotated_path': prev_saved.get('annotated_path'),
            'annotations': prev_saved.get('annotations'),
        }
    return placements


def _save_memory_extra_images(request, report, memory=None, start_order=999):
    created = []
    files = request.FILES.getlist('memory_extra_images')
    default_caption = request.POST.get('memory_extra_images_caption') or 'Evidencia de memoria técnica'
    real_report = report if isinstance(report, Report) else None
    for index, image in enumerate(files, start=1):
        path = default_storage.save(f'reportes/{image.name}', image)
        photo = ReportPhoto.objects.create(
            report=real_report,
            technical_memory=memory,
            path=path,
            descripcion=f'{default_caption} {index}' if len(files) > 1 else default_caption,
            user=request.user,
        )
        created.append((photo, start_order + index))
    return created


def _collect_memory_content_blocks(request):
    try:
        raw = json.loads(request.POST.get('content_blocks_json') or '[]')
    except (TypeError, json.JSONDecodeError):
        return []
    allowed = {'heading', 'paragraph', 'bullets', 'image', 'table', 'note'}
    blocks = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        block_type = item.get('type')
        if block_type not in allowed:
            block_type = 'paragraph'
        try:
            order = int(item.get('order') or index + 1)
        except (TypeError, ValueError):
            order = index + 1
        block = {
            'id': str(item.get('id') or f'custom_{index + 1}'),
            'type': block_type,
            'order': order,
            'title': str(item.get('title') or '').strip(),
            'subtitle': str(item.get('subtitle') or '').strip(),
            'text': str(item.get('text') or '').strip(),
            'photo_id': str(item.get('photo_id') or '').strip(),
            'table_key': str(item.get('table_key') or '').strip(),
        }
        if block['title'] or block['text'] or block['photo_id'] or block['table_key']:
            blocks.append(block)
    return sorted(blocks, key=lambda b: b['order'])


def _memory_images_for_section(report, memory, section_key, annex_only=False):
    placements = memory.image_placements or {}
    photos = []
    all_photos = _get_memory_all_photos(report, memory)
    for photo in all_photos:
        saved = placements.get(str(photo.id), {})
        include = saved.get('include', True)
        include_annex = saved.get('include_annex', True)
        target = saved.get('section') or 'annex'
        if annex_only:
            if not include_annex:
                continue
        elif not include or target != section_key:
            continue
        photos.append({
            'photo': photo,
            'caption': saved.get('caption') or photo.descripcion or 'Evidencia tecnica',
            'order': saved.get('order') or 999,
            'annotated_path': saved.get('annotated_path'),
        })
    return sorted(photos, key=lambda item: (item['order'], item['photo'].id))


def _add_memory_content_blocks(doc, report, memory):
    blocks = memory.content_blocks or []
    if not blocks:
        return
    photos_by_id = {str(photo.id): photo for photo in _get_memory_all_photos(report, memory)}
    tables = memory.technical_tables or {}
    for block in sorted(blocks, key=lambda item: item.get('order', 999)):
        block_type = block.get('type') or 'paragraph'
        title = block.get('title') or 'Módulo adicional'
        subtitle = block.get('subtitle') or ''
        text = block.get('text') or ''

        _add_section_title(doc, title)
        if subtitle:
            _add_subsection_title(doc, subtitle)

        if block_type == 'bullets':
            lines = [line.strip('- *•').strip() for line in text.splitlines() if line.strip()]
            _add_memory_bullets(doc, lines or [text])
        elif block_type == 'note':
            _add_memory_paragraph(doc, f'Nota: {text}')
        elif text:
            _add_memory_paragraph(doc, text)

        photo_id = block.get('photo_id')
        if photo_id and str(photo_id) in photos_by_id:
            photo = photos_by_id[str(photo_id)]
            _add_memory_images(doc, [{
                'photo': photo,
                'caption': block.get('title') or photo.descripcion or 'Evidencia técnica',
                'order': 1
            }], memory=memory)

        table_key = block.get('table_key')
        if table_key and tables.get(table_key):
            _add_dynamic_table(doc, title, tables.get(table_key))


def _add_memory_images(doc, image_items, title=None, max_images=None, memory=None):
    selected = image_items[:max_images] if max_images else image_items
    if not selected:
        return
    if title:
        _add_section_title(doc, title)
    for idx, item in enumerate(selected, start=1):
        photo = item['photo']
        caption_text = item['caption']
        caption = doc.add_paragraph()
        caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        caption.paragraph_format.space_before = Pt(6)
        caption.paragraph_format.space_after = Pt(4)
        run = caption.add_run(f'Ilustracion {idx}: {_safe_text(caption_text, "Evidencia tecnica")}')
        run.bold = True
        run.font.name = 'Arial'
        run.font.size = Pt(9)

        photo_path = _photo_abs_path(photo, memory=memory, annotated_path=item.get('annotated_path'))
        if photo_path:
            try:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.add_run().add_picture(photo_path, width=Inches(5.65))
                p.paragraph_format.space_after = Pt(10)
            except Exception:
                doc.add_paragraph(f'No fue posible insertar la imagen: {photo.path}')
        else:
            doc.add_paragraph(f'Archivo no encontrado: {photo.path}')



def _report_memory_defaults(report):
    service_text = report.inst_descripcion or report.solucion or report.notas or ''
    project_name = report.cliente or (f'Reporte #{report.id:05d}' if report.id else 'Memoria técnica independiente')
    if report.tipo_servicio:
        project_name = f'Memoria tecnica - {report.tipo_servicio} - {project_name}'

    return {
        'project_name': project_name,
        'client_context': (
            f'El presente documento describe los trabajos tecnicos realizados para {report.cliente or "el cliente"}, '
            f'ubicado en {report.direccion or "la direccion registrada"}. '
            f'El servicio base corresponde a {report.tipo_servicio or "un servicio tecnico"} y se documentan los aspectos relevantes para operacion y soporte.'
        ),
        'objective': 'Documentar el alcance tecnico, configuracion, equipos, evidencias y consideraciones del servicio realizado, dejando una referencia clara para operacion, mantenimiento y futuras intervenciones.',
        'audience': 'Personal tecnico de GDS, responsables de TI del cliente, administradores autorizados y personal de soporte que requiera consultar la solucion implementada.',
        'limitations': 'La memoria tecnica resume la solucion implementada y sus parametros principales. No sustituye manuales oficiales de fabricante, politicas internas del cliente ni procedimientos de administracion avanzada.',
        'solution_overview': service_text,
        'architecture': 'Describir aqui la topologia general de la solucion, equipos principales, relacion entre componentes y criterios de operacion.',
        'physical_connectivity': 'Registrar aqui medios fisicos utilizados, rutas de cableado, racks, IDF/MDF, puertos, fibra/cobre, canalizacion y puntos de conexion relevantes.',
        'technologies': 'Listar aqui tecnologias implementadas: VLANs, switching, routing, PoE, CCTV, wireless, firewall, telefonia IP, autenticacion, monitoreo u otras segun aplique.',
        'network_services': 'Registrar aqui servicios y parametros: direccionamiento IP, VLANs, DHCP, DNS, rutas, SSIDs, puertos troncales/de acceso, reglas o politicas relevantes.',
        'security_notes': 'Registrar usuarios administrativos, responsables de resguardo, recomendaciones de acceso, respaldos de configuracion y controles de seguridad aplicados.',
        'equipment_inventory': 'Agregar resumen de equipos instalados o configurados, modelos, ubicaciones, funcion y estado de entrega.',
        'credentials_notes': 'Registrar solo notas de entrega o resguardo. Evitar capturar contrasenas reales si no deben quedar dentro del documento.',
        'annexes': 'Datasheets, planos, diagramas, capturas de configuracion, respaldos, fotografias, manuales o ligas oficiales de fabricante.',
    }


def _infer_memory_categories(report):
    haystack = ' '.join([
        report.tipo_servicio or '',
        report.inst_especificacion or '',
        report.inst_descripcion or '',
        report.falla_comun or '',
        report.falla_otro or '',
        report.solucion or '',
        report.materiales_extras or '',
        report.notas or '',
        ' '.join(mat.nombre for mat in report.materials.all()),
        ' '.join(photo.descripcion or '' for photo in report.photos.all()),
    ]).lower()

    matches = []
    for category, keywords in MEMORY_CATEGORY_KEYWORDS.items():
        if any(keyword in haystack for keyword in keywords):
            matches.append(category)
    return matches or ['otro']


def _report_memory_table_suggestions(report, categories):
    material_rows = []
    for mat in report.materials.all()[:12]:
        material_rows.append(f'{mat.nombre} |  |  |  | Cantidad: {mat.cantidad}')

    photo_rows = []
    for index, photo in enumerate(report.photos.all()[:12], start=1):
        desc = photo.descripcion or f'Evidencia {index}'
        photo_rows.append(f'Evidencia {index} |  |  |  |  | {desc}')

    suggestions = {}
    if 'networking' in categories or 'cableado' in categories:
        suggestions['vlan_table'] = 'VLAN | Area | Red | Prefijo | Asignacion\n10 | Datos | Pendiente | /24 | DHCP\n20 | Administracion | Pendiente | /24 | DHCP\n50 | CCTV | Pendiente | /24 | Estatico'
        suggestions['equipment_table'] = 'Equipo | Hostname | IP gestion | Usuario | Notas\nRouter | Pendiente | Pendiente | Administrador | Borde de red\nSwitch | Pendiente | Pendiente | Administrador | Acceso/Core'
        suggestions['links_table'] = 'Origen | Equipo | Puerto | Destino | Equipo | Puerto\nMDF | Core/Router | Pendiente | IDF/Area | Switch/AP/Camara | Pendiente'
    if 'wireless' in categories:
        suggestions['wireless_table'] = 'VLAN | Red | SSID | Seguridad | Control de trafico\n20 | Pendiente | SSID-Principal | WPA2/WPA3 | Segun politica\n30 | Pendiente | SSID-Invitados | WPA2/WPA3 | Limitado'
    if 'cctv' in categories:
        suggestions['camera_table'] = 'Camara | IP | Usuario | Serie | Modelo | Ubicacion\n' + ('\n'.join(photo_rows) if photo_rows else 'Cam 1 | Pendiente | Administrador | Pendiente | Pendiente | Pendiente')
    if 'telefonia' in categories:
        suggestions['phone_table'] = 'Extension | IP | Usuario | Serie | Modelo | Ubicacion\n1001 | Pendiente | Pendiente | Pendiente | Pendiente | Pendiente'
    if material_rows and 'equipment_table' not in suggestions:
        suggestions['equipment_table'] = 'Equipo | Hostname | IP gestion | Usuario | Notas\n' + '\n'.join(material_rows)
    return suggestions


@login_required
def memoria_tecnica(request, pk):
    force_standalone = '/memorias-tecnicas/' in request.path
    report = None if force_standalone else Report.for_user(request.user).select_related('vehicle').prefetch_related('photos__user', 'materials', 'visitas').filter(pk=pk).first()
    standalone = False
    if report:
        memory, _ = ReportTechnicalMemory.objects.get_or_create(
            report=report,
            defaults={
                'created_by': request.user,
                'project_name': report.cliente or f'Reporte #{report.id}',
                'client_name': report.cliente,
                'client_address': report.direccion,
                'client_phone': report.cliente_telefono,
                'client_contact': report.cliente_contacto,
                'client_city': report.ciudad,
                'service_date': report.fecha,
                'service_type': report.tipo_servicio,
                'client_context': report.inst_descripcion or report.solucion or report.notas,
                'prepared_by': request.user.name,
            }
        )
    else:
        memory = get_object_or_404(ReportTechnicalMemory, pk=pk, report__isnull=True)
        if request.user.role != 'admin' and memory.created_by_id not in [None, request.user.id]:
            messages.error(request, 'No tienes acceso a esta memoria técnica.')
            return redirect('reportes.memoria_tecnica.entry')
        standalone = True
        report = _StandaloneReportContext(memory)

    if request.method == 'POST':
        memory.service_categories = request.POST.getlist('service_categories')
        memory.project_name = request.POST.get('project_name') or None
        memory.client_name = request.POST.get('client_name') or None
        memory.client_address = request.POST.get('client_address') or None
        memory.client_phone = request.POST.get('client_phone') or None
        memory.client_contact = request.POST.get('client_contact') or None
        memory.client_city = request.POST.get('client_city') or None
        memory.service_date = request.POST.get('service_date') or None
        memory.service_type = request.POST.get('service_type') or None
        memory.client_context = request.POST.get('client_context') or None
        memory.objective = request.POST.get('objective') or None
        memory.audience = request.POST.get('audience') or None
        memory.limitations = request.POST.get('limitations') or None
        memory.solution_overview = request.POST.get('solution_overview') or None
        memory.architecture = request.POST.get('architecture') or None
        memory.physical_connectivity = request.POST.get('physical_connectivity') or None
        memory.technologies = request.POST.get('technologies') or None
        memory.network_services = request.POST.get('network_services') or None
        memory.security_notes = request.POST.get('security_notes') or None
        memory.equipment_inventory = request.POST.get('equipment_inventory') or None
        memory.credentials_notes = request.POST.get('credentials_notes') or None
        memory.annexes = request.POST.get('annexes') or None
        memory.prepared_by = request.POST.get('prepared_by') or None
        memory.reviewed_by = request.POST.get('reviewed_by') or None
        memory.technical_tables = {
            field: request.POST.get(field, '').strip()
            for field in MEMORY_TABLE_FIELDS
            if request.POST.get(field, '').strip()
        }
        placements = _collect_memory_image_placements(request, memory)
        for photo, order in _save_memory_extra_images(request, report, memory=memory):
            placements[str(photo.id)] = {
                'include': True,
                'include_annex': True,
                'section': 'annex',
                'caption': photo.descripcion or 'Evidencia de memoria tecnica',
                'order': order,
            }
        memory.image_placements = placements
        memory.content_blocks = _collect_memory_content_blocks(request)

        raw_sections = request.POST.get('active_sections')
        if raw_sections:
            try:
                parsed_sections = json.loads(raw_sections)
                if isinstance(parsed_sections, list):
                    memory.active_sections = parsed_sections
            except (ValueError, TypeError):
                memory.active_sections = request.POST.getlist('active_sections')
        elif 'active_sections' in request.POST:
            memory.active_sections = request.POST.getlist('active_sections')
        elif not memory.active_sections:
            memory.active_sections = list(DEFAULT_MEMORY_SECTIONS)

        memory.save()

        mem_link = f'/reportes/memorias-tecnicas/{memory.id}/' if standalone else f'/reportes/{report.id}/memoria-tecnica/'
        notify_users(
            admins_and(report_people(report) if report else []),
            title=f'Memoria técnica guardada #{memory.id}',
            body=f'{request.user.name} guardó la memoria técnica de {memory.project_name or (report.cliente if report else None) or "Sin cliente"}.',
            link_url=mem_link,
            level='info',
            category='memoria_tecnica',
            target_type='memoria_tecnica',
            target_id=memory.id,
            actor=request.user,
            exclude_actor=True,
        )

        messages.success(request, 'Ficha tecnica guardada correctamente.')
        if request.POST.get('action') == 'download':
            if standalone:
                return redirect('reportes.memoria_tecnica.standalone.download', pk=memory.id)
            return redirect('reportes.memoria_tecnica.download', pk=report.id)
        if standalone:
            return redirect('reportes.memoria_tecnica.standalone', pk=memory.id)
        return redirect('reportes.memoria_tecnica', pk=report.id)

    suggested_categories = _infer_memory_categories(report)
    available_reports = Report.for_user(request.user).order_by('-fecha', '-id').values(
        'id', 'cliente', 'fecha', 'tipo_servicio'
    )[:30]

    active_sections = memory.active_sections if memory.active_sections else list(DEFAULT_MEMORY_SECTIONS)
    if 'portada' not in active_sections:
        active_sections.insert(0, 'portada')

    return render(request, 'reportes/memoria_tecnica_form.html', {
        'report': report,
        'memory': memory,
        'active_sections': active_sections,
        'section_catalog': MEMORY_SECTION_CATALOG,
        'default_sections': DEFAULT_MEMORY_SECTIONS,
        'service_options': MEMORY_SERVICE_OPTIONS,
        'selected_services': set(memory.service_categories or []),
        'technical_tables': memory.technical_tables or {},
        'autofill_defaults': _report_memory_defaults(report),
        'service_templates': MEMORY_AUTOFILL_TEMPLATES,
        'suggested_categories': suggested_categories,
        'table_suggestions': _report_memory_table_suggestions(report, suggested_categories),
        'image_sections': MEMORY_IMAGE_SECTIONS,
        'memory_photo_cards': _memory_photo_cards(report, memory),
        'memory_content_blocks': memory.content_blocks or [],
        'available_reports': list(available_reports),
    })


@login_required
def memoria_tecnica_entry(request):
    if request.GET.get('standalone') == '1':
        memory = ReportTechnicalMemory.objects.create(
            report=None,
            created_by=request.user,
            project_name='Memoria técnica independiente',
            prepared_by=request.user.name,
        )
        return redirect('reportes.memoria_tecnica.standalone', pk=memory.id)

    report_id = request.GET.get('report_id')
    user_reports = Report.for_user(request.user).order_by('-fecha', '-id')

    if report_id:
        report = get_object_or_404(user_reports, pk=report_id)
        return redirect('reportes.memoria_tecnica', pk=report.id)

    latest_report = user_reports.first()
    if not latest_report:
        memory = ReportTechnicalMemory.objects.create(
            report=None,
            created_by=request.user,
            project_name='Memoria técnica independiente',
            prepared_by=request.user.name,
        )
        return redirect('reportes.memoria_tecnica.standalone', pk=memory.id)

    return redirect('reportes.memoria_tecnica', pk=latest_report.id)


@login_required
def memoria_tecnica_standalone(request, pk):
    memory = get_object_or_404(ReportTechnicalMemory, pk=pk, report__isnull=True)
    if request.user.role != 'admin' and memory.created_by_id not in [None, request.user.id]:
        messages.error(request, 'No tienes acceso a esta memoria técnica.')
        return redirect('reportes.memoria_tecnica.entry')
    return memoria_tecnica(request, pk)


def _handle_photo_annotation_save(request, memory, report=None):
    try:
        data = json.loads(request.body)
    except (TypeError, json.JSONDecodeError):
        data = request.POST

    photo_id = str(data.get('photo_id') or '')
    image_data = data.get('image_data') or ''
    annotations_raw = data.get('annotations')

    if not photo_id or not image_data:
        return JsonResponse({'success': False, 'error': 'Datos incompletos'}, status=400)

    try:
        if report:
            photo = report.photos.get(pk=photo_id)
        else:
            photo = ReportPhoto.objects.get(pk=photo_id)
            if photo.technical_memory_id != memory.id and photo.report_id != getattr(memory.report, 'id', None):
                return JsonResponse({'success': False, 'error': 'Permiso denegado para esta foto'}, status=403)
    except ReportPhoto.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'Foto no encontrada'}, status=404)

    if ',' in image_data:
        _, base64_str = image_data.split(',', 1)
    else:
        base64_str = image_data

    try:
        img_bytes = base64.b64decode(base64_str)
    except Exception as e:
        return JsonResponse({'success': False, 'error': f'Error decodificando imagen: {str(e)}'}, status=400)

    annotations_dir = os.path.join(settings.MEDIA_ROOT, 'reportes', 'annotations')
    os.makedirs(annotations_dir, exist_ok=True)

    filename = f'photo_{photo.id}_annotated.png'
    abs_path = os.path.join(annotations_dir, filename)
    with open(abs_path, 'wb') as f:
        f.write(img_bytes)

    rel_path = f'reportes/annotations/{filename}'

    placements = memory.image_placements or {}
    if photo_id not in placements:
        placements[photo_id] = {
            'include': True,
            'include_annex': True,
            'section': 'annex',
            'caption': photo.descripcion or '',
            'order': 999,
        }
    
    placements[photo_id]['annotated_path'] = rel_path
    if isinstance(annotations_raw, str):
        try:
            placements[photo_id]['annotations'] = json.loads(annotations_raw)
        except Exception:
            placements[photo_id]['annotations'] = annotations_raw
    else:
        placements[photo_id]['annotations'] = annotations_raw

    memory.image_placements = placements
    memory.save()

    ts = int(time.time())
    return JsonResponse({
        'success': True,
        'photo_id': photo.id,
        'annotated_url': f'/media/{rel_path}?v={ts}',
    })


@login_required
def save_photo_annotation(request, pk):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)
    
    report = get_object_or_404(Report.for_user(request.user), pk=pk)
    memory, _ = ReportTechnicalMemory.objects.get_or_create(report=report)
    return _handle_photo_annotation_save(request, memory=memory, report=report)


@login_required
def save_standalone_photo_annotation(request, pk):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Metodo no permitido'}, status=405)
    
    memory = _standalone_memory_for_user(request.user, pk)
    if not memory:
        return JsonResponse({'success': False, 'error': 'Memoria técnica no disponible'}, status=404)
    return _handle_photo_annotation_save(request, memory=memory, report=None)


@login_required
def memoria_tecnica_download(request, pk):
    force_standalone = '/memorias-tecnicas/' in request.path
    report = None if force_standalone else Report.for_user(request.user).select_related('vehicle').prefetch_related('photos__user', 'materials', 'visitas').filter(pk=pk).first()
    if report:
        memory, _ = ReportTechnicalMemory.objects.get_or_create(
            report=report,
            defaults={
                'created_by': request.user,
                'project_name': report.cliente or f'Reporte #{report.id}',
                'client_name': report.cliente,
                'client_address': report.direccion,
                'client_phone': report.cliente_telefono,
                'client_contact': report.cliente_contacto,
                'client_city': report.ciudad,
                'service_date': report.fecha,
                'service_type': report.tipo_servicio,
                'client_context': report.inst_descripcion or report.solucion or report.notas,
                'prepared_by': request.user.name,
            }
        )
    else:
        memory = _standalone_memory_for_user(request.user, pk)
        if not memory:
            raise Http404('Memoria técnica no disponible.')
        report = _StandaloneReportContext(memory)
    active_sections = memory.active_sections if (memory and memory.active_sections) else list(DEFAULT_MEMORY_SECTIONS)
    has_sec = lambda key: key in active_sections

    doc = _new_memory_document()
    _set_memory_header_footer(doc, report, memory)
    _add_memory_cover(doc, report, memory)

    # Construir índice dinámico según los módulos activos
    doc_index = []
    if has_sec('intro'):
        doc_index.append('Introducción')
        if memory and memory.objective:
            doc_index.append('Objetivo')
        if memory and memory.audience:
            doc_index.append('Audiencia')
        if memory and memory.limitations:
            doc_index.append('Limitantes')

    doc_index.append('Datos generales')

    if has_sec('servicio'):
        doc_index.append('Servicio y categorías')

    if has_sec('solucion'):
        doc_index.append('Descripción técnica')
        if memory and (memory.architecture or memory.physical_connectivity or memory.technologies or memory.network_services):
            doc_index.append('Arquitectura y configuración')

    if has_sec('seguridad') and memory and memory.security_notes:
        doc_index.append('Seguridad y administración')

    # Módulos personalizados agregados por el usuario
    if memory and memory.content_blocks:
        for block in sorted(memory.content_blocks, key=lambda b: b.get('order', 999)):
            b_title = block.get('title') or (block.get('text', '')[:40] if block.get('type') == 'heading' else 'Apartado técnico')
            if b_title and b_title not in doc_index:
                doc_index.append(b_title)

    if has_sec('tablas') and memory and memory.technical_tables:
        doc_index.append('Tablas técnicas')

    if has_sec('evidencia'):
        doc_index.append('Evidencia fotográfica')

    if has_sec('cierre'):
        doc_index.append('Inventario y anexos')

    _add_memory_index(doc, doc_index)

    if has_sec('intro') and memory:
        _add_section_title(doc, 'Introducción')
        _add_memory_paragraph(doc, _safe_text(memory.client_context, 'Sin contexto capturado.'))
        _add_memory_images(doc, _memory_images_for_section(report, memory, 'intro'))

        _add_section_title(doc, 'Objetivo')
        _add_memory_paragraph(doc, _safe_text(memory.objective, 'Documentar los aspectos tecnicos relevantes del servicio realizado.'))

        _add_section_title(doc, 'Audiencia')
        _add_memory_paragraph(doc, _safe_text(memory.audience, 'Personal tecnico y responsables de operacion o mantenimiento.'))

        _add_section_title(doc, 'Limitantes')
        _add_memory_paragraph(doc, _safe_text(memory.limitations, 'Este documento describe la solucion implementada y no sustituye manuales oficiales de fabricantes.'))

    _add_section_title(doc, 'Datos generales')
    _add_info_table(doc, [
        ('Proyecto', memory.project_name if memory else None),
        ('Cliente', report.cliente),
        ('Direccion', report.direccion),
        ('Ciudad', report.ciudad),
        ('Telefono', report.cliente_telefono),
        ('Contacto', report.cliente_contacto),
        ('Fecha principal', _format_date(report.fecha)),
        ('Ultimo traslado del servicio (oficina)', f'{_format_time(report.hora_inicio)} - {_format_time(report.hora_fin)}'),
        ('Tipo de servicio', report.tipo_servicio),
        ('Forma de pago', report.forma_pago),
        ('Elaboro', memory.prepared_by if memory else None),
        ('Reviso', memory.reviewed_by if memory else None),
    ])

    if report.visitas.exists():
        _add_section_title(doc, 'Visitas registradas')
        visit_rows = []
        for visita in report.visitas.all().order_by('fecha', 'hora_inicio'):
            actual_schedule = 'Pendiente'
            if visita.hora_inicio_real or visita.hora_fin_real:
                actual_schedule = (
                    f'{_format_date(visita.fecha_real)} '
                    f'{_format_time(visita.hora_inicio_real)} - {_format_time(visita.hora_fin_real)}'
                )
            visit_rows.append((
                _format_date(visita.fecha),
                f'Programado: {_format_time(visita.hora_inicio)} - {_format_time(visita.hora_fin)} | '
                f'Oficina: {_format_date(visita.fecha_salida_oficina)} '
                f'{_format_time(visita.hora_salida_oficina)} - {_format_time(visita.hora_regreso_oficina)} | '
                f'Real: {actual_schedule} | '
                f'Colaboradores externos: {_safe_text(visita.colaboradores_externos, "Ninguno")}'
            ))
        _add_info_table(doc, visit_rows)

    _add_section_title(doc, 'Personal asignado')
    _add_info_table(doc, [
        ('Tecnicos', report.tecnicos),
        ('Proyectista', report.proyectista),
        ('Validado por', report.validado_por),
        ('Referencia validacion', report.validado_ref),
    ])

    if report.firma_cliente:
        _add_section_title(doc, 'Cierre y aceptacion del cliente')
        _add_info_table(doc, [
            ('Validado por', report.validado_por),
            ('Referencia / Puesto', report.validado_ref),
        ])
        try:
            signature_data = report.firma_cliente.split(',', 1)[-1]
            signature_bytes = base64.b64decode(signature_data)
            paragraph = doc.add_paragraph('Firma del cliente')
            paragraph.add_run().add_picture(BytesIO(signature_bytes), width=Inches(2.8))
        except Exception:
            logger.warning('No se pudo insertar la firma del cliente en el Word del reporte %s', report.id)

    if has_sec('servicio'):
        _add_section_title(doc, 'Servicio y categorías')
        if memory and memory.service_categories:
            cats = [dict(MEMORY_SERVICE_OPTIONS).get(c, c) for c in memory.service_categories]
            _add_memory_paragraph(doc, f'Categorías técnicas: {", ".join(cats)}')
        material_rows = [(mat.nombre, mat.cantidad) for mat in report.materials.all()]
        if material_rows:
            _add_section_title(doc, 'Materiales')
            _add_info_table(doc, material_rows)
        elif report.materiales_extras:
            _add_section_title(doc, 'Materiales')
            _add_info_table(doc, [('Materiales registrados', report.materiales_extras)])
        if memory:
            _add_memory_images(doc, _memory_images_for_section(report, memory, 'materials'))

    if has_sec('solucion'):
        _add_section_title(doc, 'Descripción técnica')
        if memory and memory.solution_overview:
            _add_memory_paragraph(doc, memory.solution_overview)

        if report.tipo_servicio == 'Programado':
            _add_info_table(doc, [
                ('No. cotizacion', report.cotizacion_numero),
                ('Especificacion', report.inst_especificacion),
                ('Descripcion', report.inst_descripcion),
            ])
        else:
            _add_info_table(doc, [
                ('Falla reportada', f'{_safe_text(report.falla_comun)}{(" - " + report.falla_otro) if report.falla_otro else ""}'),
                ('Solucion aplicada', report.solucion),
            ])

        if memory:
            if memory.architecture:
                _add_section_title(doc, 'Arquitectura de la solución')
                _add_memory_paragraph(doc, memory.architecture)
                _add_memory_images(doc, _memory_images_for_section(report, memory, 'architecture'))
            if memory.physical_connectivity:
                _add_section_title(doc, 'Conectividad física')
                _add_memory_paragraph(doc, memory.physical_connectivity)
                _add_memory_images(doc, _memory_images_for_section(report, memory, 'physical'))
            if memory.technologies:
                _add_section_title(doc, 'Tecnologías implementadas')
                _add_memory_paragraph(doc, memory.technologies)
                _add_memory_images(doc, _memory_images_for_section(report, memory, 'technologies'))
            if memory.network_services:
                _add_section_title(doc, 'Servicios de red y configuración')
                _add_memory_paragraph(doc, memory.network_services)

    if has_sec('seguridad') and memory and memory.security_notes:
        _add_section_title(doc, 'Seguridad y administración')
        _add_memory_paragraph(doc, memory.security_notes)
        _add_memory_images(doc, _memory_images_for_section(report, memory, 'security'))

    # Agregar módulos personalizados si existen
    if memory and memory.content_blocks:
        _add_memory_content_blocks(doc, report, memory)

    if has_sec('tablas') and memory:
        if memory.equipment_inventory:
            _add_section_title(doc, 'Inventario técnico')
            _add_memory_paragraph(doc, memory.equipment_inventory)
        tables = memory.technical_tables or {}
        _add_dynamic_table(doc, 'VLANs / Segmentos IP', tables.get('vlan_table'))
        _add_dynamic_table(doc, 'Equipos de red / Inventario', tables.get('equipment_table'))
        _add_dynamic_table(doc, 'SSIDs / Wireless', tables.get('wireless_table'))
        _add_dynamic_table(doc, 'Relación de cámaras', tables.get('camera_table'))
        _add_dynamic_table(doc, 'Relación de teléfonos', tables.get('phone_table'))
        _add_dynamic_table(doc, 'Enlaces / Puertos / Fibra', tables.get('links_table'))

    _add_section_title(doc, 'Ubicación y notas')
    _add_info_table(doc, [
        ('Coordenadas', f'{report.lat}, {report.lng}' if report.lat and report.lng else None),
        ('Notas', report.notas),
    ])

    if has_sec('evidencia') and memory:
        _add_memory_images(
            doc,
            _memory_images_for_section(report, memory, 'annex', annex_only=True),
            title='Evidencia fotográfica',
        )

    if has_sec('cierre') and memory:
        if memory.credentials_notes:
            _add_section_title(doc, 'Accesos y credenciales')
            _add_memory_paragraph(doc, memory.credentials_notes)
        if memory.annexes:
            _add_section_title(doc, 'Anexos')
            _add_memory_paragraph(doc, memory.annexes)
            _add_memory_images(doc, _memory_images_for_section(report, memory, 'closure'))
        else:
            _add_memory_images(doc, _memory_images_for_section(report, memory, 'closure'), title='Cierre documental')

    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)

    response = HttpResponse(
        buffer.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    )
    filename = (
        f'Memoria_Tecnica_Reporte_{report.id:05d}.docx'
        if report.id
        else f'Memoria_Tecnica_Independiente_{memory.id:05d}.docx'
    )
    response['Content-Disposition'] = f'attachment; filename={filename}'
    return response


@login_required
def memoria_tecnica_standalone_download(request, pk):
    memory = get_object_or_404(ReportTechnicalMemory, pk=pk, report__isnull=True)
    if request.user.role != 'admin' and memory.created_by_id not in [None, request.user.id]:
        raise Http404('Memoria técnica no disponible.')
    return memoria_tecnica_download(request, pk)


@login_required
def memoria_tecnica_standalone_delete(request, pk):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    memory = _standalone_memory_for_user(request.user, pk)
    if not memory:
        raise Http404('Memoria técnica no disponible.')
    project_name = memory.project_name or f'Memoria #{memory.id}'
    memory_id = memory.id
    memory.delete()
    notify_users(
        admins_and([]),
        title=f'Memoria técnica eliminada #{memory_id}',
        body=f'{request.user.name} eliminó la memoria técnica "{project_name}".',
        link_url='/reportes/',
        level='warning',
        category='memoria_tecnica',
        target_type='memoria_tecnica',
        target_id=memory_id,
        actor=request.user,
        exclude_actor=True,
    )
    messages.success(request, f'La memoria "{project_name}" ha sido eliminada correctamente.')
    return redirect('reportes.index')


# ═════════════════════════════════════════════════════════════════════════════
# MONITOREO DE REPORTES EN TIEMPO REAL (LIVE MONITORING & SYNC)
# ═════════════════════════════════════════════════════════════════════════════

@login_required
def live_dashboard(request):
    """Centro de monitoreo en vivo para Administradores y Supervisores."""
    user = request.user
    if user.role not in ['admin', 'admin_ventas', 'soporte_tecnico']:
        messages.error(request, 'El monitoreo en vivo está disponible para administración y supervisión.')
        return redirect('reportes.index')
    en_progreso = Report.for_user(user).filter(status=Report.STATUS_EN_PROGRESO).select_related('vehicle', 'created_by').prefetch_related('photos').order_by('-ultima_actividad', '-id')
    completados_hoy = Report.for_user(user).filter(
        status=Report.STATUS_COMPLETADO,
        created_at__date=timezone.now().date()
    ).select_related('vehicle', 'created_by').order_by('-updated_at')[:15]

    from dashboard.models import SiteSurvey
    surveys_en_campo = SiteSurvey.for_user(user).filter(en_campo=True).prefetch_related('photos', 'diagrams').order_by('-ultima_actividad', '-id')

    return render(request, 'reportes/en_vivo_list.html', {
        'en_progreso': en_progreso,
        'en_progreso_count': en_progreso.count(),
        'surveys_en_campo': surveys_en_campo,
        'surveys_en_campo_count': surveys_en_campo.count(),
        'completados_hoy': completados_hoy,
        'hoy': timezone.now().date(),
    })


@login_required
def live_start(request):
    """Inicia un reporte en vivo en campo en estado 'en_progreso'."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    try:
        data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except Exception:
        data = request.POST

    # Un técnico no crea reportes: inicia únicamente uno que administración
    # ya le asignó. Esto evita duplicados y conserva el equipo definido por el
    # administrador.
    existing_report_id = data.get('report_id')
    if user.role in ['tecnico', 'tecnicos'] and existing_report_id:
        report = get_object_or_404(Report.for_user(user), pk=existing_report_id)
        if report.status == Report.STATUS_COMPLETADO and not _pending_service_visits(report).exists():
            return JsonResponse({'success': False, 'error': 'Este reporte ya fue concluido.'}, status=409)
        if report.status not in [Report.STATUS_ASIGNADO, Report.STATUS_EN_PROGRESO, Report.STATUS_COMPLETADO]:
            return JsonResponse({'success': False, 'error': 'Este reporte no está disponible para iniciar.'}, status=409)
        if report.status == Report.STATUS_EN_PROGRESO:
            return JsonResponse({
                'success': True,
                'report_id': report.id,
                'edit_url': f'/reportes/{report.id}/edit/?live=1',
                'monitor_url': f'/reportes/{report.id}/monitor/',
            })
        now = timezone.now()
        local_now = timezone.localtime(now)
        service_visit = _next_service_visit(report, user, local_now.date())
        service_visit.fecha_salida_oficina = local_now.date()
        service_visit.hora_salida_oficina = local_now.time().replace(tzinfo=None, microsecond=0)
        service_visit.fecha_regreso_oficina = None
        service_visit.hora_regreso_oficina = None
        service_visit.estado_documentacion = ReporteVisita.ESTADO_EN_PROGRESO
        service_visit.save(update_fields=[
            'fecha_salida_oficina',
            'hora_salida_oficina',
            'fecha_regreso_oficina',
            'hora_regreso_oficina',
            'estado_documentacion',
            'updated_at',
        ])
        report.status = Report.STATUS_EN_PROGRESO
        report.fecha = local_now.date()
        report.hora_inicio = service_visit.hora_salida_oficina
        report.hora_fin = None
        report.ultima_actividad = now
        report.save(update_fields=['status', 'fecha', 'hora_inicio', 'hora_fin', 'ultima_actividad', 'updated_at'])

        from dashboard.notifications import users_by_role
        notify_users(
            users_by_role('admin', 'admin_ventas'),
            title=f'Salida de oficina registrada #{report.id}',
            body=f'{user.name} registró la salida de oficina para {report.cliente or "un servicio asignado"}.',
            link_url=f'/reportes/{report.id}/monitor/',
            level='info',
            category='reportes',
            target_type='reporte',
            target_id=report.id,
            actor=user,
        )
        return JsonResponse({
            'success': True,
            'report_id': report.id,
            'visit_id': service_visit.id,
            'edit_url': f'/reportes/{report.id}/edit/?live=1',
            'monitor_url': f'/reportes/{report.id}/monitor/',
        })

    if not _can_create_report(user):
        return JsonResponse({
            'success': False,
            'error': 'Los servicios deben ser asignados por administracion antes de iniciar el monitoreo.',
        }, status=403)

    site_survey_id = data.get('site_survey_id')
    site_survey = _survey_for_report_user(user, site_survey_id) if site_survey_id else None

    cliente = data.get('cliente') or (site_survey.cliente_nombre if site_survey else '') or 'Servicio en campo'
    direccion = data.get('direccion') or (site_survey.cliente_direccion if site_survey else '')
    ciudad = data.get('ciudad') or (site_survey.ciudad if site_survey else '')
    tipo_servicio = data.get('tipo_servicio') or 'Servicio Técnico'
    vehicle_id = data.get('vehicle_id') or None
    lat = data.get('lat') or (site_survey.lat if site_survey else None)
    lng = data.get('lng') or (site_survey.lng if site_survey else None)

    now = timezone.now()
    local_now = timezone.localtime(now)
    report = Report.objects.create(
        cliente=cliente,
        direccion=direccion,
        ciudad=ciudad,
        tipo_servicio=tipo_servicio,
        tecnicos=user.name,
        site_survey=site_survey,
        vehicle_id=int(vehicle_id) if vehicle_id else None,
        lat=lat if lat else None,
        lng=lng if lng else None,
        status=Report.STATUS_EN_PROGRESO,
        created_by=user,
        fecha=local_now.date(),
        hora_inicio=local_now.time().replace(tzinfo=None, microsecond=0),
        ultima_actividad=now,
    )
    service_visit = ReporteVisita.objects.create(
        reporte=report,
        personal=user.name,
        fecha_salida_oficina=local_now.date(),
        hora_salida_oficina=local_now.time().replace(tzinfo=None, microsecond=0),
    )

    from dashboard.notifications import users_by_role
    notify_users(
        users_by_role('admin', 'admin_ventas'),
        title=f'Salida de oficina registrada #{report.id}',
        body=f'{user.name} registró la salida de oficina para {report.cliente}.',
        link_url=f'/reportes/{report.id}/monitor/',
        level='info',
        category='reportes',
        target_type='reporte',
        target_id=report.id,
        actor=user,
    )

    return JsonResponse({
        'success': True,
        'report_id': report.id,
        'visit_id': service_visit.id,
        'edit_url': f'/reportes/{report.id}/edit/?live=1',
        'monitor_url': f'/reportes/{report.id}/monitor/',
    })


@login_required
def live_monitor(request, pk):
    """Pantalla de monitoreo en tiempo real (Modo Espectador) para el Administrador."""
    user = request.user
    if user.role not in ['admin', 'admin_ventas', 'soporte_tecnico']:
        raise Http404('Monitoreo no disponible para este rol.')
    report = get_object_or_404(
        Report.for_user(user).select_related('vehicle', 'created_by').prefetch_related('photos__user', 'materials', 'visitas'),
        pk=pk
    )
    visit_records = list(report.visitas.all().order_by('fecha', 'hora_inicio', 'id'))
    service_visit = _current_service_visit(report)
    actual_start_visit = (
        service_visit if service_visit and service_visit.hora_inicio_real
        else next((visit for visit in reversed(visit_records) if visit.hora_inicio_real), None)
    )
    actual_end_visit = (
        service_visit if service_visit and service_visit.hora_fin_real
        else next((visit for visit in reversed(visit_records) if visit.hora_fin_real), None)
    )
    return render(request, 'reportes/monitor.html', {
        'report': report,
        'is_admin': user.role in ['admin', 'admin_ventas', 'soporte_tecnico'],
        'actual_start_visit': actual_start_visit,
        'actual_end_visit': actual_end_visit,
        'service_visit': service_visit,
        'signature_version': _report_signature_version(report.firma_cliente),
    })


@login_required
def live_signature(request, pk):
    """Entrega la firma del cliente como imagen al personal con acceso al reporte."""
    report = get_object_or_404(Report.for_user(request.user), pk=pk)
    signature = report.firma_cliente or ''
    match = re.fullmatch(r'data:(image/(?:png|jpeg|webp));base64,(.+)', signature, flags=re.DOTALL)
    if not match:
        raise Http404('Este reporte aún no tiene una firma válida.')

    try:
        image_bytes = base64.b64decode(match.group(2), validate=True)
    except (ValueError, TypeError, binascii.Error) as exc:
        raise Http404('No se pudo leer la firma del cliente.') from exc

    response = HttpResponse(image_bytes, content_type=match.group(1))
    response['Cache-Control'] = 'private, no-store, no-cache, must-revalidate, max-age=0'
    response['Pragma'] = 'no-cache'
    return response


@login_required
def live_feed(request, pk):
    """Devuelve el estado completo y novedades del reporte para actualización en vivo."""
    user = request.user
    report = get_object_or_404(
        Report.for_user(user).select_related('vehicle', 'created_by').prefetch_related('photos__user', 'materials', 'visitas'),
        pk=pk
    )

    photos = [
        {
            'id': p.id,
            'url': f'{default_storage.url(p.path)}?v={p.updated_at.timestamp():.0f}',
            'descripcion': p.descripcion or '',
            'uploaded_by': _photo_uploader_name(p),
            'uploaded_by_id': p.user_id,
            'can_delete': _can_delete_report_photo(user, p),
            'created_at': timezone.localtime(p.created_at).strftime('%H:%M:%S'),
            'timestamp': p.created_at.isoformat(),
        }
        for p in report.photos.filter(descartada=False).order_by('-created_at', '-id')
    ]

    materials = [
        {'id': m.id, 'nombre': m.nombre, 'cantidad': m.cantidad}
        for m in report.materials.all().order_by('id')
    ]

    visit_records = list(report.visitas.all().order_by('id'))
    visitas = [
        {
            'id': v.id,
            'fecha': str(v.fecha) if v.fecha else '',
            'hora_inicio': str(v.hora_inicio)[:5] if v.hora_inicio else '',
            'hora_fin': str(v.hora_fin)[:5] if v.hora_fin else '',
            'personal': v.personal or '',
            'colaboradores_externos': v.colaboradores_externos or '',
            'fecha_real': str(v.fecha_real) if v.fecha_real else '',
            'hora_inicio_real': str(v.hora_inicio_real)[:5] if v.hora_inicio_real else '',
            'hora_fin_real': str(v.hora_fin_real)[:5] if v.hora_fin_real else '',
            'fecha_salida_oficina': str(v.fecha_salida_oficina) if v.fecha_salida_oficina else '',
            'hora_salida_oficina': str(v.hora_salida_oficina)[:5] if v.hora_salida_oficina else '',
            'fecha_regreso_oficina': str(v.fecha_regreso_oficina) if v.fecha_regreso_oficina else '',
            'hora_regreso_oficina': str(v.hora_regreso_oficina)[:5] if v.hora_regreso_oficina else '',
        }
        for v in visit_records
    ]
    service_visit = _current_service_visit(report)
    actual_start_visit = (
        service_visit if service_visit and service_visit.hora_inicio_real
        else next((v for v in reversed(visit_records) if v.hora_inicio_real), None)
    )
    actual_end_visit = (
        service_visit if service_visit and service_visit.hora_fin_real
        else next((v for v in reversed(visit_records) if v.hora_fin_real), None)
    )

    ultima_actividad_str = ''
    segundos_inactivo = None
    if report.ultima_actividad:
        diff = timezone.now() - report.ultima_actividad
        segundos_inactivo = int(diff.total_seconds())
        if segundos_inactivo < 60:
            ultima_actividad_str = f'Hace {segundos_inactivo} seg'
        elif segundos_inactivo < 3600:
            ultima_actividad_str = f'Hace {segundos_inactivo // 60} min'
        else:
            ultima_actividad_str = f'Hace {segundos_inactivo // 3600} h'

    response = JsonResponse({
        'id': report.id,
        'status': report.status,
        'is_en_progreso': report.is_en_progreso,
        'cliente': report.cliente or '',
        'direccion': report.direccion or '',
        'ciudad': report.ciudad or '',
        'tecnicos': report.tecnicos or (report.created_by.name if report.created_by else 'Técnico'),
        'tipo_servicio': report.tipo_servicio or '',
        'cotizacion_numero': report.cotizacion_numero or '',
        'inst_especificacion': report.inst_especificacion or '',
        'inst_descripcion': report.inst_descripcion or '',
        'falla_comun': report.falla_comun or '',
        'falla_otro': report.falla_otro or '',
        'solucion': report.solucion or '',
        'materiales_extras': report.materiales_extras or '',
        'notas': report.notas or '',
        'lat': float(report.lat) if report.lat else None,
        'lng': float(report.lng) if report.lng else None,
        'vehiculo': report.vehicle.nombre if report.vehicle else None,
        'ultima_actividad_str': ultima_actividad_str,
        'segundos_inactivo': segundos_inactivo,
        'updated_at': report.updated_at.isoformat(),
        'photos': photos,
        'photos_count': len(photos),
        'servicio_hora_inicio': (
            service_visit.hora_salida_oficina.strftime('%H:%M')
            if service_visit and service_visit.hora_salida_oficina
            else (report.hora_inicio.strftime('%H:%M') if report.hora_inicio else None)
        ),
        'servicio_hora_fin': (
            service_visit.hora_regreso_oficina.strftime('%H:%M')
            if service_visit and service_visit.hora_regreso_oficina
            else (report.hora_fin.strftime('%H:%M') if report.hora_fin else None)
        ),
        'hora_inicio': actual_start_visit.hora_inicio_real.strftime('%H:%M') if actual_start_visit else None,
        'hora_fin': actual_end_visit.hora_fin_real.strftime('%H:%M') if actual_end_visit else None,
        'fecha': report.fecha.strftime('%d/%m/%Y') if report.fecha else None,
        'materials': materials,
        'visitas': visitas,
        'firma_cliente_presente': bool(report.firma_cliente),
        'firma_cliente_version': _report_signature_version(report.firma_cliente),
        'gps_pings': [
            {
                'lat': float(p.lat),
                'lng': float(p.lng),
                'accuracy': p.accuracy,
                'speed': p.speed,
                'heading': p.heading,
                'time': timezone.localtime(p.created_at).strftime('%H:%M:%S'),
                'timestamp': p.created_at.timestamp(),
            }
            for p in report.gps_pings.all().order_by('created_at')[:500]
        ],
    })
    response['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response['Pragma'] = 'no-cache'
    return response


@login_required
def live_autosave(request, pk):
    """Guarda campos modificados por el técnico en tiempo real (debounced fetch)."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if not _can_edit_report(user, report):
        is_locked = report.esta_bloqueado_para_usuario(user)
        err = 'El reporte se encuentra bloqueado por vencimiento de plazo. Solicita a administración el desbloqueo.' if is_locked else 'Sin permisos para editar este reporte'
        return JsonResponse({'success': False, 'error': err, 'locked': is_locked}, status=403)

    try:
        data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except Exception:
        data = request.POST

    event_id, captured_dt = _extract_offline_metadata(request, data)
    if event_id and ReportOfflineEvent.objects.filter(event_id=event_id).exists():
        existing_event = ReportOfflineEvent.objects.get(event_id=event_id)
        return JsonResponse({
            'success': True,
            'duplicate': True,
            'report_id': report.id,
            'message': 'Cambios ya sincronizados previamente.',
            **(existing_event.result or {}),
        })

    allowed_fields = [
        'cliente', 'direccion', 'cliente_telefono', 'cliente_contacto', 'ciudad',
        'tipo_servicio', 'cotizacion_numero', 'inst_especificacion',
        'inst_descripcion', 'falla_otro', 'solucion', 'materiales_extras',
        'notas', 'validado_por', 'validado_ref', 'firma_cliente'
    ]
    if _can_manage_payment_method(user):
        allowed_fields.append('forma_pago')
    if user.role == 'admin':
        allowed_fields.extend(['tecnicos', 'fecha'])

    for field in allowed_fields:
        if field in data:
            setattr(report, field, data[field] or None)

    if 'falla_comun' in data:
        val = data['falla_comun']
        if isinstance(val, list):
            report.falla_comun = ', '.join(val)
        else:
            try:
                dec = json.loads(val)
                report.falla_comun = ', '.join(dec) if isinstance(dec, list) else str(val)
            except Exception:
                report.falla_comun = str(val) if val else None

    if 'vehicle_id' in data:
        vid = data['vehicle_id']
        try:
            report.vehicle_id = int(vid) if vid else None
        except (ValueError, TypeError):
            pass

    if user.role == 'admin':
        for fch_key in ['fecha', 'visita_fecha', 'visita_fecha[]']:
            if fch_key in data and data[fch_key]:
                val = data[fch_key]
                report.fecha = val[0] if isinstance(val, list) else str(val)
                break

    if user.role in ['tecnico', 'tecnicos']:
        def _as_list(value):
            if value is None:
                return []
            return value if isinstance(value, list) else [value]

        visit_ids = _as_list(data.get('visita_id') or data.get('visita_id[]'))
        actual_dates = _as_list(data.get('visita_fecha_real') or data.get('visita_fecha_real[]'))
        actual_starts = _as_list(data.get('visita_inicio_real') or data.get('visita_inicio_real[]'))
        actual_ends = _as_list(data.get('visita_fin_real') or data.get('visita_fin_real[]'))
        numeric_visit_ids = [visit_id for visit_id in visit_ids if str(visit_id).isdigit()]
        visits_by_id = {
            str(visit.id): visit
            for visit in report.visitas.filter(id__in=numeric_visit_ids)
        }
        for index, visit_id in enumerate(visit_ids):
            actual_date = _date_or_none(actual_dates[index] if index < len(actual_dates) else None)
            actual_start = _time_or_none(actual_starts[index] if index < len(actual_starts) else None)
            actual_end = _time_or_none(actual_ends[index] if index < len(actual_ends) else None)
            visit = visits_by_id.get(str(visit_id)) or _visit_for_actual_times(
                report,
                user,
                visit_id,
                actual_date,
                actual_start,
                actual_end,
            )
            if not visit:
                continue
            if (actual_start or actual_end) and not actual_date:
                actual_date = visit.fecha_real or timezone.localdate()
            visit.fecha_real = actual_date
            visit.hora_inicio_real = actual_start
            visit.hora_fin_real = actual_end
            visit.save(update_fields=['fecha_real', 'hora_inicio_real', 'hora_fin_real', 'updated_at'])

    if 'lat' in data and data['lat']:
        try:
            report.lat = data['lat']
        except Exception:
            pass
    if 'lng' in data and data['lng']:
        try:
            report.lng = data['lng']
        except Exception:
            pass

    if 'photo_descriptions' in data and isinstance(data['photo_descriptions'], dict):
        for pid_str, desc in data['photo_descriptions'].items():
            try:
                pid = int(pid_str)
                ReportPhoto.objects.filter(id=pid, report=report).update(descripcion=(desc or '').strip() or None)
            except (ValueError, TypeError):
                pass

    report.ultima_actividad = timezone.now()
    report.save()

    response_data = {
        'success': True,
        'report_id': report.id,
        'ultima_actividad': timezone.localtime(report.ultima_actividad).strftime('%H:%M:%S'),
        'updated_at': report.updated_at.isoformat(),
    }

    if event_id:
        ReportOfflineEvent.objects.create(
            event_id=event_id,
            report=report,
            user=user,
            event_type='autosave',
            captured_at=captured_dt or timezone.now(),
            result=response_data,
        )

    return JsonResponse(response_data)


@login_required
def live_upload_photo(request, pk):
    """Sube una fotografía de evidencia en vivo y la asocia al reporte al instante."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if not _can_edit_report(user, report):
        is_locked = report.esta_bloqueado_para_usuario(user)
        err = 'El reporte se encuentra bloqueado por vencimiento de plazo. Solicita a administración el desbloqueo.' if is_locked else 'Sin permisos para editar este reporte'
        return JsonResponse({'success': False, 'error': err, 'locked': is_locked}, status=403)

    event_id, captured_dt = _extract_offline_metadata(request)
    if event_id and ReportOfflineEvent.objects.filter(event_id=event_id).exists():
        existing_event = ReportOfflineEvent.objects.get(event_id=event_id)
        return JsonResponse({
            'success': True,
            'duplicate': True,
            'photos': existing_event.result.get('photos', []),
            'photos_count': report.photos.filter(descartada=False).count(),
        })

    fotos = request.FILES.getlist('fotos')
    if not fotos and 'foto' in request.FILES:
        fotos = [request.FILES['foto']]

    if not fotos:
        return JsonResponse({'success': False, 'error': 'No se recibió ninguna imagen'}, status=400)

    descripcion = request.POST.get('descripcion', '').strip() or None
    created_photos = []

    for foto in fotos:
        clean_name = re.sub(r'[^a-zA-Z0-9_.-]', '_', foto.name)
        file_path = default_storage.save(f'reportes/{clean_name}', foto)
        photo_obj = ReportPhoto.objects.create(
            report=report,
            path=file_path,
            descripcion=descripcion,
            user=user,
        )
        created_photos.append({
            'id': photo_obj.id,
            'url': f'{default_storage.url(file_path)}?v={photo_obj.updated_at.timestamp():.0f}',
            'descripcion': photo_obj.descripcion or '',
            'uploaded_by': _photo_uploader_name(photo_obj),
            'uploaded_by_id': photo_obj.user_id,
            'can_delete': _can_delete_report_photo(user, photo_obj),
            'created_at': timezone.localtime(photo_obj.created_at).strftime('%H:%M:%S'),
        })

    report.touch_actividad()

    response_data = {
        'success': True,
        'photos': created_photos,
        'photos_count': report.photos.filter(descartada=False).count(),
    }

    if event_id:
        ReportOfflineEvent.objects.create(
            event_id=event_id,
            report=report,
            user=user,
            event_type='photo',
            captured_at=captured_dt or timezone.now(),
            result=response_data,
        )

    if created_photos:
        notify_users(
            admins_and(report_people(report)),
            title=f'Evidencia fotográfica subida en Reporte #{report.id}',
            body=f'{user.name} subió {len(created_photos)} foto(s) en {report.cliente or "Sin cliente"}.',
            link_url=f'/reportes/{report.id}/monitor/',
            level='info',
            category='reportes',
            target_type='reporte',
            target_id=report.id,
            actor=user,
            exclude_actor=True,
        )

    return JsonResponse(response_data)


@login_required
def live_delete_photo(request, pk, photo_id):
    """Elimina una fotografía del reporte en vivo."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if not _can_edit_report(user, report):
        is_locked = report.esta_bloqueado_para_usuario(user)
        return JsonResponse({'success': False, 'error': 'Sin permisos', 'locked': is_locked}, status=403)

    photo = get_object_or_404(ReportPhoto, pk=photo_id, report=report)
    if not _can_delete_report_photo(user, photo):
        return JsonResponse({
            'success': False,
            'error': 'La fotografía no puede eliminarse porque pertenece a una jornada cerrada o no tienes permisos.',
        }, status=403)
    try:
        if default_storage.exists(photo.path):
            default_storage.delete(photo.path)
    except Exception:
        pass
    photo.delete()

    report.touch_actividad()
    notify_users(
        admins_and(report_people(report)),
        title=f'Foto eliminada en Reporte #{report.id}',
        body=f'{user.name} eliminó una fotografía de evidencia en {report.cliente or "Sin cliente"}.',
        link_url=f'/reportes/{report.id}/edit/',
        level='warning',
        category='reportes',
        target_type='reporte',
        target_id=report.id,
        actor=user,
        exclude_actor=True,
    )
    return JsonResponse({
        'success': True,
        'photos_count': report.photos.filter(descartada=False).count(),
    })


@login_required
def live_sync_materials(request, pk):
    """Sincroniza la lista de materiales utilizados en tiempo real."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if not _can_edit_report(user, report):
        is_locked = report.esta_bloqueado_para_usuario(user)
        return JsonResponse({'success': False, 'error': 'Sin permisos', 'locked': is_locked}, status=403)

    try:
        data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except Exception:
        data = request.POST

    materials_data = data.get('materials')
    if materials_data is None:
        nombres = request.POST.getlist('mat_nombre')
        qtys = request.POST.getlist('mat_qty')
        materials_data = []
        for i, nombre in enumerate(nombres):
            if nombre.strip():
                qty = int(qtys[i]) if i < len(qtys) and qtys[i] else 1
                materials_data.append({'nombre': nombre.strip(), 'cantidad': qty})

    with transaction.atomic():
        report.materials.all().delete()
        new_materials = []
        for item in materials_data:
            nombre = item.get('nombre', '').strip()
            if nombre:
                cantidad = int(item.get('cantidad', 1))
                new_materials.append(
                    ReportMaterial(report=report, nombre=nombre, cantidad=cantidad, user=user)
                )
        if new_materials:
            ReportMaterial.objects.bulk_create(new_materials)

    report.touch_actividad()
    notify_users(
        admins_and(report_people(report)),
        title=f'Materiales actualizados en Reporte #{report.id}',
        body=f'{user.name} actualizó los materiales de {report.cliente or "Sin cliente"} ({len(new_materials)} partidas).',
        link_url=f'/reportes/{report.id}/edit/',
        level='info',
        category='reportes',
        target_type='reporte',
        target_id=report.id,
        actor=user,
        exclude_actor=True,
    )
    return JsonResponse({
        'success': True,
        'materials_count': report.materials.count(),
        'materials': [
            {'id': m.id, 'nombre': m.nombre, 'cantidad': m.cantidad}
            for m in report.materials.all()
        ]
    })


@login_required
def live_sync_visita(request, pk):
    """Sincroniza agenda administrativa o ejecución real, según el rol."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if not _can_edit_report(user, report):
        is_locked = report.esta_bloqueado_para_usuario(user)
        return JsonResponse({'success': False, 'error': 'Sin permisos', 'locked': is_locked}, status=403)
    if user.role not in ['admin', 'tecnico', 'tecnicos']:
        return JsonResponse({'success': False, 'error': 'Sin permisos para modificar visitas'}, status=403)

    try:
        data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except Exception:
        data = request.POST

    visitas_data = data.get('visitas')
    if visitas_data is None:
        ids = _post_list(request, 'visita_id')
        fechas = _post_list(request, 'visita_fecha')
        inicios = _post_list(request, 'visita_inicio')
        fines = _post_list(request, 'visita_fin')
        personal = _post_list(request, 'visita_personal')
        conductores = _post_list(request, 'visita_conductor_id')
        colaboradores = _post_list(request, 'visita_colaboradores_externos')
        fechas_reales = _post_list(request, 'visita_fecha_real')
        inicios_reales = _post_list(request, 'visita_inicio_real')
        fines_reales = _post_list(request, 'visita_fin_real')
        can_assign_personnel = user.role == 'admin'
        visitas_data = []
        source_count = len(fechas) if can_assign_personnel else min(len(ids), max(len(fechas_reales), len(inicios_reales), len(fines_reales)))
        for i in range(source_count):
            visitas_data.append({
                'id': ids[i] if i < len(ids) else None,
                'fecha': fechas[i] if i < len(fechas) else None,
                'hora_inicio': inicios[i] if i < len(inicios) else None,
                'hora_fin': fines[i] if i < len(fines) else None,
                **({'personal': personal[i]} if i < len(personal) else {}),
                'conductor_id': conductores[i] if i < len(conductores) else None,
                **({'colaboradores_externos': colaboradores[i]} if i < len(colaboradores) else {}),
                'fecha_real': fechas_reales[i] if i < len(fechas_reales) else None,
                'hora_inicio_real': inicios_reales[i] if i < len(inicios_reales) else None,
                'hora_fin_real': fines_reales[i] if i < len(fines_reales) else None,
            })

    with transaction.atomic():
        existing_by_id = {str(v.id): v for v in report.visitas.all()}
        if user.role == 'admin':
            for item in visitas_data:
                visit = existing_by_id.get(str(item.get('id')))
                if visit:
                    if visit.estado_documentacion == ReporteVisita.ESTADO_FINALIZADA:
                        continue
                fecha = _date_or_none(item.get('fecha'))
                inicio = _time_or_none(item.get('hora_inicio'))
                fin = _time_or_none(item.get('hora_fin'))
                driver = visit.conductor if visit else None
                if user.role == 'admin' and item.get('conductor_id') is not None:
                    driver = _visit_driver_from_id(item['conductor_id'])
                personal_value = _visit_personal_with_driver(item.get('personal', visit.personal if visit else None), driver)
                if not (fecha and inicio and fin):
                    continue
                if visit:
                    visit.fecha = fecha
                    visit.hora_inicio = inicio
                    visit.hora_fin = fin
                    visit.personal = personal_value
                    visit.conductor = driver
                    if 'colaboradores_externos' in item:
                        visit.colaboradores_externos = item.get('colaboradores_externos') or None
                    visit.save(update_fields=[
                        'fecha', 'hora_inicio', 'hora_fin', 'personal', 'conductor',
                        'colaboradores_externos', 'updated_at'
                    ])
                else:
                    visit = ReporteVisita.objects.create(
                        reporte=report,
                        conductor=driver,
                        fecha=fecha,
                        hora_inicio=inicio,
                        hora_fin=fin,
                        personal=personal_value,
                        colaboradores_externos=item.get('colaboradores_externos') or None,
                    )
            # Live updates are partial. Only the admin form explicitly removes visits.
            if report.status == Report.STATUS_COMPLETADO and _pending_service_visits(report).exists():
                _snapshot_legacy_completed_visit(report, user)
                _clear_report_daily_capture(report)
                report.status = Report.STATUS_ASIGNADO
                report.hora_inicio = None
                report.hora_fin = None
                report.ultima_actividad = timezone.now()
                report.save(update_fields=[
                    'status', 'hora_inicio', 'hora_fin', 'ultima_actividad', 'updated_at'
                ])
        else:
            for item in visitas_data:
                if not any(k in item for k in ('fecha_real', 'hora_inicio_real', 'hora_fin_real')):
                    continue
                actual_date = _date_or_none(item.get('fecha_real'))
                actual_start = _time_or_none(item.get('hora_inicio_real'))
                actual_end = _time_or_none(item.get('hora_fin_real'))
                visit = existing_by_id.get(str(item.get('id'))) or _visit_for_actual_times(
                    report,
                    user,
                    item.get('id'),
                    actual_date,
                    actual_start,
                    actual_end,
                )
                if not visit:
                    continue
                if visit.estado_documentacion == ReporteVisita.ESTADO_FINALIZADA:
                    continue
                if (actual_start or actual_end) and not actual_date:
                    actual_date = visit.fecha_real or timezone.localdate()
                visit.fecha_real = actual_date
                visit.hora_inicio_real = actual_start
                visit.hora_fin_real = actual_end
                visit.save(update_fields=['fecha_real', 'hora_inicio_real', 'hora_fin_real', 'updated_at'])

    report.touch_actividad()
    notify_users(
        admins_and(report_people(report)),
        title=f'Visitas actualizadas en Reporte #{report.id}',
        body=f'{user.name} sincronizó/actualizó la programación de visitas en {report.cliente or "Sin cliente"}.',
        link_url=f'/reportes/{report.id}/edit/',
        level='info',
        category='reportes',
        target_type='reporte',
        target_id=report.id,
        actor=user,
        exclude_actor=True,
    )
    return JsonResponse({
        'success': True,
        'report_status': report.status,
        'visitas': [
            {
                'id': v.id,
                'fecha': str(v.fecha) if v.fecha else '',
                'hora_inicio': str(v.hora_inicio)[:5] if v.hora_inicio else '',
                'hora_fin': str(v.hora_fin)[:5] if v.hora_fin else '',
                'personal': v.personal or '',
                'colaboradores_externos': v.colaboradores_externos or '',
                'fecha_real': str(v.fecha_real) if v.fecha_real else '',
                'hora_inicio_real': str(v.hora_inicio_real)[:5] if v.hora_inicio_real else '',
                'hora_fin_real': str(v.hora_fin_real)[:5] if v.hora_fin_real else '',
            }
            for v in report.visitas.all()
        ]
    })


@login_required
def live_complete(request, pk):
    """Finaliza y cierra el reporte, cambiando el estado a 'completado'."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if not _can_edit_report(user, report):
        is_locked = report.esta_bloqueado_para_usuario(user)
        err = 'El reporte se encuentra bloqueado por vencimiento de plazo.' if is_locked else 'Sin permisos para cerrar este reporte'
        return JsonResponse({'success': False, 'error': err, 'locked': is_locked}, status=403)

    return _complete_authorized_visit(request, report, user)


def _complete_authorized_visit(request, report, user):
    # Internal only: callers must authorize the user and operation first.
    # Mobile caller additionally locks report and validates exact active visit.
    try:
        data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except Exception:
        data = request.POST

    event_id, captured_dt = _extract_offline_metadata(request, data)
    if event_id and ReportOfflineEvent.objects.filter(event_id=event_id).exists():
        existing_event = ReportOfflineEvent.objects.get(event_id=event_id)
        return JsonResponse({
            'success': True,
            'duplicate': True,
            'message': f'Reporte #{report.id} completado exitosamente.',
            'hora_fin': report.hora_fin.strftime('%H:%M') if report.hora_fin else '',
            'redirect_url': f'/reportes/{report.id}/edit/',
            **(existing_event.result or {}),
        })

    now = timezone.now()
    effective_datetime = timezone.localtime(captured_dt or now)
    effective_time = effective_datetime.time().replace(tzinfo=None, microsecond=0)
    service_visit = report.visitas.filter(
        hora_salida_oficina__isnull=False,
        hora_regreso_oficina__isnull=True,
    ).order_by('-fecha_salida_oficina', '-hora_salida_oficina', '-id').first()
    if not service_visit:
        service_visit = report.visitas.filter(
            hora_regreso_oficina__isnull=True,
        ).order_by('-fecha_real', '-hora_inicio_real', '-id').first()
    if not service_visit:
        service_visit = ReporteVisita.objects.create(reporte=report, personal=user.name)
    if not service_visit.hora_salida_oficina:
        service_visit.fecha_salida_oficina = report.fecha or effective_datetime.date()
        service_visit.hora_salida_oficina = report.hora_inicio or effective_time
    service_visit.fecha_regreso_oficina = effective_datetime.date()
    service_visit.hora_regreso_oficina = effective_time
    service_visit.estado_documentacion = ReporteVisita.ESTADO_FINALIZADA
    service_visit.finalizada_at = now
    service_visit.finalizada_por = user
    service_visit.resumen_diario = _build_visit_summary(report, service_visit, user, now)
    service_visit.save(update_fields=[
        'fecha_salida_oficina',
        'hora_salida_oficina',
        'fecha_regreso_oficina',
        'hora_regreso_oficina',
        'estado_documentacion',
        'resumen_diario',
        'finalizada_at',
        'finalizada_por',
        'updated_at',
    ])

    has_pending_visits = _pending_service_visits(report).exclude(pk=service_visit.pk).exists()
    # Evaluate lateness before changing status: esta_vencido is false when completed.
    was_late = report.esta_vencido or report.bloqueado_por_retraso
    report.status = Report.STATUS_ASIGNADO if has_pending_visits else Report.STATUS_COMPLETADO
    if report.status == Report.STATUS_COMPLETADO:
        if was_late:
            report.fue_retrasado = True
    report.hora_fin = effective_time
    report.ultima_actividad = now
    report.save()
    if has_pending_visits:
        _clear_report_daily_capture(report)

    notify_users(
        admins_and(report_people(report) + [user]),
        title=(
            f'Reporte #{report.id} con nueva visita pendiente'
            if has_pending_visits else f'Reporte #{report.id} completado'
        ),
        body=(
            f'{user.name} registró el regreso a oficina; todavía hay visitas pendientes para {report.cliente}.'
            if has_pending_visits else f'{user.name} registró el regreso a oficina para {report.cliente}.'
        ),
        link_url=f'/reportes/{report.id}/edit/',
        level='success',
        category='reportes',
        target_type='reporte',
        target_id=report.id,
        actor=user,
    )

    response_data = {
        'success': True,
        'message': (
            f'Visita concluida. El reporte #{report.id} conserva visitas pendientes.'
            if has_pending_visits else f'Reporte #{report.id} completado exitosamente.'
        ),
        'hora_fin': report.hora_fin.strftime('%H:%M'),
        'status': report.status,
        'has_pending_visits': has_pending_visits,
        'visit_id': service_visit.id,
        'redirect_url': f'/reportes/{report.id}/edit/',
    }

    if event_id:
        ReportOfflineEvent.objects.create(
            event_id=event_id,
            report=report,
            user=user,
            event_type='complete',
            captured_at=captured_dt or now,
            result=response_data,
        )

    return JsonResponse(response_data)



@login_required
def live_gps_ping(request, pk):
    """Recibe y almacena un punto GPS en tiempo real transmitido desde el móvil del técnico."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)

    user = request.user
    report = get_object_or_404(Report.for_user(user), pk=pk)
    if not _can_edit_report(user, report):
        is_locked = report.esta_bloqueado_para_usuario(user)
        return JsonResponse({'success': False, 'error': 'Sin permisos', 'locked': is_locked}, status=403)

    try:
        data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except Exception:
        data = request.POST

    try:
        lat = float(data.get('lat'))
        lng = float(data.get('lng'))
    except (TypeError, ValueError):
        return JsonResponse({'success': False, 'error': 'Coordenadas inválidas'}, status=400)

    accuracy = None
    if data.get('accuracy') is not None:
        try:
            accuracy = float(data.get('accuracy'))
        except (ValueError, TypeError):
            pass

    speed = None
    if data.get('speed') is not None:
        try:
            speed = float(data.get('speed'))
        except (ValueError, TypeError):
            pass

    heading = None
    if data.get('heading') is not None:
        try:
            heading = float(data.get('heading'))
        except (ValueError, TypeError):
            pass

    event_id, captured_dt = _extract_offline_metadata(request, data)
    if event_id and ReportOfflineEvent.objects.filter(event_id=event_id).exists():
        existing_event = ReportOfflineEvent.objects.get(event_id=event_id)
        return JsonResponse({
            'success': True,
            'duplicate': True,
            'message': 'Ping GPS duplicado ya registrado previamente.',
            'total_pings': report.gps_pings.count(),
            **(existing_event.result or {}),
        })

    captured_at = captured_dt or timezone.now()

    # Guardar ping en el historial de ruta
    ping = ReportGPSPing.objects.create(
        report=report,
        user=user,
        lat=lat,
        lng=lng,
        accuracy=accuracy,
        speed=speed,
        heading=heading,
        captured_at=captured_at,
    )

    # Actualizar última posición del reporte
    report.lat = lat
    report.lng = lng
    report.touch_actividad()

    response_data = {
        'success': True,
        'ping_id': ping.id,
        'lat': float(ping.lat),
        'lng': float(ping.lng),
        'total_pings': report.gps_pings.count(),
        'recorded_at': timezone.localtime(ping.created_at).strftime('%H:%M:%S'),
        'captured_at': captured_at.isoformat(),
    }

    if event_id:
        ReportOfflineEvent.objects.create(
            event_id=event_id,
            report=report,
            user=user,
            event_type='gps',
            captured_at=captured_at,
            result=response_data,
        )

    return JsonResponse(response_data)


@login_required
def client_suggestions(request):
    user = request.user
    if not _can_create_report(user):
        return JsonResponse({'success': False, 'error': 'forbidden'}, status=403)

    if request.method == 'POST':
        try:
            payload = json.loads(request.body.decode('utf-8') or '{}')
        except (ValueError, UnicodeDecodeError):
            payload = {}
        field = (payload.get('field') or '').strip()
        query = (payload.get('query') or '').strip()
    elif request.method == 'GET':
        field = (request.GET.get('field') or '').strip()
        query = (request.GET.get('q') or request.GET.get('query') or '').strip()
    else:
        return JsonResponse({'success': False, 'error': 'method_not_allowed'}, status=405)

    if field not in ('cliente', 'direccion') or not (2 <= len(query) <= 1500):
        return JsonResponse({'success': False, 'error': 'invalid_search'}, status=400)

    from mobile_api.client_history import history
    return JsonResponse({'success': True, 'items': history(user, field, query)})
