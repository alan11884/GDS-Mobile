from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse, HttpResponse
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone
from django.conf import settings
from django.core.files.storage import default_storage
from django.utils.text import get_valid_filename, slugify
from dashboard.models import Cliente, Cotizacion, GuiaTecnica, Report, SiteSurvey, SiteSurveyDiagram, SiteSurveyPhoto, SiteSurveyActivity
from dashboard.notifications import admins_and, notify_roles, notify_users, survey_people, users_by_names, users_by_role
from dashboard.document_images import docx_image_stream
from dashboard.nas_backup import sync_site_survey_folder
from accounts.models import CustomUser
from external_api.serializers import site_survey_entrada_payload
import json
import os
import unicodedata
from datetime import datetime
import docx
from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn


def _save_site_material_sheet(survey, uploaded_file):
    if not uploaded_file:
        return False
    safe_name = get_valid_filename(os.path.basename(uploaded_file.name))
    path = default_storage.save(f'site-surveys/material-sheets/survey-{survey.id}-{safe_name}', uploaded_file)
    if survey.materiales_hoja_path and default_storage.exists(survey.materiales_hoja_path):
        default_storage.delete(survey.materiales_hoja_path)
    survey.materiales_hoja_path = path
    survey.materiales_hoja_original_name = uploaded_file.name
    survey.save(update_fields=['materiales_hoja_path', 'materiales_hoja_original_name', 'updated_at'])
    return True


def _save_site_diagrams(survey, files, origen, user):
    saved = 0
    for uploaded_file in files:
        if not uploaded_file:
            continue
        content_type = (uploaded_file.content_type or '').lower()
        extension = os.path.splitext(uploaded_file.name or '')[1].lower()
        is_image = content_type.startswith('image/') and extension in {
            '.jpg', '.jpeg', '.png', '.webp', '.gif', '.bmp', '.tif', '.tiff',
        }
        is_pdf = content_type == 'application/pdf' and extension == '.pdf'
        if not (is_image or is_pdf):
            continue
        safe_name = get_valid_filename(os.path.basename(uploaded_file.name))
        path = default_storage.save(
            f'site-surveys/diagrams/survey-{survey.id}/{origen}/{safe_name}',
            uploaded_file,
        )
        SiteSurveyDiagram.objects.create(
            site_survey=survey,
            origen=origen,
            path=path,
            original_name=uploaded_file.name,
            user=user,
        )
        saved += 1
    return saved


GUIDE_KEYWORDS = {
    'Networking': ['redes', 'networking', 'wifi', 'switch', 'access point', 'ap ', 'vlan'],
    'CCTV': ['cctv', 'videovigilancia', 'camara', 'nvr', 'dvr'],
    'Infraestructura': ['canalizacion', 'conduit', 'charola', 'tuberia', 'infraestructura'],
    'Seguridad': ['control acceso', 'control de acceso', 'biometrico', 'tarjeta', 'chapa'],
    'Cerco': ['cerco', 'cerca electrica', 'cerco electrico', 'energizador', 'perimetral'],
    'CableadoEstructurado': ['cableado estructurado', 'cat6', 'cat 6', 'patch panel', 'nodo'],
    'Energia': ['energia', 'ups', 'tierra fisica', 'respaldo', 'electrico'],
    'Telefonia': ['telefonia', 'voip', 'sip', 'conmutador', 'extension'],
    'Datacenter': ['datacenter', 'data center', 'servidor', 'storage', 'rack'],
    'PlantaExterior': ['planta exterior', 'red publica', 'fibra optica', 'poste', 'subterranea'],
    'Firewalls': ['firewall', 'vpn', 'seguridad de redes', 'filtrado', 'utm'],
    'AlarmaIntrusion': ['alarma', 'intrusion', 'sensor', 'barrera infrarroja', 'perimetral'],
    'Incendios': ['incendio', 'humo', 'temperatura', 'deteccion', 'supresion'],
    'PacienteEnfermera': ['paciente', 'enfermera', 'hospital', 'llamado', 'habitacion'],
    'Radioenlaces': ['radioenlace', 'radio enlace', 'antena', 'linea de vista', 'multipunto'],
    'AmplificadoresCelular': ['senal celular', 'repetidor', 'amplificador', 'cobertura celular'],
    'ControlAccesoVehicular': ['acceso vehicular', 'peatonal', 'barrera', 'torniquete', 'placas'],
    'ControlAsistencia': ['control asistencia', 'asistencia', 'checador', 'biometrico', 'facial'],
}


def _can_create_site_survey(user):
    return user.is_authenticated and user.role in ['admin', 'proyectistas', 'proyectista', 'tecnicos', 'tecnico']


def _can_assign_site_survey_personnel(user):
    return user.is_authenticated and user.role in [
        'admin', 'proyectistas', 'proyectista', 'tecnicos', 'tecnico'
    ]


def _is_project_role(user):
    return user.is_authenticated and user.role in ['proyectistas', 'proyectista']


def _is_project_owner(user, survey):
    if not _is_project_role(user):
        return False
    return user.name in [
        survey.proyectista,
        survey.elaboro_proyectista,
        survey.elaboro_nombre,
    ]


def _can_open_site_survey_editor(user):
    return user.is_authenticated and user.role in ['admin', 'proyectistas', 'proyectista', 'soporte_tecnico']


def _can_update_site_survey_form(user):
    return user.is_authenticated and user.role in ['admin', 'proyectistas', 'proyectista']


def _can_delete_site_survey(user):
    return user.is_authenticated and user.role == 'admin'


def _can_send_site_survey_to_review(user, survey):
    return user.is_authenticated and (user.role == 'admin' or _is_project_owner(user, survey))


def _can_mark_site_survey_apto(user, survey):
    return user.is_authenticated and (user.role == 'admin' or _is_project_owner(user, survey))


def _split_suggestion_lines(text, limit=12):
    if not text:
        return []
    lines = []
    for raw in text.replace('\r', '\n').split('\n'):
        line = raw.strip().lstrip('-•* ').strip()
        if not line or line.startswith('---') or line.endswith('---'):
            continue
        if line not in lines:
            lines.append(line)
        if len(lines) >= limit:
            break
    return lines


def _survey_matches_keywords(survey, keywords):
    haystack = ' '.join([
        survey.area or '',
        survey.titulo_proyecto or '',
        survey.descripcion or '',
        survey.materiales_sugeridos or '',
        survey.servicios_propuestos or '',
    ])
    normalized = unicodedata.normalize('NFKD', haystack.lower())
    haystack = ''.join(char for char in normalized if not unicodedata.combining(char))
    return any(keyword.lower() in haystack for keyword in keywords)


def _technical_guide_keywords(category):
    guide = GuiaTecnica.objects.filter(
        Q(key=category) | Q(nombre__iexact=category),
        is_active=True,
    ).first()
    if guide:
        return guide.keyword_list()
    return GUIDE_KEYWORDS.get(category, [])


def _technical_guide_payload(guide):
    return {
        'id': guide.id,
        'key': guide.key,
        'nombre': guide.nombre,
        'icon': guide.icon or 'wrench',
        'is_custom': guide.created_by_id is not None,
    }


def _clean_customer_value(value):
    value = (value or '').strip()
    return value or None


def _sync_cliente_from_site_payload(payload, cliente_id=None):
    nombre = _clean_customer_value(payload.get('cliente_nombre'))
    if not nombre:
        return None

    cliente = None
    if cliente_id:
        cliente = Cliente.objects.filter(pk=cliente_id).first()

    if not cliente:
        cliente = Cliente.objects.filter(nombre__iexact=nombre).order_by('-updated_at', '-id').first()

    if not cliente:
        cliente = Cliente(nombre=nombre)

    changed = cliente.pk is None
    fields = {
        'nombre': nombre,
        'direccion': _clean_customer_value(payload.get('cliente_direccion')),
        'telefono': _clean_customer_value(payload.get('cliente_telefono')),
        'contacto': _clean_customer_value(payload.get('cliente_contacto')),
        'ciudad': _clean_customer_value(payload.get('ciudad')),
    }

    for field, value in fields.items():
        if value and getattr(cliente, field) != value:
            setattr(cliente, field, value)
            changed = True

    if changed:
        cliente.save()
    return cliente


@login_required
def index(request):
    user = request.user
    # El proyectista tiene toda esta info en su dashboard principal
    if user.role in ['proyectistas', 'proyectista']:
        return redirect('dashboard')
    surveys = (
        SiteSurvey.for_user(user)
        .filter(parent_survey__isnull=True)
        .prefetch_related('cotizaciones', 'opciones_hijas__cotizaciones')
        .order_by('-created_at')
    )
    return render(request, 'site_survey/index.html', {
        'surveys': surveys,
        'surveys_count': surveys.count(),
    })


@login_required
def create(request):
    if not _can_create_site_survey(request.user):
        messages.warning(request, 'Tu rol no permite crear Site Surveys. Puedes consultar los levantamientos asignados.')
        return redirect('dashboard')
    proyectistas = CustomUser.objects.order_by('name')
    return render(request, 'site_survey/create.html', {
        'proyectistas': proyectistas,
        'today': timezone.localdate(),
    })


def _survey_tracking_progress(survey, cotizaciones_count, reports_count):
    status_base = {
        SiteSurvey.STATUS_BORRADOR: 24,
        SiteSurvey.STATUS_REVISION: 46,
        SiteSurvey.STATUS_RECHAZADO: 38,
        SiteSurvey.STATUS_VALIDADO: 70,
        SiteSurvey.STATUS_APTO: 82,
    }.get(survey.status, 20)
    if cotizaciones_count:
        status_base = max(status_base, 92)
    if reports_count:
        status_base = max(status_base, 100)
    return min(status_base, 100)


@login_required
def seguimiento(request, pk):
    user = request.user
    survey = get_object_or_404(
        SiteSurvey.for_user(user).prefetch_related('photos', 'cotizaciones'),
        pk=pk,
    )
    cotizaciones_qs = Cotizacion.objects.filter(site_survey=survey).order_by('-created_at')
    cotizacion_disponible = cotizaciones_qs.exclude(archivo_path__isnull=True).exclude(archivo_path='').first()
    report_filters = Q(site_survey=survey) | Q(cotizacion_numero__icontains=f'#{survey.id}') | Q(cotizacion_numero__iexact=str(survey.id))
    if survey.cliente_nombre:
        report_filters |= Q(cliente__iexact=survey.cliente_nombre)
    if survey.cliente_direccion:
        report_filters |= Q(direccion__icontains=survey.cliente_direccion[:80])
    reports_qs = Report.for_user(user).filter(report_filters).order_by('-created_at')

    cotizaciones_count = cotizaciones_qs.count()
    reports_count = reports_qs.count()
    support_required = survey.support_review_required()
    support_done = support_required and survey.soporte_materiales_status == SiteSurvey.SUPPORT_STATUS_VALIDADO
    support_reviewer_name = (
        survey.soporte_materiales_changed_by.name
        if survey.soporte_materiales_status == SiteSurvey.SUPPORT_STATUS_VALIDADO and survey.soporte_materiales_changed_by
        else None
    )
    support_last_reviewer_name = survey.soporte_materiales_changed_by.name if survey.soporte_materiales_changed_by else None
    if support_required:
        support_state_map = {
            SiteSurvey.SUPPORT_STATUS_VALIDADO: {
                'state': 'done',
                'description': f'Equipos y materiales aprobados por {support_reviewer_name}.' if support_reviewer_name else 'Equipos y materiales aprobados.',
                'chip': 'Validada',
                'icon': 'check-circle-2',
            },
            SiteSurvey.SUPPORT_STATUS_REVISION: {
                'state': 'progress',
                'description': 'Soporte tecnico esta revisando los equipos propuestos.',
                'chip': 'En revision',
                'icon': 'scan-search',
            },
            SiteSurvey.SUPPORT_STATUS_CAMBIOS: {
                'state': 'changes',
                'description': f'{support_last_reviewer_name} solicito ajustes en equipos o materiales.' if support_last_reviewer_name else 'Soporte solicito ajustes en equipos o materiales.',
                'chip': 'Cambios',
                'icon': 'message-square-warning',
            },
            SiteSurvey.SUPPORT_STATUS_PENDIENTE: {
                'state': 'pending',
                'description': 'Pendiente de validacion tecnica de equipos.',
                'chip': 'Pendiente',
                'icon': 'circle-dashed',
            },
        }
        support_item = support_state_map.get(survey.soporte_materiales_status, support_state_map[SiteSurvey.SUPPORT_STATUS_PENDIENTE])
    else:
        support_item = {
            'state': 'neutral',
            'description': 'Se activara cuando existan equipos o materiales por revisar.',
            'chip': 'No requerida',
            'icon': 'circle-dashed',
        }

    admin_done = survey.status in [SiteSurvey.STATUS_VALIDADO, SiteSurvey.STATUS_APTO]
    validation_items = [
        {
            'label': 'Revision del administrador',
            'done': admin_done,
            'counts': True,
            'state': 'done' if admin_done else 'pending',
            'description': 'Validacion administrativa completada.' if admin_done else 'Pendiente de revision administrativa.',
            'chip': 'Listo' if admin_done else 'Pendiente',
            'icon': 'check-circle-2' if admin_done else 'circle-dashed',
        },
        {
            'label': 'Validacion de equipos',
            'done': support_done,
            'counts': support_required,
            **support_item,
        },
    ]
    completed_validations = sum(1 for item in validation_items if item['done'] and item.get('counts', True))
    validation_required_total = sum(1 for item in validation_items if item.get('counts', True))
    validation_summary_label = f'{completed_validations} de {validation_required_total} revisiones requeridas'

    sibling_options = list(survey.get_sibling_options().prefetch_related('cotizaciones'))
    next_option = survey.next_available_option()
    can_create_variant = _can_create_site_survey(user) and (_is_project_role(user) or user.role == 'admin') and bool(next_option)

    context = {
        'survey': survey,
        'sibling_options': sibling_options,
        'next_option': next_option,
        'can_create_variant': can_create_variant,
        'cotizaciones_count': cotizaciones_count,
        'latest_cotizacion': cotizacion_disponible,
        'reports_count': reports_count,
        'latest_report': reports_qs.first(),
        'progress': _survey_tracking_progress(survey, cotizaciones_count, reports_count),
        'elements_done': 1 + sum(1 for item in validation_items if item['done']) + int(cotizaciones_count > 0) + int(reports_count > 0),
        'elements_total': 1 + len(validation_items) + 2,
        'validation_items': validation_items,
        'completed_validations': completed_validations,
        'validation_required_total': validation_required_total,
        'validation_summary_label': validation_summary_label,
        'support_reviewer_name': support_reviewer_name,
        'support_last_reviewer_name': support_last_reviewer_name,
    }
    return render(request, 'site_survey/seguimiento.html', context)


@login_required
def knowledge_suggestions(request):
    category = (request.GET.get('category') or '').strip()
    keywords = _technical_guide_keywords(category)
    if not keywords:
        return JsonResponse({
            'success': False,
            'message': 'Categoria no soportada.',
            'data': {'matches': [], 'materials': [], 'services': []},
        }, status=400)

    qs = SiteSurvey.objects.filter(
        status__in=[SiteSurvey.STATUS_VALIDADO, SiteSurvey.STATUS_APTO]
    ).order_by('-updated_at', '-id')[:80]

    matches = []
    materials = []
    services = []

    for survey in qs:
        if not _survey_matches_keywords(survey, keywords):
            continue

        survey_materials = _split_suggestion_lines(survey.materiales_sugeridos, limit=8)
        survey_services = _split_suggestion_lines(survey.servicios_propuestos, limit=8)

        for item in survey_materials:
            if item not in materials:
                materials.append(item)
        for item in survey_services:
            if item not in services:
                services.append(item)

        matches.append({
            'id': survey.id,
            'title': survey.titulo_proyecto or survey.cliente_nombre or f'Site Survey #{survey.id}',
            'client': survey.cliente_nombre,
            'area': survey.area,
            'date': survey.fecha.isoformat() if survey.fecha else None,
            'status': survey.status_label(),
            'materials': survey_materials[:5],
            'services': survey_services[:5],
        })

        if len(matches) >= 8:
            break

    return JsonResponse({
        'success': True,
        'data': {
            'category': category,
            'matches_count': len(matches),
            'matches': matches,
            'materials': materials[:16],
            'services': services[:16],
        }
    })


@login_required
def technical_guides(request):
    if request.method == 'GET':
        guides = GuiaTecnica.objects.filter(is_active=True).order_by('created_at', 'nombre')
        return JsonResponse({
            'success': True,
            'data': [_technical_guide_payload(guide) for guide in guides],
        })

    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Metodo no permitido.'}, status=405)

    if not _can_create_site_survey(request.user):
        return JsonResponse({'success': False, 'message': 'Tu rol no permite crear guias tecnicas.'}, status=403)

    try:
        payload = json.loads(request.body.decode('utf-8') or '{}')
    except (json.JSONDecodeError, UnicodeDecodeError):
        payload = request.POST

    nombre = (payload.get('nombre') or payload.get('name') or '').strip()
    if len(nombre) < 3:
        return JsonResponse({'success': False, 'message': 'Escribe un nombre de servicio de al menos 3 caracteres.'}, status=400)
    if len(nombre) > 80:
        return JsonResponse({'success': False, 'message': 'El nombre de la guia es demasiado largo.'}, status=400)

    existing = GuiaTecnica.objects.filter(nombre__iexact=nombre).first()
    if existing:
        if not existing.is_active:
            existing.is_active = True
            existing.save(update_fields=['is_active', 'updated_at'])
        return JsonResponse({
            'success': True,
            'created': False,
            'message': 'La guia ya existia y se agrego a la lista.',
            'data': _technical_guide_payload(existing),
        })

    base_key = slugify(nombre) or 'guia-tecnica'
    key = base_key
    index = 2
    while GuiaTecnica.objects.filter(key=key).exists():
        key = f'{base_key}-{index}'
        index += 1

    guide = GuiaTecnica.objects.create(
        key=key,
        nombre=nombre,
        icon='wrench',
        keywords=nombre,
        created_by=request.user,
    )

    return JsonResponse({
        'success': True,
        'created': True,
        'message': 'Guia tecnica agregada.',
        'data': _technical_guide_payload(guide),
    }, status=201)


@login_required
def client_suggestions(request):
    term = (request.GET.get('q') or '').strip()
    if len(term) < 2:
        return JsonResponse({'success': True, 'data': []})

    from mobile_api.client_history import history
    clientes = Cliente.objects.filter(
        Q(nombre__icontains=term) |
        Q(contacto__icontains=term) |
        Q(ciudad__icontains=term) |
        Q(direccion__icontains=term)
    ).order_by('nombre')[:8]

    data = []
    seen = set()
    for cliente in clientes:
        key = (
            ' '.join((cliente.nombre or '').casefold().split()),
            ' '.join((cliente.direccion or '').casefold().split()),
            ' '.join((cliente.ciudad or '').casefold().split()),
        )
        seen.add(key)
        data.append({
            'id': cliente.id,
            'nombre': cliente.nombre,
            'direccion': cliente.direccion or '',
            'telefono': cliente.telefono or '',
            'contacto': cliente.contacto or '',
            'ciudad': cliente.ciudad or '',
            'lat': '',
            'lng': '',
            'surveys_count': cliente.site_surveys.count(),
            'updated_at': cliente.updated_at.strftime('%d/%m/%Y') if cliente.updated_at else '',
        })

    for row in history(request.user, 'cliente', term):
        name = row.get('cliente') or ''
        addr = row.get('direccion') or ''
        city = row.get('ciudad') or ''
        key = (
            ' '.join(name.casefold().split()),
            ' '.join(addr.casefold().split()),
            ' '.join(city.casefold().split()),
        )
        if not name or key in seen:
            continue
        seen.add(key)
        data.append({
            'id': '',
            'nombre': name,
            'direccion': addr,
            'telefono': row.get('cliente_telefono') or '',
            'contacto': row.get('cliente_contacto') or '',
            'ciudad': city,
            'lat': row.get('lat') or '',
            'lng': row.get('lng') or '',
            'surveys_count': 0,
            'updated_at': '',
        })
        if len(data) >= 10:
            break

    return JsonResponse({'success': True, 'data': data})


@login_required
def store(request):
    if request.method != 'POST':
        return redirect('site_survey.create')

    user = request.user
    if not _can_create_site_survey(user):
        messages.warning(request, 'Tu rol no permite crear Site Surveys. Puedes consultar los levantamientos asignados.')
        return redirect('dashboard')

    try:
        with transaction.atomic():
            is_admin = user.role == 'admin'
            can_assign_personnel = _can_assign_site_survey_personnel(user)
            data = {
                'titulo_proyecto': request.POST.get('titulo_proyecto') or None,
                'fecha': request.POST.get('fecha') or None,
                'hora_inicio': request.POST.get('hora_inicio') or None,
                'hora_fin': request.POST.get('hora_fin') or None,
                'cliente_nombre': request.POST.get('cliente_nombre') or None,
                'cliente_direccion': request.POST.get('cliente_direccion') or None,
                'cliente_telefono': request.POST.get('cliente_telefono') or None,
                'cliente_contacto': request.POST.get('cliente_contacto') or None,
                'lat': request.POST.get('lat') or None,
                'lng': request.POST.get('lng') or None,
                'ciudad': request.POST.get('ciudad') or None,
                'proyectista': (
                    (request.POST.get('proyectista') or (None if is_admin else user.name))
                    if can_assign_personnel else user.name
                ),
                'tecnico_nombre': (request.POST.get('tecnico_nombre') or None) if can_assign_personnel else None,
                'cotizador_nombre': (request.POST.get('cotizador_nombre') or None) if is_admin else None,
                'asistentes_levantamiento': request.POST.get('asistentes_levantamiento') or None,
                'personal_ejecucion': request.POST.get('personal_ejecucion') or None,
                'descripcion': request.POST.get('descripcion') or None,
                'materiales_sugeridos': request.POST.get('materiales_sugeridos') or None,
                'servicios_propuestos': request.POST.get('servicios_propuestos') or None,
                'elaboro_proyectista': request.POST.get('elaboro_proyectista') or None,
                'elaboro_nombre': request.POST.get('elaboro_nombre') or None,
            }
            if is_admin:
                data['cotizador_asignado'] = CustomUser.objects.filter(
                    role='cotizadores',
                    name=data['cotizador_nombre'],
                    is_active=True,
                ).first()

            data['cliente_ref'] = _sync_cliente_from_site_payload(data, request.POST.get('cliente_id'))
            survey = SiteSurvey.objects.create(**data)
            SiteSurveyActivity.objects.create(site_survey=survey, user=user, event='created')
            if _save_site_material_sheet(survey, request.FILES.get('materiales_hoja')):
                SiteSurveyActivity.objects.create(
                    site_survey=survey,
                    user=user,
                    event='updated',
                    field='materiales_hoja_path',
                )
            diagrams_saved = (
                _save_site_diagrams(survey, request.FILES.getlist('diagramas_gds'), SiteSurveyDiagram.ORIGEN_GDS, user)
                + _save_site_diagrams(survey, request.FILES.getlist('diagramas_cliente'), SiteSurveyDiagram.ORIGEN_CLIENTE, user)
            )
            if diagrams_saved:
                SiteSurveyActivity.objects.create(
                    site_survey=survey,
                    user=user,
                    event='updated',
                    field='planos_diagramas',
                )

            # Save photos
            fotos = request.FILES.getlist('fotos')
            foto_descs = request.POST.getlist('foto_descripcion') or request.POST.getlist('foto_descripcion[]')
            foto_includes = request.POST.getlist('foto_incluir_documento')
            foto_discarded = request.POST.getlist('foto_descartada')
            for i, foto in enumerate(fotos):
                desc = foto_descs[i] if i < len(foto_descs) else None
                include_doc = (foto_includes[i] if i < len(foto_includes) else '1') == '1'
                discarded = (foto_discarded[i] if i < len(foto_discarded) else '0') == '1'
                from django.core.files.storage import default_storage
                path = default_storage.save(f'site-surveys/{foto.name}', foto)
                SiteSurveyPhoto.objects.create(
                    site_survey=survey,
                    path=path,
                    descripcion=desc,
                    categoria=None,
                    incluir_documento=include_doc,
                    descartada=discarded,
                    user=user,
                )

        # Notificar al cotizador asignado si se seleccionó uno en la creación
        cotizadores_asignados = users_by_names(survey.cotizador_nombre) if survey.cotizador_nombre else []
        if cotizadores_asignados:
            cotizador_link = (
                f'/cotizaciones/create/?site_survey_id={survey.id}'
                if survey.status == SiteSurvey.STATUS_APTO
                else f'/site-survey/{survey.id}/seguimiento/'
            )
            notify_users(
                cotizadores_asignados,
                title='Se te asignó un Site Survey para cotizar',
                body=(
                    f'El Site Survey #{survey.id} — '
                    f'{survey.titulo_proyecto or survey.cliente_nombre or "Sin título"} '
                    f'fue asignado a ti para cotización por {user.name}.'
                ),
                link_url=cotizador_link,
                level='success',
                category='site_survey',
                target_type='site_survey',
                target_id=survey.id,
                actor=user,
                exclude_actor=True,
            )

        recipients = admins_and(survey_people(survey))
        if cotizadores_asignados:
            cot_pks = {c.pk for c in cotizadores_asignados}
            recipients = [r for r in recipients if r.pk not in cot_pks]

        notify_users(
            recipients,
            title=f'Nuevo Site Survey #{survey.id}',
            body=f'{survey.cliente_nombre or "Sin cliente"} fue creado por {user.name}.',
            link_url=f'/site-survey/{survey.id}/edit/',
            level='info',
            category='site_survey',
            target_type='site_survey',
            target_id=survey.id,
            actor=user,
            exclude_actor=True,
        )
        sync_site_survey_folder(survey)
        messages.success(request, 'Site Survey guardado con éxito.')
        return redirect('site_survey.create')

    except Exception as e:
        messages.error(request, f'Error al guardar el survey: {e}')
        return redirect('site_survey.create')


@login_required
def create_variant(request, pk):
    user = request.user
    if not _can_create_site_survey(user):
        messages.warning(request, 'Tu rol no permite crear opciones de Site Survey.')
        return redirect('dashboard')

    base_survey = SiteSurvey.for_user(user).prefetch_related('photos', 'diagrams').filter(pk=pk).first()
    if not base_survey:
        messages.warning(request, 'Ese Site Survey no está disponible para tu usuario.')
        return redirect('dashboard')

    root = base_survey.get_root_survey()
    next_opt = root.next_available_option()
    if not next_opt:
        messages.warning(request, 'El levantamiento ya cuenta con todas las opciones disponibles (A, B y C).')
        return redirect('site_survey.edit', pk=base_survey.id)

    try:
        with transaction.atomic():
            new_survey = SiteSurvey.objects.create(
                parent_survey=root,
                opcion=next_opt,
                titulo_proyecto=root.titulo_proyecto,
                fecha=root.fecha,
                hora_inicio=root.hora_inicio,
                hora_fin=root.hora_fin,
                cliente_nombre=root.cliente_nombre,
                cliente_direccion=root.cliente_direccion,
                cliente_telefono=root.cliente_telefono,
                cliente_contacto=root.cliente_contacto,
                cliente_ref=root.cliente_ref,
                lat=root.lat,
                lng=root.lng,
                ciudad=root.ciudad,
                proyectista=root.proyectista,
                tecnico_nombre=root.tecnico_nombre,
                cotizador_nombre=root.cotizador_nombre,
                asistentes_levantamiento=root.asistentes_levantamiento,
                personal_ejecucion=root.personal_ejecucion,
                descripcion=root.descripcion,
                elaboro_proyectista=root.elaboro_proyectista,
                elaboro_nombre=root.elaboro_nombre,
                materiales_sugeridos=base_survey.materiales_sugeridos,
                servicios_propuestos=base_survey.servicios_propuestos,
                status=SiteSurvey.STATUS_BORRADOR,
            )

            # Replicar fotos compartidas
            for photo in root.photos.all():
                SiteSurveyPhoto.objects.create(
                    site_survey=new_survey,
                    path=photo.path,
                    categoria=photo.categoria,
                    descripcion=photo.descripcion,
                    incluir_documento=photo.incluir_documento,
                    descartada=photo.descartada,
                    user=user,
                )

            # Replicar diagramas compartidos
            for diag in root.diagrams.all():
                SiteSurveyDiagram.objects.create(
                    site_survey=new_survey,
                    origen=diag.origen,
                    path=diag.path,
                    original_name=diag.original_name,
                    descripcion=diag.descripcion,
                    user=user,
                )

            SiteSurveyActivity.objects.create(
                site_survey=new_survey,
                user=user,
                event='created',
                field=f'opcion_{next_opt}',
            )

            SiteSurveyActivity.objects.create(
                site_survey=root,
                user=user,
                event='updated',
                field=f'creada_opcion_{next_opt}',
            )

        notify_users(
            admins_and(survey_people(new_survey)),
            title=f'Nueva opción {next_opt} en Site Survey #{new_survey.id}',
            body=(
                f'{user.name} creó la Opción {next_opt} a partir de '
                f'{base_survey.titulo_proyecto or base_survey.cliente_nombre or f"Survey #{base_survey.id}"}.'
            ),
            link_url=f'/site-survey/{new_survey.id}/edit/',
            level='info',
            category='site_survey',
            target_type='site_survey',
            target_id=new_survey.id,
            actor=user,
            exclude_actor=True,
        )

        messages.success(
            request,
            f'Se creó exitosamente la Opción {next_opt} del levantamiento. Puedes ajustar los materiales sugeridos y especificaciones para esta opción.'
        )
        return redirect('site_survey.edit', pk=new_survey.id)

    except Exception as e:
        messages.error(request, f'Error al generar la Opción {next_opt}: {e}')
        return redirect('site_survey.edit', pk=base_survey.id)


@login_required
def edit(request, pk):
    user = request.user
    if not _can_open_site_survey_editor(user):
        messages.warning(request, 'Tu rol no permite editar Site Surveys.')
        return redirect('dashboard')

    survey = SiteSurvey.for_user(user).prefetch_related('photos', 'diagrams').filter(pk=pk).first()
    if not survey:
        if SiteSurvey.objects.filter(pk=pk).exists():
            messages.warning(request, 'Ese Site Survey no esta disponible para tu usuario.')
        else:
            messages.warning(request, 'Ese Site Survey ya no existe o fue eliminado.')
        return redirect('site_survey.index')
    proyectistas = CustomUser.objects.order_by('name')
    sibling_options = list(survey.get_sibling_options().prefetch_related('cotizaciones'))
    next_option = survey.next_available_option()
    can_create_variant = _can_create_site_survey(user) and (_is_project_role(user) or user.role == 'admin') and bool(next_option)

    return render(request, 'site_survey/edit.html', {
        'survey': survey,
        'proyectistas': proyectistas,
        'sibling_options': sibling_options,
        'next_option': next_option,
        'can_create_variant': can_create_variant,
    })


@login_required
def update(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    user = request.user
    if not _can_update_site_survey_form(user):
        messages.error(request, 'Tu rol no permite guardar cambios en Site Surveys.')
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey.for_user(user), pk=pk)

    if user.role != 'admin' and not survey.is_editable():
        messages.error(request, f'El survey está en estado "{survey.status_label()}" y no puede editarse.')
        return redirect('dashboard')

    try:
        with transaction.atomic():
            old_materiales_sugeridos = survey.materiales_sugeridos or ''
            old_cotizador_nombre = survey.cotizador_nombre or ''
            fields_to_track = [
                'titulo_proyecto', 'fecha', 'hora_inicio', 'hora_fin', 
                'cliente_nombre', 'cliente_direccion', 'cliente_telefono', 'cliente_contacto',
                'lat', 'lng', 'ciudad',
                'asistentes_levantamiento', 'personal_ejecucion',
                'descripcion', 'materiales_sugeridos', 'servicios_propuestos',
                'elaboro_proyectista', 'elaboro_nombre'
            ]
            if user.role == 'admin':
                fields_to_track.extend(['proyectista', 'tecnico_nombre', 'cotizador_nombre'])
            for f in fields_to_track:
                old_val = getattr(survey, f)
                new_val = request.POST.get(f) or None
                old_str = str(old_val) if old_val is not None else ""
                new_str = str(new_val) if new_val is not None else ""
                if f in ['lat', 'lng']:
                    try:
                        old_str = f"{float(old_val):.6f}" if old_val is not None else ""
                        new_str = f"{float(new_val):.6f}" if new_val is not None else ""
                    except:
                        pass
                if old_str != new_str:
                    SiteSurveyActivity.objects.create(
                        site_survey=survey,
                        user=user,
                        event='updated',
                        field=f
                    )

            survey.titulo_proyecto = request.POST.get('titulo_proyecto') or None
            survey.fecha = request.POST.get('fecha') or None
            survey.hora_inicio = request.POST.get('hora_inicio') or None
            survey.hora_fin = request.POST.get('hora_fin') or None
            survey.cliente_nombre = request.POST.get('cliente_nombre') or None
            survey.cliente_direccion = request.POST.get('cliente_direccion') or None
            survey.cliente_telefono = request.POST.get('cliente_telefono') or None
            survey.cliente_contacto = request.POST.get('cliente_contacto') or None
            survey.lat = request.POST.get('lat') or None
            survey.lng = request.POST.get('lng') or None
            survey.ciudad = request.POST.get('ciudad') or None
            survey.cliente_ref = _sync_cliente_from_site_payload({
                'cliente_nombre': survey.cliente_nombre,
                'cliente_direccion': survey.cliente_direccion,
                'cliente_telefono': survey.cliente_telefono,
                'cliente_contacto': survey.cliente_contacto,
                'ciudad': survey.ciudad,
            }, request.POST.get('cliente_id'))
            if _can_assign_site_survey_personnel(user):
                survey.proyectista = request.POST.get('proyectista') or None
                survey.tecnico_nombre = request.POST.get('tecnico_nombre') or None
            if user.role == 'admin':
                survey.cotizador_nombre = request.POST.get('cotizador_nombre') or None
                survey.cotizador_asignado = CustomUser.objects.filter(
                    role='cotizadores',
                    name=survey.cotizador_nombre,
                    is_active=True,
                ).first()
            survey.asistentes_levantamiento = request.POST.get('asistentes_levantamiento') or None
            survey.personal_ejecucion = request.POST.get('personal_ejecucion') or None
            survey.descripcion = request.POST.get('descripcion') or None
            survey.materiales_sugeridos = request.POST.get('materiales_sugeridos') or None
            survey.servicios_propuestos = request.POST.get('servicios_propuestos') or None
            if (
                old_materiales_sugeridos.strip() != (survey.materiales_sugeridos or '').strip()
                and (survey.materiales_sugeridos or '').strip()
            ):
                survey.soporte_materiales_status = SiteSurvey.SUPPORT_STATUS_PENDIENTE
                survey.soporte_materiales_notas = None
                survey.soporte_materiales_updated_at = None
                survey.soporte_materiales_changed_by = None
            survey.elaboro_proyectista = request.POST.get('elaboro_proyectista') or None
            survey.elaboro_nombre = request.POST.get('elaboro_nombre') or None
            survey.save()

            if _save_site_material_sheet(survey, request.FILES.get('materiales_hoja')):
                SiteSurveyActivity.objects.create(
                    site_survey=survey,
                    user=user,
                    event='updated',
                    field='materiales_hoja_path',
                )

            deleted_diagram_ids = request.POST.getlist('deleted_diagrams')
            if deleted_diagram_ids:
                for diagram in SiteSurveyDiagram.objects.filter(pk__in=deleted_diagram_ids, site_survey=survey):
                    if diagram.path and default_storage.exists(diagram.path):
                        default_storage.delete(diagram.path)
                    diagram.delete()
                SiteSurveyActivity.objects.create(
                    site_survey=survey,
                    user=user,
                    event='updated',
                    field='planos_diagramas',
                )

            diagrams_saved = (
                _save_site_diagrams(survey, request.FILES.getlist('diagramas_gds'), SiteSurveyDiagram.ORIGEN_GDS, user)
                + _save_site_diagrams(survey, request.FILES.getlist('diagramas_cliente'), SiteSurveyDiagram.ORIGEN_CLIENTE, user)
            )
            if diagrams_saved:
                SiteSurveyActivity.objects.create(
                    site_survey=survey,
                    user=user,
                    event='updated',
                    field='planos_diagramas',
                )

            # Delete marked photos
            for photo_id in request.POST.getlist('deleted_photos'):
                try:
                    SiteSurveyPhoto.objects.filter(pk=photo_id, site_survey=survey).update(
                        descartada=True,
                        incluir_documento=False,
                    )
                except SiteSurveyPhoto.DoesNotExist:
                    pass

            # Update existing photo presentation state
            for key, val in request.POST.items():
                if key.startswith('existing_foto_descripcion['):
                    try:
                        photo_id = int(key.split('[')[1].split(']')[0])
                        SiteSurveyPhoto.objects.filter(pk=photo_id, site_survey=survey).update(descripcion=val)
                    except (ValueError, IndexError):
                        pass
                if key.startswith('existing_foto_incluir_documento['):
                    try:
                        photo_id = int(key.split('[')[1].split(']')[0])
                        SiteSurveyPhoto.objects.filter(pk=photo_id, site_survey=survey).update(incluir_documento=(val == '1'))
                    except (ValueError, IndexError):
                        pass
                if key.startswith('existing_foto_descartada['):
                    try:
                        photo_id = int(key.split('[')[1].split(']')[0])
                        is_discarded = val == '1'
                        SiteSurveyPhoto.objects.filter(pk=photo_id, site_survey=survey).update(
                            descartada=is_discarded,
                            incluir_documento=False if is_discarded else F('incluir_documento'),
                        )
                    except (ValueError, IndexError):
                        pass

            # Save new photos
            fotos = request.FILES.getlist('fotos')
            foto_descs = request.POST.getlist('foto_descripcion') or request.POST.getlist('foto_descripcion[]')
            foto_includes = request.POST.getlist('foto_incluir_documento')
            foto_discarded = request.POST.getlist('foto_descartada')
            for i, foto in enumerate(fotos):
                desc = foto_descs[i] if i < len(foto_descs) else None
                include_doc = (foto_includes[i] if i < len(foto_includes) else '1') == '1'
                discarded = (foto_discarded[i] if i < len(foto_discarded) else '0') == '1'
                from django.core.files.storage import default_storage
                path = default_storage.save(f'site-surveys/{foto.name}', foto)
                SiteSurveyPhoto.objects.create(
                    site_survey=survey,
                    path=path,
                    descripcion=desc,
                    categoria=None,
                    incluir_documento=include_doc,
                    descartada=discarded,
                    user=user,
                )

        # Notificación específica al cotizador asignado cuando se asigna o cambia
        new_cotizador_nombre = (survey.cotizador_nombre or '').strip()
        old_cotizador_clean = (old_cotizador_nombre or '').strip()
        cotizador_cambio = bool(new_cotizador_nombre and new_cotizador_nombre.lower() != old_cotizador_clean.lower())
        nuevos_cotizadores = users_by_names(new_cotizador_nombre) if cotizador_cambio else []

        if cotizador_cambio and nuevos_cotizadores:
            cotizador_link = (
                f'/cotizaciones/create/?site_survey_id={survey.id}'
                if survey.status == SiteSurvey.STATUS_APTO
                else f'/site-survey/{survey.id}/seguimiento/'
            )
            notify_users(
                nuevos_cotizadores,
                title='Se te asignó un Site Survey para cotizar',
                body=(
                    f'El Site Survey #{survey.id} — '
                    f'{survey.titulo_proyecto or survey.cliente_nombre or "Sin título"} '
                    f'fue asignado a ti para cotización por {user.name}.'
                ),
                link_url=cotizador_link,
                level='success',
                category='site_survey',
                target_type='site_survey',
                target_id=survey.id,
                actor=user,
                exclude_actor=True,
            )

        # Notificación general de edición a involucrados y administradores
        recipients = admins_and(survey_people(survey))
        if nuevos_cotizadores:
            nuevo_pks = {c.pk for c in nuevos_cotizadores}
            recipients = [r for r in recipients if r.pk not in nuevo_pks]

        notify_users(
            recipients,
            title=f'Site Survey #{survey.id} actualizado',
            body=f'{survey.cliente_nombre or "Sin cliente"} tuvo movimientos de edición.',
            link_url=f'/site-survey/{survey.id}/edit/',
            level='info',
            category='site_survey',
            target_type='site_survey',
            target_id=survey.id,
            actor=user,
            exclude_actor=True,
        )

        messages.success(request, 'Site Survey actualizado.')
        return redirect('dashboard')

    except Exception as e:
        messages.error(request, f'Error al actualizar: {e}')
        return redirect('site_survey.edit', pk=pk)


@login_required
def upload_material_sheet(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    user = request.user
    survey = get_object_or_404(SiteSurvey.for_user(user), pk=pk)
    tech_names = [
        name.strip()
        for name in (survey.tecnico_nombre or '').split(',')
        if name.strip()
    ]
    is_assigned_tech = user.role in ['tecnicos', 'tecnico'] and user.name in tech_names
    can_upload = user.role in ['admin', 'soporte_tecnico'] or is_assigned_tech
    if not can_upload:
        messages.error(request, 'No tienes permiso para subir la hoja de materiales de este levantamiento.')
        return redirect('dashboard')

    uploaded_file = request.FILES.get('materiales_hoja')
    if not uploaded_file:
        messages.error(request, 'Selecciona una imagen de la hoja de materiales.')
        return redirect(request.META.get('HTTP_REFERER') or 'dashboard')
    if not (uploaded_file.content_type or '').startswith('image/'):
        messages.error(request, 'La hoja de materiales debe ser una imagen.')
        return redirect(request.META.get('HTTP_REFERER') or 'dashboard')

    try:
        if _save_site_material_sheet(survey, uploaded_file):
            SiteSurveyActivity.objects.create(
                site_survey=survey,
                user=user,
                event='updated',
                field='materiales_hoja_path',
            )
            notify_users(
                admins_and(survey_people(survey) + [user]),
                title=f'Hoja de materiales actualizada en Site Survey #{survey.id}',
                body=f'{user.name} subio una referencia de materiales para {survey.titulo_proyecto or survey.cliente_nombre or "el levantamiento"}.',
                link_url=f'/site-survey/{survey.id}/edit/',
                level='info',
                category='site_survey',
                target_type='site_survey',
                target_id=survey.id,
                actor=user,
            )
        messages.success(request, 'Hoja de materiales subida correctamente.')
    except Exception as e:
        messages.error(request, f'No se pudo guardar la hoja de materiales: {e}')

    return redirect(request.META.get('HTTP_REFERER') or 'dashboard')


@login_required
def destroy(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    user = request.user
    if not _can_delete_site_survey(user):
        messages.error(request, 'Tu rol no permite eliminar Site Surveys.')
        return redirect('site_survey.index')

    survey = get_object_or_404(
        SiteSurvey.for_user(user).prefetch_related('photos'),
        pk=pk
    )

    try:
        survey_id = survey.id
        survey_cliente = survey.cliente_nombre or 'Sin cliente'
        recipients = admins_and(survey_people(survey) + [user])
        with transaction.atomic():
            from django.core.files.storage import default_storage
            for photo in survey.photos.all():
                if SiteSurveyPhoto.objects.filter(path=photo.path).exclude(pk=photo.pk).count() == 0:
                    if default_storage.exists(photo.path):
                        default_storage.delete(photo.path)
            survey.photos.all().delete()
            survey.delete()
        notify_users(
            recipients,
            title=f'Site Survey #{survey_id} eliminado',
            body=f'{survey_cliente} fue eliminado por {user.name}.',
            link_url='/site-survey/',
            level='danger',
            category='site_survey',
            target_type='site_survey',
            target_id=survey_id,
            actor=user,
        )
        messages.success(request, 'Site Survey eliminado correctamente.')
    except Exception as e:
        messages.error(request, f'Error al eliminar: {e}')

    return redirect('dashboard')


@login_required
def export_pdf(request, pk):
    """Placeholder PDF view â€” WeasyPrint integration in next phase."""
    survey = get_object_or_404(
        SiteSurvey.for_user(request.user).prefetch_related('photos__user', 'diagrams'),
        pk=pk
    )
    return render(request, 'site_survey/export_pdf.html', {'survey': survey})


@login_required
def show_api(request, pk):
    """Returns site survey data as JSON for the AI assistant and offline sync."""
    survey = SiteSurvey.for_user(request.user).prefetch_related('photos', 'diagrams').filter(pk=pk).first()
    if not survey:
        return JsonResponse({
            'success': False,
            'error': 'not_found',
            'message': 'Site Survey no encontrado o no disponible para tu usuario.',
        }, status=404)

    materiales = []
    if survey.materiales_sugeridos:
        for line in survey.materiales_sugeridos.split('\n'):
            line = line.strip().lstrip('•-* ')
            if line:
                materiales.append(line)

    return JsonResponse({
        'success': True,
        'data': {
            'id': survey.id,
            'titulo_proyecto': survey.titulo_proyecto,
            'fecha': survey.fecha.isoformat() if survey.fecha else None,
            'cliente_nombre': survey.cliente_nombre,
            'cliente_direccion': survey.cliente_direccion,
            'cliente_telefono': survey.cliente_telefono,
            'cliente_contacto': survey.cliente_contacto,
            'ciudad': survey.ciudad,
            'proyectista': survey.proyectista,
            'tecnico_nombre': survey.tecnico_nombre,
            'cotizador_nombre': survey.cotizador_nombre,
            'personal_ejecucion': survey.personal_ejecucion,
            'soporte_materiales_status': survey.soporte_materiales_status,
            'soporte_materiales_label': survey.support_status_label(),
            'soporte_materiales_notas': survey.soporte_materiales_notas,
            'soporte_materiales_validado_por': (
                survey.soporte_materiales_changed_by.name
                if survey.soporte_materiales_status == SiteSurvey.SUPPORT_STATUS_VALIDADO and survey.soporte_materiales_changed_by
                else None
            ),
            'descripcion': survey.descripcion,
            'servicios_propuestos': survey.servicios_propuestos,
            'materiales': materiales,
            'lat': float(survey.lat) if survey.lat else None,
            'lng': float(survey.lng) if survey.lng else None,
            'photos': [
                {
                    'id': p.id,
                    'path': request.build_absolute_uri(f'/media/{p.path}'),
                    'descripcion': p.descripcion,
                    'incluir_documento': p.incluir_documento,
                    'descartada': p.descartada,
                }
                for p in survey.photos.all()
            ],
            'diagrams': [
                {
                    'id': d.id,
                    'origen': d.origen,
                    'origen_label': d.get_origen_display(),
                    'path': request.build_absolute_uri(f'/media/{d.path}'),
                    'original_name': d.original_name,
                    'descripcion': d.descripcion,
                }
                for d in survey.diagrams.all()
            ],
        }
    })


@login_required
def export_json(request, pk):
    """Downloads a portable Site Survey JSON for manual import in another system."""
    survey = get_object_or_404(
        SiteSurvey.for_user(request.user).prefetch_related('photos', 'diagrams'),
        pk=pk,
    )
    payload = site_survey_entrada_payload(survey, request=request)
    response = JsonResponse(
        payload,
        json_dumps_params={'ensure_ascii': False, 'indent': 2},
    )
    safe_title = slugify(survey.titulo_proyecto or survey.cliente_nombre or 'site-survey')[:60]
    response['Content-Disposition'] = f'attachment; filename="SiteSurvey-{survey.id:05d}-{safe_title}.json"'
    return response


# â”€â”€â”€ Workflow Actions â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def _can_review_support_materials(user, survey):
    if not getattr(user, 'is_authenticated', False):
        return False
    if user.role in ['admin', 'soporte_tecnico']:
        return True
    return False


def _support_review_context_title(survey):
    return survey.titulo_proyecto or survey.cliente_nombre or f'Site Survey #{survey.id}'


@login_required
def enviar_revision_soporte(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')
    if request.user.role not in ['admin', 'proyectistas', 'proyectista']:
        messages.error(request, 'Solo el administrador o el proyectista pueden enviar materiales a revision tecnica.')
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey.for_user(request.user), pk=pk)
    if not (survey.materiales_sugeridos or '').strip():
        messages.error(request, 'Captura materiales sugeridos antes de enviar a soporte.')
        return redirect('site_survey.edit', pk=pk)

    survey.soporte_materiales_status = SiteSurvey.SUPPORT_STATUS_REVISION
    survey.soporte_materiales_updated_at = timezone.now()
    survey.soporte_materiales_changed_by = None
    survey.save(update_fields=[
        'soporte_materiales_status',
        'soporte_materiales_updated_at',
        'soporte_materiales_changed_by',
        'updated_at',
    ])

    notify_roles(
        ['admin', 'soporte_tecnico'],
        title=f'Revision tecnica de materiales - Survey #{survey.id}',
        body=f'{_support_review_context_title(survey)} requiere validacion de equipos y materiales.',
        link_url=f'/site-survey/{survey.id}/edit/',
        level='warning',
        category='site_survey',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=True,
    )
    messages.success(request, 'Materiales enviados a revision tecnica de soporte.')
    return redirect('site_survey.edit', pk=pk)


@login_required
def validar_materiales_soporte(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey.for_user(request.user), pk=pk)
    if not _can_review_support_materials(request.user, survey):
        messages.error(request, 'No tienes permisos para validar estos materiales.')
        return redirect('dashboard')
    if not survey.support_review_required():
        messages.error(request, 'No hay materiales o equipos capturados para validar.')
        return redirect('site_survey.edit', pk=pk)

    survey.soporte_materiales_status = SiteSurvey.SUPPORT_STATUS_VALIDADO
    survey.soporte_materiales_notas = request.POST.get('soporte_materiales_notas') or survey.soporte_materiales_notas
    survey.soporte_materiales_updated_at = timezone.now()
    survey.soporte_materiales_changed_by = request.user
    survey.save(update_fields=[
        'soporte_materiales_status',
        'soporte_materiales_notas',
        'soporte_materiales_updated_at',
        'soporte_materiales_changed_by',
        'updated_at',
    ])

    SiteSurveyActivity.objects.create(site_survey=survey, user=request.user, event='support_materials_validated')
    notify_users(
        admins_and(users_by_names(survey.proyectista, survey.elaboro_proyectista, survey.elaboro_nombre)),
        title=f'Materiales validados - Survey #{survey.id}',
        body=f'{request.user.name} valido los materiales de {_support_review_context_title(survey)}.',
        link_url=f'/site-survey/{survey.id}/edit/',
        level='success',
        category='site_survey',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=True,
    )
    messages.success(request, 'Materiales validados por soporte.')
    return redirect('site_survey.edit', pk=pk)


@login_required
def solicitar_cambios_materiales_soporte(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey.for_user(request.user), pk=pk)
    if not _can_review_support_materials(request.user, survey):
        messages.error(request, 'No tienes permisos para solicitar cambios tecnicos.')
        return redirect('dashboard')
    if not survey.support_review_required():
        messages.error(request, 'No hay materiales o equipos capturados para revisar.')
        return redirect('site_survey.edit', pk=pk)

    notes = request.POST.get('soporte_materiales_notas') or ''
    survey.soporte_materiales_status = SiteSurvey.SUPPORT_STATUS_CAMBIOS
    survey.soporte_materiales_notas = notes
    survey.soporte_materiales_updated_at = timezone.now()
    survey.soporte_materiales_changed_by = request.user
    survey.save(update_fields=[
        'soporte_materiales_status',
        'soporte_materiales_notas',
        'soporte_materiales_updated_at',
        'soporte_materiales_changed_by',
        'updated_at',
    ])

    SiteSurveyActivity.objects.create(site_survey=survey, user=request.user, event='support_materials_changes_requested')
    notify_users(
        admins_and(users_by_names(survey.proyectista, survey.elaboro_proyectista, survey.elaboro_nombre)),
        title=f'Soporte solicito cambios - Survey #{survey.id}',
        body=notes or f'{_support_review_context_title(survey)} requiere ajustes en materiales.',
        link_url=f'/site-survey/{survey.id}/edit/',
        level='danger',
        category='site_survey',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=True,
    )
    messages.warning(request, 'Solicitud de cambios enviada al proyectista y administradores.')
    return redirect('site_survey.edit', pk=pk)


@login_required
def enviar_revision(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey.for_user(request.user), pk=pk)
    if not _can_send_site_survey_to_review(request.user, survey):
        messages.error(request, 'Tu rol no permite enviar este Site Survey a revisión.')
        return redirect('dashboard')

    if survey.status not in [SiteSurvey.STATUS_BORRADOR, SiteSurvey.STATUS_RECHAZADO]:
        messages.error(request, 'El survey no puede enviarse a revisión desde su estado actual.')
        return redirect('dashboard')

    survey.status = SiteSurvey.STATUS_REVISION
    survey.status_changed_by = request.user
    survey.status_updated_at = timezone.now()
    survey.save()

    notify_roles(
        ['admin'],
        title=f'Survey #{survey.id} enviado a revision',
        body=f'{survey.cliente_nombre or "Sin cliente"} requiere revision administrativa.',
        link_url=f'/site-survey/{survey.id}/edit/',
        level='warning',
        category='site_survey',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=True,
    )

    messages.success(request, 'Survey enviado a revision. Los administradores han sido notificados.')
    return redirect('dashboard')


@login_required
def validar(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')
    if request.user.role != 'admin':
        messages.error(request, 'No tienes permisos para esta acción.')
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey, pk=pk)
    if survey.support_review_pending():
        survey.soporte_materiales_status = SiteSurvey.SUPPORT_STATUS_VALIDADO
        survey.soporte_materiales_changed_by = request.user
        survey.soporte_materiales_updated_at = timezone.now()
    survey.status = SiteSurvey.STATUS_VALIDADO
    survey.admin_notas_texto = request.POST.get('admin_notas_texto') or None
    survey.status_changed_by = request.user
    survey.status_updated_at = timezone.now()

    if request.FILES.get('admin_notas_audio'):
        from django.core.files.storage import default_storage
        audio = request.FILES['admin_notas_audio']
        path = default_storage.save(f'audios_survey/{audio.name}', audio)
        survey.admin_notas_audio = path

    survey.save()

    recipients = admins_and(survey_people(survey))
    if not recipients:
        recipients = admins_and(users_by_role('proyectistas'))

    notify_users(
        recipients,
        title=f'Survey #{survey.id} validado',
        body=f'{survey.cliente_nombre or "Sin cliente"} fue validado por administración.',
        link_url=f'/site-survey/{survey.id}/edit/',
        level='success',
        category='site_survey',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=False,
    )
    messages.success(request, 'Survey validado con éxito. Los usuarios involucrados han sido notificados.')
    return redirect('dashboard')


@login_required
def rechazar(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')
    if request.user.role != 'admin':
        messages.error(request, 'No tienes permisos para esta acción.')
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey, pk=pk)
    survey.status = SiteSurvey.STATUS_RECHAZADO
    survey.admin_notas_texto = request.POST.get('admin_notas_texto') or None
    survey.status_changed_by = request.user
    survey.status_updated_at = timezone.now()

    if request.FILES.get('admin_notas_audio'):
        from django.core.files.storage import default_storage
        audio = request.FILES['admin_notas_audio']
        path = default_storage.save(f'audios_survey/{audio.name}', audio)
        survey.admin_notas_audio = path

    survey.save()
    recipients = admins_and(survey_people(survey))
    if not recipients:
        recipients = admins_and(users_by_role('proyectistas'))

    notify_users(
        recipients,
        title=f'Cambios solicitados en Survey #{survey.id}',
        body=survey.admin_notas_texto or f'{survey.cliente_nombre or "Sin cliente"} requiere correcciones.',
        link_url=f'/site-survey/{survey.id}/edit/',
        level='danger',
        category='site_survey',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=False,
    )
    messages.warning(request, 'Se han solicitado cambios. Los usuarios involucrados han sido notificados.')
    return redirect('dashboard')


@login_required
def marcar_apto(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')

    user = request.user
    survey = get_object_or_404(SiteSurvey.for_user(user), pk=pk)
    if not _can_mark_site_survey_apto(user, survey):
        messages.error(request, 'Tu rol no permite liberar este Site Survey para cotización.')
        return redirect('dashboard')

    if not survey.can_be_marked_apto():
        messages.error(request, 'Solo puedes marcar como Apto un survey con estado Validado.')
        return redirect('dashboard')
    if survey.support_review_pending():
        messages.error(request, f'Antes de enviar a cotizacion, soporte debe aprobar los materiales. Estado actual: {survey.support_status_label()}.')
        return redirect('site_survey.edit', pk=pk)

    survey.status = SiteSurvey.STATUS_APTO
    survey.status_changed_by = user
    survey.status_updated_at = timezone.now()
    survey.save()

    recipients = users_by_names(survey.cotizador_nombre) or users_by_role('cotizadores')
    notify_users(
        recipients,
        title=f'Survey #{survey.id} listo para cotizar',
        body=f'{survey.cliente_nombre or "Sin cliente"} ya esta apto para generar cotizacion.',
        link_url=f'/cotizaciones/create/?site_survey_id={survey.id}',
        level='info',
        category='cotizaciones',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=True,
    )
    notify_users(
        users_by_names(survey.proyectista, survey.elaboro_proyectista, survey.elaboro_nombre),
        title=f'Survey #{survey.id} liberado para cotizar',
        body=f'{survey.cliente_nombre or "Sin cliente"} ya fue validado y enviado a cotizacion.',
        link_url=f'/site-survey/{survey.id}/edit/',
        level='success',
        category='site_survey',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=True,
    )

    messages.success(request, 'Survey marcado como Apto para Cotizar. El cotizador asignado ha sido notificado.')
    return redirect('dashboard')


@login_required
def forzar_estado_admin(request, pk):
    if request.method != 'POST':
        return redirect('dashboard')
    if request.user.role != 'admin':
        messages.error(request, 'No tienes permisos para esta acción.')
        return redirect('dashboard')

    valid_statuses = ['borrador', 'revision', 'rechazado', 'validado', 'apto']
    new_status = request.POST.get('status', '')
    if new_status not in valid_statuses:
        messages.error(request, 'Estado inválido.')
        return redirect('dashboard')

    survey = get_object_or_404(SiteSurvey, pk=pk)
    if new_status in [SiteSurvey.STATUS_VALIDADO, SiteSurvey.STATUS_APTO] and survey.support_review_pending():
        survey.soporte_materiales_status = SiteSurvey.SUPPORT_STATUS_VALIDADO
        survey.soporte_materiales_changed_by = request.user
        survey.soporte_materiales_updated_at = timezone.now()
    survey.status = new_status
    survey.status_changed_by = request.user
    survey.status_updated_at = timezone.now()
    survey.save()

    if new_status == SiteSurvey.STATUS_REVISION:
        notify_roles(
            ['admin'],
            title=f'Survey #{survey.id} puesto en revision',
            body=f'{survey.cliente_nombre or "Sin cliente"} requiere revision administrativa.',
            link_url=f'/site-survey/{survey.id}/edit/',
            level='warning',
            category='site_survey',
            target_type='site_survey',
            target_id=survey.id,
            actor=request.user,
            exclude_actor=True,
        )
    elif new_status == SiteSurvey.STATUS_APTO:
        recipients = users_by_names(survey.cotizador_nombre) or users_by_role('cotizadores')
        notify_users(
            recipients,
            title=f'Survey #{survey.id} listo para cotizar',
            body=f'{survey.cliente_nombre or "Sin cliente"} ya esta apto para generar cotizacion.',
            link_url=f'/cotizaciones/create/?site_survey_id={survey.id}',
            level='info',
            category='cotizaciones',
            target_type='site_survey',
            target_id=survey.id,
            actor=request.user,
            exclude_actor=True,
        )
        notify_users(
            users_by_names(survey.proyectista, survey.elaboro_proyectista, survey.elaboro_nombre),
            title=f'Survey #{survey.id} liberado para cotizar',
            body=f'{survey.cliente_nombre or "Sin cliente"} ya fue validado y enviado a cotizacion.',
            link_url=f'/site-survey/{survey.id}/edit/',
            level='success',
            category='site_survey',
            target_type='site_survey',
            target_id=survey.id,
            actor=request.user,
            exclude_actor=True,
        )
    elif new_status in [SiteSurvey.STATUS_VALIDADO, SiteSurvey.STATUS_RECHAZADO]:
        recipients = admins_and(survey_people(survey))
        if not recipients:
            recipients = admins_and(users_by_role('proyectistas'))
        notify_users(
            recipients,
            title=f'Estado actualizado en Survey #{survey.id}',
            body=f'Nuevo estado: {survey.status_label()}.',
            link_url=f'/site-survey/{survey.id}/edit/',
            level='success' if new_status == SiteSurvey.STATUS_VALIDADO else 'danger',
            category='site_survey',
            target_type='site_survey',
            target_id=survey.id,
            actor=request.user,
            exclude_actor=False,
        )

    messages.success(request, f'✅ Estado cambiado a "{survey.status_label()}".')
    return redirect('dashboard')




@login_required
def export_word(request, pk):
    user = request.user
    survey = get_object_or_404(SiteSurvey.for_user(user).prefetch_related('photos__user', 'diagrams'), pk=pk)

    try:
        template_path = os.path.join(settings.BASE_DIR, 'templates', 'site_survey_template.docx')
        if not os.path.exists(template_path):
            messages.error(request, 'El archivo de plantilla de Word no existe.')
            return redirect('dashboard')

        doc = Document(template_path)

        # -- 1. Fecha formateada -----------------------------------------------
        meses = [
            'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio',
            'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre',
        ]
        fecha_val = survey.fecha
        if fecha_val:
            fecha_str = f"{fecha_val.day} DE {meses[fecha_val.month - 1].upper()} DE {fecha_val.year}"
        else:
            fecha_str = datetime.now().strftime('%d DE %B DE %Y').upper()

        ciudad_str = (survey.ciudad or '').strip().upper()
        fecha_ciudad = f"{ciudad_str} A {fecha_str}." if ciudad_str else f"{fecha_str}."

        # -- 2. Reemplazos simples en parrafos de plantilla --------------------
        for p in doc.paragraphs:
            if '${fecha_ciudad}' in p.text:
                p.text = p.text.replace('${fecha_ciudad}', fecha_ciudad)
                for r in p.runs:
                    r.font.name = 'Source Sans Pro'
                    r.font.size = Pt(11)

            if '${titulo_proyecto}' in p.text:
                titulo = f"{(survey.titulo_proyecto or 'LEVANTAMIENTO TÉCNICO').upper()} ({survey.opcion_label().upper()})"
                p.text = p.text.replace('${titulo_proyecto}', titulo)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for r in p.runs:
                    r.font.name = 'Source Sans Pro'
                    r.font.size = Pt(14)
                    r.bold = True

            if '${elaboro_nombre}' in p.text:
                p.text = p.text.replace('${elaboro_nombre}', (survey.elaboro_nombre or survey.proyectista or 'PROYECTISTA').upper())
                for r in p.runs:
                    r.font.name = 'Source Sans Pro'
                    r.font.size = Pt(11)

        # -- 3. Helpers de celda -----------------------------------------------
        def set_cell_shading(cell, color):
            shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color}"/>')
            cell._tc.get_or_add_tcPr().append(shd)

        def set_cell_borders(cell, color='C8D9EE', size='6'):
            tcPr = cell._tc.get_or_add_tcPr()
            tcBorders = OxmlElement('w:tcBorders')
            for border_name in ['top', 'left', 'bottom', 'right']:
                border = OxmlElement(f'w:{border_name}')
                border.set(qn('w:val'), 'single')
                border.set(qn('w:sz'), size)
                border.set(qn('w:space'), '0')
                border.set(qn('w:color'), color)
                tcBorders.append(border)
            tcPr.append(tcBorders)

        def set_cell_margins(cell, top=130, bottom=130, left=140, right=140):
            tcPr = cell._tc.get_or_add_tcPr()
            tcMar = OxmlElement('w:tcMar')
            for m, val in [('top', top), ('bottom', bottom), ('left', left), ('right', right)]:
                node = OxmlElement(f'w:{m}')
                node.set(qn('w:w'), str(val))
                node.set(qn('w:type'), 'dxa')
                tcMar.append(node)
            tcPr.append(tcMar)

        def fit_picture_size(img_path, max_width=6.25, max_height=4.45):
            try:
                from PIL import Image as PILImage
                with PILImage.open(img_path) as img:
                    width_px, height_px = img.size
            except Exception:
                return {'width': Inches(max_width)}
            if not width_px or not height_px:
                return {'width': Inches(max_width)}
            aspect = width_px / height_px
            box_aspect = max_width / max_height
            if aspect >= box_aspect:
                width_in = max_width
                height_in = max_width / aspect
            else:
                height_in = max_height
                width_in = max_height * aspect
            return {'width': Inches(width_in), 'height': Inches(height_in)}

        def format_label_cell(cell, text):
            """Celda etiqueta: fondo azul suave, negrita, azul oscuro."""
            set_cell_shading(cell, 'EAF1FB')
            set_cell_borders(cell, color='C8D9EE', size='6')
            set_cell_margins(cell, top=120, bottom=120, left=150, right=120)
            p = cell.paragraphs[0]
            p.clear()
            run = p.add_run(text)
            run.font.name = 'Source Sans Pro'
            run.font.size = Pt(10)
            run.bold = True
            run.font.color.rgb = docx.shared.RGBColor(0x1A, 0x3A, 0x5C)

        def format_value_cell(cell, text):
            """Celda valor: fondo blanco, texto normal."""
            set_cell_shading(cell, 'FFFFFF')
            set_cell_borders(cell, color='C8D9EE', size='6')
            set_cell_margins(cell, top=120, bottom=120, left=150, right=140)
            p = cell.paragraphs[0]
            p.clear()
            run = p.add_run(text or '\u2014')
            run.font.name = 'Source Sans Pro'
            run.font.size = Pt(10.5)

        def make_info_table(doc, rows_data, col_label_inches=2.2, col_value_inches=4.3):
            """Tabla de dos columnas etiqueta | valor."""
            table = doc.add_table(rows=0, cols=2)
            table.style = 'Table Grid'
            for label, value in rows_data:
                row = table.add_row()
                format_label_cell(row.cells[0], label)
                format_value_cell(row.cells[1], value)
                row.cells[0].width = Inches(col_label_inches)
                row.cells[1].width = Inches(col_value_inches)
            return table

        # -- 4. Reemplazos de bloque por tabla ---------------------------------
        for p in list(doc.paragraphs):

            # -- Datos del cliente -------------------------------------------
            if '${tabla_cliente}' in p.text:
                hora_str = ''
                if survey.hora_inicio:
                    hora_str = survey.hora_inicio.strftime('%H:%M')
                    if survey.hora_fin:
                        hora_str += f' - {survey.hora_fin.strftime("%H:%M")} hrs'

                client_rows = [
                    ('CLIENTE:',    (survey.cliente_nombre or '').upper()),
                    ('DIRECCIÓN:',  (survey.cliente_direccion or '').upper()),
                    ('TELÉFONO:',   survey.cliente_telefono or ''),
                    ('CONTACTO:',   (survey.cliente_contacto or '').upper()),
                ]
                if survey.ciudad:
                    client_rows.append(('CIUDAD / UBICACIÓN:', survey.ciudad.upper()))
                if hora_str:
                    client_rows.append(('HORA DEL LEVANTAMIENTO:', hora_str))
                if survey.lat is not None and survey.lng is not None:
                    client_rows.append(('COORDENADAS GPS:', f'{survey.lat}, {survey.lng}'))
                if survey.area:
                    client_rows.append(('ÁREA / ZONA INSPECCIONADA:', (survey.area or '').upper()))

                p_element = p._element
                parent = p_element.getparent()
                table = make_info_table(doc, client_rows)
                parent.replace(p_element, table._element)

            # -- Datos del personal GDS -------------------------------------
            elif '${tabla_personal}' in p.text:
                personal_rows = [
                    ('ÁREA PROYECTOS:', (survey.proyectista or '').upper()),
                ]
                if survey.elaboro_nombre and survey.elaboro_nombre != survey.proyectista:
                    personal_rows.append(('ELABORÓ:', survey.elaboro_nombre.upper()))
                if survey.tecnico_nombre:
                    personal_rows.append(('ÁREA TÉCNICA:', survey.tecnico_nombre.upper()))
                if survey.cotizador_nombre:
                    personal_rows.append(('ÁREA COTIZACIÓN:', survey.cotizador_nombre.upper()))
                if survey.soporte_nombre:
                    personal_rows.append(('SOPORTE TÉCNICO:', survey.soporte_nombre.upper()))
                if survey.asistentes_levantamiento:
                    personal_rows.append(('ASISTENTES AL LEVANTAMIENTO:', survey.asistentes_levantamiento.upper()))
                if survey.personal_ejecucion:
                    personal_rows.append(('PERSONAL DE EJECUCIÓN:', survey.personal_ejecucion.upper()))

                p_element = p._element
                parent = p_element.getparent()
                table = make_info_table(doc, personal_rows)
                parent.replace(p_element, table._element)

            # -- Descripcion / antecedentes ---------------------------------
            elif '${antecedentes}' in p.text:
                p_element = p._element
                parent = p_element.getparent()
                paras = (survey.descripcion or '').split('\n')
                inserted = 0
                for para_text in paras:
                    stripped = para_text.strip()
                    if stripped:
                        new_p = doc.add_paragraph()
                        new_p.paragraph_format.space_before = Pt(2)
                        new_p.paragraph_format.space_after = Pt(4)
                        run = new_p.add_run(stripped)
                        run.font.name = 'Source Sans Pro'
                        run.font.size = Pt(11)
                        parent.insert(parent.index(p_element) + inserted, new_p._element)
                        inserted += 1
                if inserted == 0:
                    empty_p = doc.add_paragraph()
                    r = empty_p.add_run('Sin descripción registrada.')
                    r.italic = True
                    r.font.name = 'Source Sans Pro'
                    r.font.size = Pt(10.5)
                    parent.insert(parent.index(p_element), empty_p._element)
                parent.remove(p_element)

            # -- Lista de materiales ----------------------------------------
            elif '${lista_materiales}' in p.text:
                p_element = p._element
                parent = p_element.getparent()
                mats = [m.strip() for m in (survey.materiales_sugeridos or '').split('\n') if m.strip()]
                inserted = 0
                for i, mat_text in enumerate(mats, start=1):
                    new_p = doc.add_paragraph()
                    new_p.paragraph_format.space_before = Pt(1)
                    new_p.paragraph_format.space_after = Pt(3)
                    new_p.paragraph_format.left_indent = Inches(0.22)
                    run_num = new_p.add_run(f'{i:02d}.  ')
                    run_num.font.name = 'Source Sans Pro'
                    run_num.font.size = Pt(10.5)
                    run_num.bold = True
                    run_num.font.color.rgb = docx.shared.RGBColor(0x1A, 0x5C, 0xB0)
                    run_text = new_p.add_run(mat_text)
                    run_text.font.name = 'Source Sans Pro'
                    run_text.font.size = Pt(10.5)
                    parent.insert(parent.index(p_element) + inserted, new_p._element)
                    inserted += 1
                if inserted == 0:
                    empty_p = doc.add_paragraph()
                    r = empty_p.add_run('Sin materiales sugeridos registrados.')
                    r.italic = True
                    r.font.name = 'Source Sans Pro'
                    r.font.size = Pt(10.5)
                    parent.insert(parent.index(p_element), empty_p._element)
                parent.remove(p_element)

            # -- Lista de servicios -----------------------------------------
            elif '${lista_servicios}' in p.text:
                p_element = p._element
                parent = p_element.getparent()
                servs = [s.strip() for s in (survey.servicios_propuestos or '').split('\n') if s.strip()]
                inserted = 0
                for i, serv_text in enumerate(servs, start=1):
                    new_p = doc.add_paragraph()
                    new_p.paragraph_format.space_before = Pt(1)
                    new_p.paragraph_format.space_after = Pt(3)
                    new_p.paragraph_format.left_indent = Inches(0.22)
                    run_num = new_p.add_run(f'{i:02d}.  ')
                    run_num.font.name = 'Source Sans Pro'
                    run_num.font.size = Pt(10.5)
                    run_num.bold = True
                    run_num.font.color.rgb = docx.shared.RGBColor(0x1A, 0x5C, 0xB0)
                    run_text = new_p.add_run(serv_text)
                    run_text.font.name = 'Source Sans Pro'
                    run_text.font.size = Pt(10.5)
                    parent.insert(parent.index(p_element) + inserted, new_p._element)
                    inserted += 1
                if inserted == 0:
                    empty_p = doc.add_paragraph()
                    r = empty_p.add_run('Sin servicios propuestos registrados.')
                    r.italic = True
                    r.font.name = 'Source Sans Pro'
                    r.font.size = Pt(10.5)
                    parent.insert(parent.index(p_element), empty_p._element)
                parent.remove(p_element)

            # -- Reporte fotografico y planos --------------------------------
            elif '${reporte_fotografico}' in p.text:
                p_element = p._element
                parent = p_element.getparent()

                # Planos / diagramas primero
                diagrams = survey.diagrams.all()
                if diagrams:
                    heading = doc.add_paragraph()
                    heading.paragraph_format.space_before = Pt(6)
                    heading.paragraph_format.space_after = Pt(4)
                    r = heading.add_run('PLANOS Y DIAGRAMAS')
                    r.bold = True
                    r.font.name = 'Source Sans Pro'
                    r.font.size = Pt(12)
                    r.font.color.rgb = docx.shared.RGBColor(0x1A, 0x3A, 0x5C)
                    parent.insert(parent.index(p_element), heading._element)

                    diagram_table = doc.add_table(rows=0, cols=1)
                    diagram_table.alignment = WD_TABLE_ALIGNMENT.CENTER
                    diagram_table.autofit = True

                    for idx, diagram in enumerate(diagrams, start=1):
                        img_path = os.path.join(settings.MEDIA_ROOT, diagram.path)

                        row_img = diagram_table.add_row()
                        cell_img = row_img.cells[0]
                        cell_img.width = Inches(6.55)
                        set_cell_shading(cell_img, 'FFFFFF')
                        set_cell_borders(cell_img, color='C8D9EE', size='8')
                        set_cell_margins(cell_img, top=180, bottom=120, left=170, right=170)
                        p_img = cell_img.paragraphs[0]
                        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        if diagram.is_pdf:
                            run_pdf = p_img.add_run('ARCHIVO PDF ADJUNTO\n')
                            run_pdf.bold = True
                            run_pdf.font.name = 'Source Sans Pro'
                            run_pdf.font.size = Pt(11)
                            run_pdf.font.color.rgb = docx.shared.RGBColor(0xD9, 0x30, 0x25)
                            run_name = p_img.add_run(diagram.original_name or 'Plano o diagrama.pdf')
                            run_name.font.name = 'Source Sans Pro'
                            run_name.font.size = Pt(10)
                        elif os.path.exists(img_path):
                            run_img = p_img.add_run()
                            run_img.add_picture(img_path, **fit_picture_size(img_path))
                        else:
                            run_err = p_img.add_run('(IMAGEN NO ENCONTRADA)')
                            run_err.italic = True
                            run_err.font.name = 'Source Sans Pro'
                            run_err.font.size = Pt(10)

                        row_cap = diagram_table.add_row()
                        cell_cap = row_cap.cells[0]
                        cell_cap.width = Inches(6.55)
                        set_cell_shading(cell_cap, 'EAF1FB')
                        set_cell_borders(cell_cap, color='C8D9EE', size='6')
                        set_cell_margins(cell_cap, top=100, bottom=160, left=160, right=160)
                        p_cap = cell_cap.paragraphs[0]
                        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        origen = diagram.get_origen_display().upper()
                        caption = (diagram.descripcion or diagram.original_name or 'PLANO O DIAGRAMA').upper()
                        run_title = p_cap.add_run(f'PLANO {idx} / {origen} / {caption}')
                        run_title.bold = True
                        run_title.font.name = 'Source Sans Pro'
                        run_title.font.size = Pt(9)
                        run_title.font.color.rgb = docx.shared.RGBColor(0x1A, 0x3A, 0x5C)

                    parent.insert(parent.index(p_element), diagram_table._element)

                # Fotografias
                photos = list(
                    survey.photos.filter(incluir_documento=True, descartada=False).order_by('id')
                )
                if photos:
                    heading_f = doc.add_paragraph()
                    heading_f.paragraph_format.space_before = Pt(10)
                    heading_f.paragraph_format.space_after = Pt(4)
                    rf = heading_f.add_run('REGISTRO FOTOGRAFICO')
                    rf.bold = True
                    rf.font.name = 'Source Sans Pro'
                    rf.font.size = Pt(12)
                    rf.font.color.rgb = docx.shared.RGBColor(0x1A, 0x3A, 0x5C)
                    parent.insert(parent.index(p_element), heading_f._element)

                    photo_table = doc.add_table(rows=0, cols=2)
                    photo_table.alignment = WD_TABLE_ALIGNMENT.CENTER
                    photo_table.autofit = False

                    for offset in range(0, len(photos), 2):
                        row = photo_table.add_row()
                        tr_pr = row._tr.get_or_add_trPr()
                        tr_pr.append(OxmlElement('w:cantSplit'))
                        for column in range(2):
                            cell = row.cells[column]
                            cell.width = Inches(3.2)
                            set_cell_shading(cell, 'FFFFFF')
                            set_cell_borders(cell, color='C8D9EE', size='6')
                            set_cell_margins(cell, top=130, bottom=130, left=120, right=120)
                            photo_index = offset + column
                            if photo_index >= len(photos):
                                set_cell_shading(cell, 'F7FAFD')
                                continue

                            photo = photos[photo_index]
                            p_img = cell.paragraphs[0]
                            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            p_img.paragraph_format.space_after = Pt(5)
                            image_stream = docx_image_stream(photo.path)
                            if image_stream:
                                p_img.add_run().add_picture(
                                    image_stream,
                                    width=Inches(2.85),
                                    height=Inches(1.9),
                                )
                            else:
                                run_err = p_img.add_run('EVIDENCIA NO DISPONIBLE')
                                run_err.italic = True
                                run_err.font.name = 'Source Sans Pro'
                                run_err.font.size = Pt(9)
                                run_err.font.color.rgb = docx.shared.RGBColor(0x78, 0x82, 0x90)

                            p_cap = cell.add_paragraph()
                            p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            p_cap.paragraph_format.space_after = Pt(0)
                            caption = (photo.descripcion or 'PUNTO DE INSPECCION TECNICA').upper()
                            category = (photo.categoria or '').upper()
                            cat_prefix = f'{category} / ' if category else ''
                            uploader_name = (
                                photo.user.name or photo.user.username
                                if photo.user
                                else 'Sin autor registrado'
                            )

                            run_title = p_cap.add_run(
                                f'FOTO {photo_index + 1} / {cat_prefix}{caption}\n'
                            )
                            run_title.bold = True
                            run_title.font.name = 'Source Sans Pro'
                            run_title.font.size = Pt(8.5)
                            run_title.font.color.rgb = docx.shared.RGBColor(0x1A, 0x3A, 0x5C)

                            run_meta = p_cap.add_run(f'Subida por: {uploader_name}')
                            run_meta.font.name = 'Source Sans Pro'
                            run_meta.font.size = Pt(8)
                            run_meta.font.color.rgb = docx.shared.RGBColor(0x1A, 0x5C, 0xB0)

                    parent.replace(p_element, photo_table._element)
                else:
                    parent.remove(p_element)

        # -- 5. Guardar y entregar -------------------------------------------
        safe_name = slugify(survey.titulo_proyecto or f'survey-{survey.id}')[:60]
        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document'
        )
        response['Content-Disposition'] = (
            f'attachment; filename=SiteSurvey_GDS_{survey.id:05d}_{survey.opcion}_{safe_name}.docx'
        )
        doc.save(response)
        return response

    except Exception as e:
        messages.error(request, f'Error al exportar Word: {e}')
        return redirect('dashboard')


def _can_monitor_site_survey(user, survey):
    if not user or not user.is_authenticated:
        return False
    if user.role in ['admin', 'admin_ventas', 'soporte_tecnico']:
        return True
    return _is_project_owner(user, survey)


@login_required
def live_monitor(request, pk):
    """Pantalla de monitoreo en tiempo real para Site Surveys en campo."""
    survey = get_object_or_404(
        SiteSurvey.for_user(request.user).prefetch_related('photos__user', 'diagrams', 'gps_pings__user'),
        pk=pk,
    )
    if not _can_monitor_site_survey(request.user, survey):
        messages.warning(request, 'Tu rol no permite monitorear este levantamiento.')
        return redirect('site_survey.index')
    return render(request, 'site_survey/monitor.html', {
        'survey': survey,
        'can_edit_survey': _can_update_site_survey_form(request.user) and survey.is_editable(),
    })


@login_required
def live_feed(request, pk):
    """Feed JSON en tiempo real para el monitor y edición colaborativa de Site Survey."""
    survey = get_object_or_404(
        SiteSurvey.for_user(request.user).prefetch_related('photos__user', 'diagrams', 'gps_pings__user'),
        pk=pk,
    )
    if not _can_monitor_site_survey(request.user, survey):
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)

    pings = [
        {
            'lat': float(p.lat),
            'lng': float(p.lng),
            'accuracy': p.accuracy,
            'captured_at': timezone.localtime(p.captured_at).strftime('%H:%M:%S') if p.captured_at else (
                timezone.localtime(p.created_at).strftime('%H:%M:%S') if p.created_at else ''
            ),
            'user': p.user.name if p.user else '',
        }
        for p in survey.gps_pings.order_by('captured_at', 'id')[:250]
    ]
    photos = [
        {
            'id': p.id,
            'url': f'/media/{p.path}' if p.path else '',
            'descripcion': p.descripcion or '',
            'categoria': p.categoria or '',
            'autor': p.user.name if p.user else 'Equipo GDS',
            'created_at': timezone.localtime(p.created_at).strftime('%d/%m %H:%M') if p.created_at else '',
        }
        for p in survey.photos.filter(descartada=False).order_by('-id')[:60]
    ]
    diagrams = [
        {
            'id': d.id,
            'url': f'/media/{d.path}' if d.path else '',
            'is_pdf': d.is_pdf,
            'name': d.original_name or d.descripcion or 'Plano',
            'origen': d.get_origen_display(),
        }
        for d in survey.diagrams.order_by('-id')[:30]
    ]

    return JsonResponse({
        'success': True,
        'id': survey.id,
        'en_campo': survey.en_campo,
        'inicio_campo': timezone.localtime(survey.inicio_campo).strftime('%d/%m/%Y %H:%M') if survey.inicio_campo else '',
        'inicio_campo_hora': timezone.localtime(survey.inicio_campo).strftime('%H:%M') if survey.inicio_campo else '',
        'fin_campo': timezone.localtime(survey.fin_campo).strftime('%d/%m/%Y %H:%M') if survey.fin_campo else '',
        'fin_campo_hora': timezone.localtime(survey.fin_campo).strftime('%H:%M') if survey.fin_campo else '',
        'fecha': survey.fecha.strftime('%d/%m/%Y') if survey.fecha else '',
        'hora_inicio': survey.hora_inicio.strftime('%H:%M') if survey.hora_inicio else '',
        'hora_fin': survey.hora_fin.strftime('%H:%M') if survey.hora_fin else '',
        'ultima_actividad': timezone.localtime(survey.ultima_actividad).strftime('%H:%M:%S') if survey.ultima_actividad else '',
        'updated_at': survey.updated_at.isoformat() if survey.updated_at else '',
        'status': survey.status,
        'status_label': survey.status_label(),
        'opcion_label': survey.opcion_label(),
        'titulo_proyecto': survey.titulo_proyecto or '',
        'cliente_nombre': survey.cliente_nombre or '',
        'cliente_contacto': survey.cliente_contacto or '',
        'cliente_telefono': survey.cliente_telefono or '',
        'cliente_direccion': survey.cliente_direccion or '',
        'ciudad': survey.ciudad or '',
        'area': survey.area or '',
        'proyectista': survey.proyectista or '',
        'tecnico_nombre': survey.tecnico_nombre or '',
        'cotizador_nombre': survey.cotizador_nombre or '',
        'soporte_nombre': survey.soporte_nombre or '',
        'asistentes_levantamiento': survey.asistentes_levantamiento or '',
        'personal_ejecucion': survey.personal_ejecucion or '',
        'elaboro_nombre': survey.elaboro_nombre or survey.proyectista or '',
        'descripcion': survey.descripcion or '',
        'materiales_sugeridos': survey.materiales_sugeridos or '',
        'servicios_propuestos': survey.servicios_propuestos or '',
        'lat': float(survey.lat) if survey.lat is not None else None,
        'lng': float(survey.lng) if survey.lng is not None else None,
        'gps_pings': pings,
        'photos': photos,
        'photos_count': len(photos),
        'diagrams': diagrams,
        'diagrams_count': len(diagrams),
    })


@login_required
def live_autosave(request, pk):
    """Permite guardar avances parciales desde el editor web sin recargar."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)
    if not _can_update_site_survey_form(request.user):
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)
    survey = get_object_or_404(SiteSurvey.for_user(request.user), pk=pk)
    if not survey.is_editable():
        return JsonResponse({'success': False, 'error': 'El levantamiento no es editable en este estado.'}, status=409)

    try:
        data = json.loads(request.body) if request.content_type == 'application/json' else request.POST
    except Exception:
        data = request.POST

    allowed_fields = {
        'titulo_proyecto', 'cliente_nombre', 'cliente_direccion', 'cliente_telefono',
        'cliente_contacto', 'ciudad', 'area', 'descripcion',
        'materiales_sugeridos', 'servicios_propuestos',
    }
    updated = []
    for field_name in allowed_fields:
        if field_name in data:
            val = (data.get(field_name) or '').strip()
            setattr(survey, field_name, val or None)
            updated.append(field_name)

    if updated:
        survey.ultima_actividad = timezone.now()
        updated.extend(['ultima_actividad', 'updated_at'])
        survey.save(update_fields=list(dict.fromkeys(updated)))

    return JsonResponse({
        'success': True,
        'updated_at': survey.updated_at.isoformat() if survey.updated_at else '',
    })


@login_required
def live_stop(request, pk):
    """Finaliza el estado en campo de un Site Survey."""
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método no permitido'}, status=405)
    survey = get_object_or_404(SiteSurvey.for_user(request.user), pk=pk)
    if not (_can_monitor_site_survey(request.user, survey)):
        return JsonResponse({'success': False, 'error': 'No autorizado'}, status=403)
    now = timezone.now()
    survey.en_campo = False
    survey.fin_campo = now
    survey.ultima_actividad = now
    survey.save(update_fields=['en_campo', 'fin_campo', 'ultima_actividad', 'updated_at'])
    return JsonResponse({'success': True, 'en_campo': False})
