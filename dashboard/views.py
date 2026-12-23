import json

from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db.models import Q, Sum, Count
from django.urls import reverse
from django.utils import timezone
import datetime

from .models import Notification, Report, SiteSurvey, Cotizacion
from .notifications import (
    CATEGORY_LABELS,
    category_label,
    role_label,
    serialize_notification,
)




ROLE_LABELS = {
    'admin': 'Administrador',
    'admin_ventas': 'Administrador de ventas',
    'proyectistas': 'Proyectista',
    'cotizadores': 'Cotizador',
    'tecnicos': 'Tecnico',
    'tecnico': 'Tecnico',
    'soporte_tecnico': 'Soporte tecnico',
    'cliente': 'Cliente',
}


def _quotes_for_user(user):
    qs = Cotizacion.objects.select_related('site_survey', 'user').order_by('-created_at')
    if not user or not user.is_authenticated:
        return qs.none()
    if user.role in ['admin', 'admin_ventas']:
        return qs
    if user.role in ['proyectistas', 'proyectista']:
        return qs.filter(
            Q(site_survey__proyectista=user.name) |
            Q(site_survey__elaboro_nombre=user.name) |
            Q(site_survey__elaboro_proyectista=user.name)
        )
    if user.role == 'cotizadores':
        return qs.filter(
            Q(user=user) |
            Q(site_survey__cotizador_asignado=user) |
            Q(site_survey__cotizador_nombre=user.name)
        )
    return qs.none()


def _role_dashboard_context(user):
    surveys_qs = SiteSurvey.for_user(user).prefetch_related('cotizaciones').order_by('-updated_at', '-created_at')
    reports_qs = Report.for_user(user).select_related('vehicle').order_by('-created_at')
    quotes_qs = _quotes_for_user(user)

    support_pending_qs = surveys_qs.filter(
        soporte_materiales_status__in=[
            SiteSurvey.SUPPORT_STATUS_PENDIENTE,
            SiteSurvey.SUPPORT_STATUS_REVISION,
            SiteSurvey.SUPPORT_STATUS_CAMBIOS,
        ],
    )
    quote_ready_qs = surveys_qs.filter(status=SiteSurvey.STATUS_APTO)
    quote_ready_pending = [
        survey for survey in quote_ready_qs
        if not survey.has_cotizacion()
    ]

    role = user.role
    tech_dashboard = False
    show_pending_reports = False
    assigned_services = SiteSurvey.objects.none()
    pending_reports = Report.objects.none()
    user_pending_reports = Report.pending_for_user(user).select_related('vehicle').order_by(
        '-ultima_actividad', '-updated_at', '-created_at'
    )
    if role == 'admin':
        title = 'Panel de Control Ejecutivo'
        subtitle = 'Supervisa reportes, servicios asignados y actividad operativa del sistema.'
        primary_action = {'label': 'Nuevo Reporte', 'url': 'reportes.create', 'icon': 'plus'}
        focus_title = 'Reportes recientes y pendientes'
        focus_items = reports_qs[:8]
        metrics = [
            {'label': 'Reportes totales', 'value': reports_qs.count(), 'icon': 'file-text'},
            {'label': 'Pendientes de completar', 'value': reports_qs.exclude(status=Report.STATUS_COMPLETADO).count(), 'icon': 'file-clock'},
            {'label': 'En monitoreo', 'value': reports_qs.filter(status=Report.STATUS_EN_PROGRESO).count(), 'icon': 'radio'},
            {'label': 'Site Surveys', 'value': surveys_qs.count(), 'icon': 'clipboard-list'},
        ]
        quick_links = [
            {'label': 'Nuevo reporte', 'url': 'reportes.create', 'icon': 'file-plus-2'},
            {'label': 'Historial de reportes', 'url': 'reportes.index', 'icon': 'file-text'},
            {'label': 'Site Surveys', 'url': 'site_survey.index', 'icon': 'clipboard-list'},
        ]
    elif role in ['proyectistas', 'proyectista']:
        title = 'Panel de Proyectista'
        subtitle = 'Da seguimiento a tus levantamientos, cambios solicitados y cotizaciones vinculadas.'
        primary_action = {'label': 'Nuevo Site Survey', 'url': 'site_survey.create', 'icon': 'plus'}
        focus_title = 'Levantamientos asignados'
        focus_items = surveys_qs[:6]
        metrics = [
            {'label': 'Mis surveys', 'value': surveys_qs.count(), 'icon': 'clipboard-list'},
            {'label': 'Por corregir', 'value': surveys_qs.filter(status=SiteSurvey.STATUS_RECHAZADO).count(), 'icon': 'alert-triangle'},
            {'label': 'Aptos', 'value': surveys_qs.filter(status=SiteSurvey.STATUS_APTO).count(), 'icon': 'badge-check'},
            {'label': 'Cotizaciones', 'value': quotes_qs.count(), 'icon': 'file-spreadsheet'},
        ]
        quick_links = [
            {'label': 'Crear levantamiento', 'url': 'site_survey.create', 'icon': 'scan-search'},
            {'label': 'Ver mis surveys', 'url': 'site_survey.index', 'icon': 'clipboard-list'},
            {'label': 'Consultar cotizaciones', 'url': 'cotizaciones.index', 'icon': 'file-spreadsheet'},
        ]
    elif role == 'admin_ventas':
        title = 'Panel de Administrador de Ventas'
        subtitle = 'Organiza las cotizaciones y asigna cada propuesta al cotizador correspondiente.'
        primary_action = {'label': 'Ver cotizaciones', 'url': 'cotizaciones.index', 'icon': 'file-spreadsheet'}
        focus_title = 'Cotizaciones pendientes de asignación'
        focus_items = quote_ready_pending[:6]
        metrics = [
            {'label': 'Sites aptos', 'value': quote_ready_qs.count(), 'icon': 'badge-check'},
            {'label': 'Sin cotizar', 'value': len(quote_ready_pending), 'icon': 'timer'},
            {'label': 'Cotizaciones', 'value': quotes_qs.count(), 'icon': 'file-spreadsheet'},
            {'label': 'Aprobadas', 'value': quotes_qs.filter(status=Cotizacion.STATUS_VALIDADA_ADMIN).count(), 'icon': 'check-circle-2'},
        ]
        quick_links = [
            {'label': 'Gestionar cotizaciones', 'url': 'cotizaciones.index', 'icon': 'file-spreadsheet'},
            {'label': 'Ver Site Surveys', 'url': 'site_survey.index', 'icon': 'clipboard-list'},
        ]
    elif role == 'cotizadores':
        title = 'Panel de Cotizador'
        subtitle = 'Revisa los Site Surveys aptos para cotizar y sube las propuestas economicas.'
        primary_action = {'label': 'Subir cotizacion', 'url': 'cotizaciones.create', 'icon': 'upload-cloud'}
        focus_title = 'Pendientes de cotizacion'
        focus_items = quote_ready_pending[:6]
        metrics = [
            {'label': 'Aptos asignados', 'value': quote_ready_qs.count(), 'icon': 'badge-check'},
            {'label': 'Sin cotizar', 'value': len(quote_ready_pending), 'icon': 'timer'},
            {'label': 'Cotizaciones', 'value': quotes_qs.count(), 'icon': 'file-spreadsheet'},
            {'label': 'Aprobadas', 'value': quotes_qs.filter(status=Cotizacion.STATUS_VALIDADA_ADMIN).count(), 'icon': 'check-circle-2'},
        ]
        quick_links = [
            {'label': 'Subir cotizacion', 'url': 'cotizaciones.create', 'icon': 'upload-cloud'},
            {'label': 'Ver cotizaciones', 'url': 'cotizaciones.index', 'icon': 'file-spreadsheet'},
        ]
    elif role in ['tecnicos', 'tecnico']:
        title = 'Panel de Tecnico'
        subtitle = 'Consulta tus servicios asignados y completa los reportes pendientes de campo.'
        primary_action = {'label': 'Mis reportes', 'url': 'reportes.index', 'icon': 'file-text'}
        focus_title = 'Servicios asignados'
        focus_items = surveys_qs[:6]
        tech_dashboard = True
        assigned_services = surveys_qs[:8]
        pending_reports = reports_qs.exclude(
            status=Report.STATUS_COMPLETADO,
        ).filter(pk__in=user_pending_reports.values('pk'))[:8]
        show_pending_reports = True
        metrics = [
            {'label': 'Servicios asignados', 'value': surveys_qs.count(), 'icon': 'clipboard-list'},
            {'label': 'Reportes pendientes', 'value': user_pending_reports.count(), 'icon': 'file-clock'},
            {'label': 'En monitoreo', 'value': user_pending_reports.filter(status=Report.STATUS_EN_PROGRESO).count(), 'icon': 'radio'},
            {'label': 'Reportes completados', 'value': reports_qs.filter(status=Report.STATUS_COMPLETADO).count(), 'icon': 'badge-check'},
        ]
        quick_links = [
            {'label': 'Mis reportes pendientes', 'url': 'reportes.index', 'icon': 'file-clock'},
            {'label': 'Servicios asignados', 'url': 'site_survey.index', 'icon': 'clipboard-list'},
            {'label': 'Mapa de servicios', 'url': 'mapa.index', 'icon': 'map'},
        ]
    elif role == 'soporte_tecnico':
        title = 'Panel de Soporte Tecnico'
        subtitle = 'Valida automaticamente los materiales y equipos propuestos antes de que el levantamiento avance.'
        primary_action = {'label': 'Revisar materiales', 'url': 'site_survey.index', 'icon': 'wrench'}
        focus_title = 'Validaciones tecnicas pendientes'
        focus_items = support_pending_qs[:6] if support_pending_qs.exists() else surveys_qs[:6]
        metrics = [
            {'label': 'Por revisar', 'value': surveys_qs.count(), 'icon': 'clipboard-list'},
            {'label': 'Pendientes', 'value': support_pending_qs.count(), 'icon': 'timer'},
            {'label': 'Validados', 'value': surveys_qs.filter(soporte_materiales_status=SiteSurvey.SUPPORT_STATUS_VALIDADO).count(), 'icon': 'badge-check'},
            {'label': 'Cambios pedidos', 'value': surveys_qs.filter(soporte_materiales_status=SiteSurvey.SUPPORT_STATUS_CAMBIOS).count(), 'icon': 'message-square-warning'},
        ]
        quick_links = [
            {'label': 'Ver levantamientos', 'url': 'site_survey.index', 'icon': 'clipboard-list'},
            {'label': 'Mapa de servicios', 'url': 'mapa.index', 'icon': 'map'},
        ]
        pending_reports = user_pending_reports[:8]
        show_pending_reports = True
    else:
        title = 'Panel Operativo'
        subtitle = 'Acceso rapido a los modulos disponibles para tu cuenta.'
        primary_action = {'label': 'Ver actividad', 'url': 'site_survey.index', 'icon': 'arrow-right'}
        focus_title = 'Actividad reciente'
        focus_items = surveys_qs[:6]
        metrics = [
            {'label': 'Site surveys', 'value': surveys_qs.count(), 'icon': 'clipboard-list'},
            {'label': 'Reportes', 'value': reports_qs.count(), 'icon': 'file-text'},
            {'label': 'Cotizaciones', 'value': quotes_qs.count(), 'icon': 'file-spreadsheet'},
            {'label': 'Notificaciones', 'value': user.notifications.filter(read_at__isnull=True).count(), 'icon': 'bell'},
        ]
        quick_links = [
            {'label': 'Site Surveys', 'url': 'site_survey.index', 'icon': 'clipboard-list'},
            {'label': 'Reportes', 'url': 'reportes.index', 'icon': 'file-text'},
        ]

    return {
        'role_label': ROLE_LABELS.get(role, role.replace('_', ' ').title()),
        'panel_title': title,
        'panel_subtitle': subtitle,
        'primary_action': primary_action,
        'metrics': metrics,
        'quick_links': quick_links,
        'focus_title': focus_title,
        'focus_items': focus_items,
        'recent_quotes': quotes_qs[:5],
        'recent_reports': reports_qs[:5],
        'recent_surveys': surveys_qs[:5],
        'pending_quote_surveys': quote_ready_pending[:5],
        'tech_dashboard': tech_dashboard,
        'show_pending_reports': show_pending_reports,
        'assigned_services': assigned_services,
        'pending_reports': pending_reports,
    }


def _proyectista_dashboard_context(user, request=None):
    process_statuses = [
        SiteSurvey.STATUS_BORRADOR,
        SiteSurvey.STATUS_REVISION,
        SiteSurvey.STATUS_RECHAZADO,
        SiteSurvey.STATUS_VALIDADO,
        SiteSurvey.STATUS_APTO,
    ]
    surveys_qs = (
        SiteSurvey.for_user(user)
        .filter(status__in=process_statuses)
        .filter(parent_survey__isnull=True)
        .prefetch_related('cotizaciones', 'opciones_hijas__cotizaciones')
        .order_by('-updated_at', '-created_at')
    )

    base_count = surveys_qs.count()
    filters = {
        'q': '',
        'fecha': '',
    }

    if request is not None:
        filters['q'] = (request.GET.get('q') or '').strip()
        filters['fecha'] = (request.GET.get('fecha') or '').strip()

    if filters['q']:
        surveys_qs = surveys_qs.filter(
            Q(titulo_proyecto__icontains=filters['q']) |
            Q(cliente_nombre__icontains=filters['q'])
        )

    if filters['fecha']:
        surveys_qs = surveys_qs.filter(fecha=filters['fecha'])

    return {
        'role_label': ROLE_LABELS.get(user.role, 'Proyectista'),
        'project_surveys': surveys_qs,
        'project_surveys_count': surveys_qs.count(),
        'project_surveys_total_count': base_count,
        'project_survey_filters': filters,
        'project_survey_filters_active': bool(filters['q'] or filters['fecha']),
        'project_pending_reports': Report.pending_for_user(user).order_by(
            '-ultima_actividad', '-updated_at', '-created_at'
        )[:8],
    }


@login_required
def dashboard_index(request):
    if request.user.role == 'almacen':
        from django.shortcuts import redirect as warehouse_redirect
        return warehouse_redirect('warehouse')

    user = request.user
    if user.role in ['proyectistas', 'proyectista']:
        return render(request, 'dashboard/proyectista_dashboard.html', _proyectista_dashboard_context(user, request))
    if user.role not in ['admin', 'admin_ventas']:
        return render(request, 'dashboard/role_dashboard.html', _role_dashboard_context(user))

    now = timezone.now()
    cur_year = now.year
    cur_month = now.month
    if cur_month == 1:
        prev_month = 12
        prev_year = cur_year - 1
    else:
        prev_month = cur_month - 1
        prev_year = cur_year

    # Queries
    surveys_all = SiteSurvey.for_user(user)
    reports_all = Report.for_user(user)
    quotes_qs = _quotes_for_user(user)

    reports = reports_all.select_related('vehicle').order_by('-created_at')[:10]
    surveys = surveys_all.prefetch_related('cotizaciones').order_by('-created_at')[:10]
    dash_quotes = quotes_qs.select_related('site_survey', 'user').order_by('-created_at')[:10]

    # Metric counts & monthly growth
    surveys_count = surveys_all.count()
    surveys_cur_month = surveys_all.filter(created_at__year=cur_year, created_at__month=cur_month).count()
    surveys_prev_month = surveys_all.filter(created_at__year=prev_year, created_at__month=prev_month).count()
    if surveys_prev_month > 0:
        surveys_growth = round(((surveys_cur_month - surveys_prev_month) / surveys_prev_month) * 100)
    else:
        surveys_growth = 100 if surveys_cur_month > 0 else 0

    cotizaciones_count = quotes_qs.count()
    quotes_cur_month = quotes_qs.filter(created_at__year=cur_year, created_at__month=cur_month).count()
    quotes_prev_month = quotes_qs.filter(created_at__year=prev_year, created_at__month=prev_month).count()
    if quotes_prev_month > 0:
        quotes_growth = round(((quotes_cur_month - quotes_prev_month) / quotes_prev_month) * 100)
    else:
        quotes_growth = 100 if quotes_cur_month > 0 else 0

    reports_count = reports_all.count()
    reports_cur_month = reports_all.filter(created_at__year=cur_year, created_at__month=cur_month).count()
    reports_prev_month = reports_all.filter(created_at__year=prev_year, created_at__month=prev_month).count()
    if reports_prev_month > 0:
        reports_growth = round(((reports_cur_month - reports_prev_month) / reports_prev_month) * 100)
    else:
        reports_growth = 100 if reports_cur_month > 0 else 0

    # Financial quotes aggregation
    quotes_total_val = quotes_qs.aggregate(total=Sum('monto'))['total'] or 0
    quotes_approved_val = quotes_qs.filter(status=Cotizacion.STATUS_VALIDADA_ADMIN).aggregate(total=Sum('monto'))['total'] or 0

    # Users & Team
    UserModel = get_user_model()
    active_users_count = UserModel.objects.filter(is_active=True).count()
    team_proyectistas = UserModel.objects.filter(role__in=['proyectista', 'proyectistas'], is_active=True).count()
    team_cotizadores = UserModel.objects.filter(role='cotizadores', is_active=True).count()
    team_tecnicos = UserModel.objects.filter(role__in=['tecnico', 'tecnicos'], is_active=True).count()
    team_soporte = UserModel.objects.filter(role='soporte_tecnico', is_active=True).count()

    # Survey status distribution
    status_counts = {
        'apto': surveys_all.filter(status=SiteSurvey.STATUS_APTO).count(),
        'validado': surveys_all.filter(status=SiteSurvey.STATUS_VALIDADO).count(),
        'revision': surveys_all.filter(status=SiteSurvey.STATUS_REVISION).count(),
        'borrador': surveys_all.filter(status=SiteSurvey.STATUS_BORRADOR).count(),
        'rechazado': surveys_all.filter(status=SiteSurvey.STATUS_RECHAZADO).count(),
    }

    # Pipeline funnel stages (5 stages)
    soporte_revisados_count = surveys_all.filter(
        soporte_materiales_status__in=[
            SiteSurvey.SUPPORT_STATUS_REVISION,
            SiteSurvey.SUPPORT_STATUS_VALIDADO,
            SiteSurvey.SUPPORT_STATUS_CAMBIOS
        ]
    ).count()
    aptos_count = status_counts['apto']
    surveys_con_cotizacion_count = surveys_all.filter(cotizaciones__isnull=False).distinct().count()

    base_funnel = max(surveys_count, 1)
    funnel_stages = [
        {'id': 1, 'name': 'Levantamientos', 'count': surveys_count, 'pct': 100, 'color': '#3b82f6', 'icon': 'scan-search'},
        {'id': 2, 'name': 'Revisión Técnica', 'count': soporte_revisados_count, 'pct': min(100, round((soporte_revisados_count / base_funnel) * 100)), 'color': '#8b5cf6', 'icon': 'wrench'},
        {'id': 3, 'name': 'Aptos para Cotizar', 'count': aptos_count, 'pct': min(100, round((aptos_count / base_funnel) * 100)), 'color': '#06b6d4', 'icon': 'badge-check'},
        {'id': 4, 'name': 'Con Cotización', 'count': surveys_con_cotizacion_count, 'pct': min(100, round((surveys_con_cotizacion_count / base_funnel) * 100)), 'color': '#10b981', 'icon': 'receipt'},
        {'id': 5, 'name': 'Reportes Ejecutados', 'count': reports_count, 'pct': min(100, round((reports_count / base_funnel) * 100)), 'color': '#f59e0b', 'icon': 'file-check-2'},
    ]

    # NAS sync stats
    nas_synced_count = surveys_all.filter(nas_sync_status=SiteSurvey.NAS_SYNC_SYNCED).count()
    nas_pending_count = surveys_all.filter(nas_sync_status=SiteSurvey.NAS_SYNC_PENDING).count()
    nas_error_count = surveys_all.filter(nas_sync_status=SiteSurvey.NAS_SYNC_ERROR).count()

    # Pending quote surveys for urgent radar
    pending_quote_surveys = [
        survey for survey in surveys_all
        .filter(status=SiteSurvey.STATUS_APTO)
        .prefetch_related('cotizaciones')
        .order_by('status_updated_at', 'created_at')
        if not survey.has_cotizacion()
    ]

    # 6 Months historical data for charts
    MONTH_NAMES = ['Ene', 'Feb', 'Mar', 'Abr', 'May', 'Jun', 'Jul', 'Ago', 'Sep', 'Oct', 'Nov', 'Dic']
    chart_months = []
    for i in range(5, -1, -1):
        m = cur_month - i
        y = cur_year
        while m <= 0:
            m += 12
            y -= 1
        label = f"{MONTH_NAMES[m - 1]}"
        s_c = surveys_all.filter(created_at__year=y, created_at__month=m).count()
        q_c = quotes_qs.filter(created_at__year=y, created_at__month=m).count()
        r_c = reports_all.filter(created_at__year=y, created_at__month=m).count()
        chart_months.append({
            'label': label,
            'year': y,
            'surveys': s_c,
            'quotes': q_c,
            'reports': r_c,
            'total': s_c + q_c + r_c,
        })

    # Quote status distribution
    quote_status_counts = {
        'pendientes': quotes_qs.filter(status=Cotizacion.STATUS_PENDIENTE).count(),
        'validadas_admin': quotes_qs.filter(status=Cotizacion.STATUS_VALIDADA_ADMIN).count(),
        'validadas_proy': quotes_qs.filter(status=Cotizacion.STATUS_VALIDADA_PROYECTISTA).count(),
        'rechazadas': quotes_qs.filter(status__in=[Cotizacion.STATUS_RECHAZADA_ADMIN, Cotizacion.STATUS_RECHAZADA_PROYECTISTA]).count(),
    }

    context = {
        'reports': reports,
        'surveys': surveys,
        'dash_quotes': dash_quotes,
        'reports_count': reports_count,
        'surveys_count': surveys_count,
        'cotizaciones_count': cotizaciones_count,
        'active_users_count': active_users_count,
        'surveys_growth': surveys_growth,
        'quotes_growth': quotes_growth,
        'reports_growth': reports_growth,
        'quotes_total_val': quotes_total_val,
        'quotes_approved_val': quotes_approved_val,
        'team_proyectistas': team_proyectistas,
        'team_cotizadores': team_cotizadores,
        'team_tecnicos': team_tecnicos,
        'team_soporte': team_soporte,
        'status_counts': status_counts,
        'status_counts_json': json.dumps(status_counts),
        'funnel_stages': funnel_stages,
        'nas_synced_count': nas_synced_count,
        'nas_pending_count': nas_pending_count,
        'nas_error_count': nas_error_count,
        'pending_quote_surveys': pending_quote_surveys[:8],
        'pending_quote_count': len(pending_quote_surveys),
        'chart_months': chart_months,
        'chart_months_json': json.dumps(chart_months),
        'quote_status_counts': quote_status_counts,
    }
    return render(request, 'dashboard/dashboard.html', context)



@login_required
def mapa_index(request):
    user = request.user
    
    # Fetch reports with coordinates
    reports_qs = Report.for_user(user).filter(lat__isnull=False, lng__isnull=False)
    reports_list = []
    for r in reports_qs:
        reports_list.append({
            'id': r.id,
            'cliente': r.cliente,
            'direccion': r.direccion,
            'fecha': r.fecha.isoformat() if r.fecha else '',
            'lat': float(r.lat),
            'lng': float(r.lng),
            'tipo_servicio': r.tipo_servicio,
            'type': 'reporte',
            'titulo': r.cliente
        })
        
    # Fetch surveys with coordinates
    surveys_qs = SiteSurvey.for_user(user).filter(lat__isnull=False, lng__isnull=False)
    surveys_list = []
    for s in surveys_qs:
        surveys_list.append({
            'id': s.id,
            'cliente': s.cliente_nombre,
            'direccion': s.cliente_direccion,
            'fecha': s.fecha.isoformat() if s.fecha else '',
            'lat': float(s.lat),
            'lng': float(s.lng),
            'proyectista': s.proyectista,
            'type': 'survey',
            'titulo': s.cliente_nombre
        })
        
    map_locations = reports_list + surveys_list
    
    return render(request, 'mapa/index.html', {
        'mapLocations': map_locations,
        'mapLocationsJson': json.dumps(map_locations)
    })


@login_required
def notification_open(request, pk):
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    target_type = notification.target_type
    target_id = notification.target_id
    link_url = notification.link_url
    notification.delete()

    if target_type == 'site_survey' and target_id:
        has_access = SiteSurvey.for_user(request.user).filter(pk=target_id).exists()
        if not has_access:
            messages.warning(request, 'Ese Site Survey ya no esta disponible para tu usuario.')
            return redirect('site_survey.index')

        edit_link = f'/site-survey/{target_id}/edit/'
        if link_url and link_url.startswith(edit_link):
            if request.user.role not in ['admin', 'proyectistas', 'proyectista', 'soporte_tecnico']:
                if request.user.role == 'cotizadores':
                    survey = SiteSurvey.objects.filter(pk=target_id).first()
                    if survey and survey.status == SiteSurvey.STATUS_APTO:
                        return redirect(f'/cotizaciones/create/?site_survey_id={survey.id}')
                    return redirect(f'/site-survey/{target_id}/seguimiento/')
                messages.warning(request, 'Tu rol no permite editar Site Surveys.')
                return redirect('dashboard')

    if target_type == 'reporte' and target_id:
        has_access = Report.for_user(request.user).filter(pk=target_id).exists()
        if not has_access:
            messages.warning(request, 'Ese reporte ya no esta disponible para tu usuario.')
            return redirect('reportes.index')

        if (
            link_url
            and '/monitor/' in link_url
            and request.user.role in ['admin', 'admin_ventas', 'soporte_tecnico']
        ):
            return redirect('reportes.live_monitor', pk=target_id)
        return redirect('reportes.edit', pk=target_id)

    return redirect(link_url or 'dashboard')


@login_required
def notifications_mark_all_read(request):
    if request.method == 'POST':
        Notification.objects.filter(recipient=request.user).delete()
    return redirect(request.META.get('HTTP_REFERER') or 'dashboard')


@login_required
def notifications_index(request):
    status_filter = (request.GET.get('status') or 'all').strip().lower()
    category_filter = (request.GET.get('category') or '').strip()

    qs = (
        Notification.objects
        .select_related('actor')
        .filter(recipient=request.user)
        .order_by('-created_at')
    )
    if status_filter == 'unread':
        qs = qs.filter(read_at__isnull=True)
    elif status_filter == 'read':
        qs = qs.filter(read_at__isnull=False)
    if category_filter:
        qs = qs.filter(category=category_filter)

    items = []
    for item in qs[:200]:
        items.append({
            'obj': item,
            'actor_name': (getattr(item.actor, 'name', '') or getattr(item.actor, 'username', '') or '') if item.actor else '',
            'actor_role': role_label(item.actor) if item.actor else '',
            'category_label': category_label(item.category),
            'open_url': reverse('notifications.open', args=[item.id]),
        })

    unread_count = Notification.objects.filter(
        recipient=request.user,
        read_at__isnull=True,
    ).count()
    categories = [
        {'key': key, 'label': label}
        for key, label in CATEGORY_LABELS.items()
    ]
    return render(request, 'dashboard/notifications.html', {
        'notification_items': items,
        'status_filter': status_filter,
        'category_filter': category_filter,
        'categories': categories,
        'unread_count': unread_count,
    })


@login_required
def notifications_feed(request):
    latest_id = request.GET.get('after')
    include_read = request.GET.get('include_read') in ('1', 'true', 'yes')
    notifications = (
        Notification.objects
        .select_related('actor')
        .filter(recipient=request.user)
        .order_by('-created_at')
    )
    if not include_read:
        notifications = notifications.filter(read_at__isnull=True)

    if latest_id:
        try:
            notifications = notifications.filter(id__gt=int(latest_id))
        except (TypeError, ValueError):
            pass

    items = [
        serialize_notification(item, link_url=reverse('notifications.open', args=[item.id]))
        for item in notifications[:15]
    ]

    return JsonResponse({
        'unread_count': Notification.objects.filter(
            recipient=request.user,
            read_at__isnull=True,
        ).count(),
        'notifications': items,
    })


def notification_service_worker(request):
    script = r'''
const GDS_REPORT_CACHE = "gds-report-offline-v1";

self.addEventListener("install", function(event) {
  self.skipWaiting();
});

self.addEventListener("activate", function(event) {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", function(event) {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  const isStatic = url.origin === self.location.origin && url.pathname.startsWith("/static/");
  const isExternalAsset = ["unpkg.com", "fonts.googleapis.com", "fonts.gstatic.com"].includes(url.hostname);
  const isReportEdit = url.origin === self.location.origin
    && /^\/reportes\/\d+\/edit\/$/.test(url.pathname);

  if (isStatic || isExternalAsset) {
    event.respondWith(
      caches.match(request).then(function(cached) {
        return cached || fetch(request).then(function(response) {
          if (response.ok || response.type === "opaque") {
            const copy = response.clone();
            caches.open(GDS_REPORT_CACHE).then(cache => cache.put(request, copy));
          }
          return response;
        });
      })
    );
    return;
  }

  if (isReportEdit && request.mode === "navigate") {
    event.respondWith(
      fetch(request).then(function(response) {
        if (response.ok) {
          const copy = response.clone();
          caches.open(GDS_REPORT_CACHE).then(cache => cache.put(request, copy));
        }
        return response;
      }).catch(function() {
        return caches.match(request).then(function(cached) {
          return cached || new Response("Esta pantalla todavía no está disponible sin conexión.", {
            status: 503,
            headers: { "Content-Type": "text/plain; charset=utf-8" }
          });
        });
      })
    );
  }
});

self.addEventListener("message", function(event) {
  const data = event.data || {};
  if (data.type !== "GDS_CACHE_REPORT" || !data.url) return;
  event.waitUntil(
    caches.open(GDS_REPORT_CACHE).then(async function(cache) {
      const response = await fetch(data.url, { credentials: "same-origin" });
      if (response.ok) await cache.put(data.url, response);
      for (const asset of (data.assets || [])) {
        try {
          const assetResponse = await fetch(asset, { credentials: "same-origin" });
          if (assetResponse.ok || assetResponse.type === "opaque") await cache.put(asset, assetResponse);
        } catch (error) {
          // One optional asset must not prevent the report page from being cached.
        }
      }
    })
  );
});

self.addEventListener("notificationclick", function(event) {
  event.notification.close();
  const url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(
    clients.matchAll({ type: "window", includeUncontrolled: true }).then(function(clientList) {
      for (const client of clientList) {
        if ("focus" in client) {
          client.navigate(url);
          return client.focus();
        }
      }
      if (clients.openWindow) return clients.openWindow(url);
    })
  );
});
'''
    response = HttpResponse(script, content_type='application/javascript')
    response['Service-Worker-Allowed'] = '/'
    response['Cache-Control'] = 'no-cache'
    return response
