from django.core.exceptions import ValidationError
from django.core.paginator import EmptyPage, Paginator
from django.db.models import Prefetch
from django.db.models import Q
from django.http import JsonResponse
from django.utils.dateparse import parse_date, parse_datetime
from django.views.decorators.http import require_GET

from dashboard.models import Cotizacion, Report, ReporteVisita, SiteSurvey
from .auth import require_api_token
from .serializers import (
    quote_site_survey_summary,
    pending_service_visit_summary,
    report_location,
    report_summary,
    site_survey_entrada_payload,
    site_survey_location,
    site_survey_summary,
)


MAX_LIMIT = 100
DEFAULT_LIMIT = 25


def _positive_int(value, default, maximum=None):
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    if parsed < 1:
        return default
    if maximum:
        return min(parsed, maximum)
    return parsed


def _parse_updated_after(value):
    if not value:
        return None
    parsed = parse_datetime(value)
    if parsed:
        return parsed
    parsed_date = parse_date(value)
    if parsed_date:
        return parsed_date
    raise ValidationError('updated_after debe tener formato ISO, por ejemplo 2026-07-16 o 2026-07-16T12:30:00.')


def _paginate(request, queryset, serializer):
    limit = _positive_int(request.GET.get('limit'), DEFAULT_LIMIT, MAX_LIMIT)
    page_number = _positive_int(request.GET.get('page'), 1)
    paginator = Paginator(queryset, limit)

    try:
        page = paginator.page(page_number)
    except EmptyPage:
        page = paginator.page(paginator.num_pages or 1)

    return {
        'success': True,
        'pagination': {
            'page': page.number,
            'limit': limit,
            'total_pages': paginator.num_pages,
            'total_items': paginator.count,
            'has_next': page.has_next(),
            'has_previous': page.has_previous(),
        },
        'data': [serializer(item) for item in page.object_list],
    }


def _site_surveys_queryset(request):
    qs = SiteSurvey.objects.order_by('-updated_at', '-id')

    status = request.GET.get('status')
    if status:
        statuses = [item.strip() for item in status.split(',') if item.strip()]
        qs = qs.filter(status__in=statuses)

    cliente = request.GET.get('cliente')
    if cliente:
        qs = qs.filter(cliente_nombre__icontains=cliente)

    ciudad = request.GET.get('ciudad')
    if ciudad:
        qs = qs.filter(ciudad__icontains=ciudad)

    updated_after = _parse_updated_after(request.GET.get('updated_after'))
    if updated_after:
        qs = qs.filter(updated_at__gte=updated_after)

    return qs


def _reports_queryset(request):
    qs = Report.objects.select_related('vehicle').order_by('-updated_at', '-id')

    cliente = request.GET.get('cliente')
    if cliente:
        qs = qs.filter(cliente__icontains=cliente)

    tipo_servicio = request.GET.get('tipo_servicio')
    if tipo_servicio:
        qs = qs.filter(tipo_servicio__icontains=tipo_servicio)

    updated_after = _parse_updated_after(request.GET.get('updated_after'))
    if updated_after:
        qs = qs.filter(updated_at__gte=updated_after)

    return qs


def _pending_service_visits_queryset(request):
    qs = (
        ReporteVisita.objects
        .select_related('reporte__vehicle', 'conductor')
        .filter(
            reporte__status__in=(Report.STATUS_ASIGNADO, Report.STATUS_EN_PROGRESO),
            estado_documentacion__in=(
                ReporteVisita.ESTADO_PENDIENTE,
                ReporteVisita.ESTADO_EN_PROGRESO,
            ),
        )
        .order_by('fecha', 'hora_inicio', 'id')
    )

    driver_id = request.GET.get('driver_id')
    if driver_id:
        try:
            qs = qs.filter(conductor_id=int(driver_id))
        except (TypeError, ValueError):
            raise ValidationError('driver_id debe ser un identificador numerico.')

    status = request.GET.get('status')
    if status:
        statuses = [item.strip() for item in status.split(',') if item.strip()]
        valid_statuses = {
            ReporteVisita.ESTADO_PENDIENTE,
            ReporteVisita.ESTADO_EN_PROGRESO,
        }
        if not statuses or any(item not in valid_statuses for item in statuses):
            raise ValidationError('status solo admite pendiente o en_progreso.')
        qs = qs.filter(estado_documentacion__in=statuses)

    scheduled_from = request.GET.get('scheduled_from')
    if scheduled_from:
        parsed_from = parse_date(scheduled_from)
        if not parsed_from:
            raise ValidationError('scheduled_from debe tener formato YYYY-MM-DD.')
        qs = qs.filter(fecha__gte=parsed_from)

    scheduled_to = request.GET.get('scheduled_to')
    if scheduled_to:
        parsed_to = parse_date(scheduled_to)
        if not parsed_to:
            raise ValidationError('scheduled_to debe tener formato YYYY-MM-DD.')
        qs = qs.filter(fecha__lte=parsed_to)

    updated_after = _parse_updated_after(request.GET.get('updated_after'))
    if updated_after:
        qs = qs.filter(Q(updated_at__gte=updated_after) | Q(reporte__updated_at__gte=updated_after))

    return qs


def _truthy(value):
    return str(value or '').strip().lower() in ('1', 'true', 'yes', 'si', 'sí')


def _quote_site_surveys_queryset(request):
    quotes = Cotizacion.objects.order_by('-created_at', '-id')
    qs = (
        SiteSurvey.objects
        .filter(status=SiteSurvey.STATUS_APTO)
        .prefetch_related(Prefetch('cotizaciones', queryset=quotes))
        .prefetch_related('photos')
        .order_by('-status_updated_at', '-updated_at', '-id')
    )

    cotizador = request.GET.get('cotizador')
    if cotizador:
        qs = qs.filter(cotizador_nombre__icontains=cotizador.strip())

    cliente = request.GET.get('cliente')
    if cliente:
        qs = qs.filter(cliente_nombre__icontains=cliente)

    ciudad = request.GET.get('ciudad')
    if ciudad:
        qs = qs.filter(ciudad__icontains=ciudad)

    updated_after = _parse_updated_after(request.GET.get('updated_after'))
    if updated_after:
        qs = qs.filter(updated_at__gte=updated_after)

    if _truthy(request.GET.get('pending_only')):
        qs = qs.filter(cotizaciones__isnull=True)

    return qs.distinct()


@require_GET
@require_api_token
def health(request):
    return JsonResponse({
        'success': True,
        'service': 'GDS External API',
        'version': 'v1',
    })


@require_GET
@require_api_token
def site_surveys_list(request):
    try:
        return JsonResponse(_paginate(request, _site_surveys_queryset(request), site_survey_summary))
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)


@require_GET
@require_api_token
def site_survey_detail(request, pk):
    try:
        survey = _site_surveys_queryset(request).get(pk=pk)
    except SiteSurvey.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'not_found', 'message': 'Site survey no encontrado.'}, status=404)
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)

    return JsonResponse({'success': True, 'data': site_survey_summary(survey)})


@require_GET
@require_api_token
def quote_site_surveys_list(request):
    try:
        return JsonResponse(_paginate(request, _quote_site_surveys_queryset(request), quote_site_survey_summary))
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)


@require_GET
@require_api_token
def quote_site_survey_detail(request, pk):
    try:
        survey = _quote_site_surveys_queryset(request).get(pk=pk)
    except SiteSurvey.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'not_found', 'message': 'Site survey apto para cotizar no encontrado.'}, status=404)
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)

    return JsonResponse({'success': True, 'data': quote_site_survey_summary(survey)})


@require_GET
@require_api_token
def quote_site_surveys_entrada_list(request):
    try:
        return JsonResponse(_paginate(
            request,
            _quote_site_surveys_queryset(request),
            lambda survey: site_survey_entrada_payload(survey, request),
        ))
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)


@require_GET
@require_api_token
def quote_site_survey_entrada_detail(request, pk):
    try:
        survey = _quote_site_surveys_queryset(request).get(pk=pk)
    except SiteSurvey.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'not_found', 'message': 'Site survey apto para cotizar no encontrado.'}, status=404)
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)

    return JsonResponse({'success': True, 'data': site_survey_entrada_payload(survey, request)})


@require_GET
@require_api_token
def reports_list(request):
    try:
        return JsonResponse(_paginate(request, _reports_queryset(request), report_summary))
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)


@require_GET
@require_api_token
def pending_services_list(request):
    try:
        return JsonResponse(_paginate(
            request,
            _pending_service_visits_queryset(request),
            pending_service_visit_summary,
        ))
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)


@require_GET
@require_api_token
def report_detail(request, pk):
    try:
        report = _reports_queryset(request).get(pk=pk)
    except Report.DoesNotExist:
        return JsonResponse({'success': False, 'error': 'not_found', 'message': 'Reporte no encontrado.'}, status=404)
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)

    return JsonResponse({'success': True, 'data': report_summary(report)})


@require_GET
@require_api_token
def search(request):
    term = request.GET.get('q', '').strip()
    if not term:
        return JsonResponse({'success': False, 'error': 'missing_query', 'message': 'Envia el parametro q.'}, status=400)

    site_surveys = SiteSurvey.objects.filter(
        Q(cliente_nombre__icontains=term) |
        Q(titulo_proyecto__icontains=term) |
        Q(cliente_direccion__icontains=term) |
        Q(ciudad__icontains=term)
    ).order_by('-updated_at', '-id')[:20]

    reports = Report.objects.select_related('vehicle').filter(
        Q(cliente__icontains=term) |
        Q(direccion__icontains=term) |
        Q(tipo_servicio__icontains=term)
    ).order_by('-updated_at', '-id')[:20]

    return JsonResponse({
        'success': True,
        'data': {
            'site_surveys': [site_survey_summary(item) for item in site_surveys],
            'reports': [report_summary(item) for item in reports],
        },
    })


@require_GET
@require_api_token
def external_locations(request):
    try:
        updated_after = _parse_updated_after(request.GET.get('updated_after'))
    except ValidationError as exc:
        return JsonResponse({'success': False, 'error': 'invalid_filter', 'message': str(exc)}, status=400)

    source = request.GET.get('source', 'all').strip().lower()
    limit = _positive_int(request.GET.get('limit'), 500, 1000)

    data = []

    if source in ('all', 'site_surveys', 'site-surveys', 'surveys'):
        surveys = SiteSurvey.objects.all()
        if updated_after:
            surveys = surveys.filter(updated_at__gte=updated_after)
        surveys = surveys.order_by('-updated_at', '-id')[:limit]
        data.extend(site_survey_location(item) for item in surveys)

    if source in ('all', 'reports', 'reportes'):
        reports = Report.objects.all()
        if updated_after:
            reports = reports.filter(updated_at__gte=updated_after)
        reports = reports.order_by('-updated_at', '-id')[:limit]
        data.extend(report_location(item) for item in reports)

    data.sort(key=lambda item: item.get('updated_at') or '', reverse=True)

    return JsonResponse({
        'success': True,
        'count': len(data),
        'data': data[:limit],
    })
