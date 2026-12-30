"""Live field-mode start, GPS tracking, collaborative autosave, and monitor for Site Surveys."""
import math
import uuid
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from dashboard.models import SiteSurvey, SiteSurveyGPSPing
from dashboard.notifications import notify_users, users_by_role
from site_survey.views import _can_monitor_site_survey, _is_project_owner
from .modules import surveys_for
from .views import body, endpoint, error, reply


def _can_drive_survey_live(user, survey):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.role == 'admin':
        return True
    return _is_project_owner(user, survey)


@endpoint('POST', authenticated=True)
def start(request, pk):
    user = request.mobile_user
    with transaction.atomic():
        survey = SiteSurvey.objects.select_for_update().filter(pk=pk).first()
        if not survey or not surveys_for(user).filter(pk=pk).exists():
            return error('not_found', 404)
        if not _can_drive_survey_live(user, survey):
            return error('forbidden', 403)
        now = timezone.now()
        was_active = survey.en_campo
        if not survey.inicio_campo:
            survey.inicio_campo = now
        survey.en_campo = True
        survey.ultima_actividad = now
        survey.save(update_fields=['en_campo', 'inicio_campo', 'ultima_actividad', 'updated_at'])

    if not was_active:
        notify_users(
            users_by_role('admin', 'admin_ventas'),
            title=f'Levantamiento en campo #{survey.id}',
            body=f'{user.name} inició levantamiento en campo para {survey.cliente_nombre or survey.titulo_proyecto or "un sitio"}.',
            link_url=f'/site-survey/{survey.id}/monitor/',
            level='info',
            category='levantamientos',
            target_type='levantamiento',
            target_id=survey.id,
            actor=user,
        )
    return reply({
        'status': 'ok',
        'id': survey.pk,
        'en_campo': survey.en_campo,
        'inicio_campo': survey.inicio_campo,
    })


@endpoint('POST', authenticated=True)
def stop(request, pk):
    user = request.mobile_user
    with transaction.atomic():
        survey = SiteSurvey.objects.select_for_update().filter(pk=pk).first()
        if not survey or not surveys_for(user).filter(pk=pk).exists():
            return error('not_found', 404)
        if not _can_drive_survey_live(user, survey):
            return error('forbidden', 403)
        survey.en_campo = False
        survey.ultima_actividad = timezone.now()
        survey.save(update_fields=['en_campo', 'ultima_actividad', 'updated_at'])
    return reply({'status': 'ok', 'id': survey.pk, 'en_campo': False})


@endpoint('POST', authenticated=True)
def track(request, pk):
    user = request.mobile_user
    data = body(request)
    try:
        points = data.get('points', [])
        if not isinstance(points, list) or len(points) > 20:
            raise ValueError
        now = timezone.now()
        parsed = []
        for p in points:
            event = str(uuid.UUID(p['event_id']))
            dt = parse_datetime(p['captured_at'])
            lat, lng = float(p['lat']), float(p['lng'])
            acc = float(p['accuracy']) if p.get('accuracy') is not None else None
            if not dt or timezone.is_naive(dt) or not now - timedelta(days=7) <= dt <= now + timedelta(minutes=2):
                raise ValueError
            if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (acc is not None and (not math.isfinite(acc) or acc < 0)):
                raise ValueError
            parsed.append((event, dt, lat, lng, acc))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError):
        return error('invalid_tracking', 400)

    with transaction.atomic():
        survey = SiteSurvey.objects.select_for_update().filter(pk=pk).first()
        if not survey or not surveys_for(user).filter(pk=pk).exists():
            return error('not_found', 404)
        if not _can_drive_survey_live(user, survey) or not survey.en_campo:
            return error('tracking_not_allowed', 403)

        ack = []
        for event, dt, lat, lng, acc in parsed:
            if not SiteSurveyGPSPing.objects.filter(event_id=event).exists():
                SiteSurveyGPSPing.objects.create(
                    site_survey=survey,
                    user=user,
                    event_id=event,
                    lat=lat,
                    lng=lng,
                    accuracy=acc,
                    captured_at=dt,
                )
            ack.append(event)

        updates = {'ultima_actividad': now}
        latest = survey.gps_pings.order_by('-captured_at', '-created_at').first()
        if latest and survey.lat is None and survey.lng is None:
            updates.update(lat=latest.lat, lng=latest.lng)
        SiteSurvey.objects.filter(pk=pk).update(**updates)
        return reply({'status': 'ok', 'accepted': ack})


@endpoint('POST', authenticated=True)
def autosave(request, pk):
    user = request.mobile_user
    data = body(request)
    allowed = {
        'titulo_proyecto': 255,
        'cliente_nombre': 255,
        'cliente_direccion': 1500,
        'cliente_telefono': 255,
        'cliente_contacto': 255,
        'ciudad': 255,
        'area': 255,
        'descripcion': 8000,
        'materiales_sugeridos': 8000,
        'servicios_propuestos': 8000,
    }
    with transaction.atomic():
        survey = SiteSurvey.objects.select_for_update().filter(pk=pk).first()
        if not survey or not surveys_for(user).filter(pk=pk).exists():
            return error('not_found', 404)
        if not _can_drive_survey_live(user, survey) or not survey.is_editable():
            return error('forbidden', 403)
        changed = []
        for key, max_len in allowed.items():
            if key in data:
                val = str(data.get(key) or '').strip()[:max_len]
                setattr(survey, key, val or None)
                changed.append(key)
        if changed:
            survey.ultima_actividad = timezone.now()
            changed.extend(['ultima_actividad', 'updated_at'])
            survey.save(update_fields=list(dict.fromkeys(changed)))
    return reply({'status': 'ok', 'id': survey.pk, 'updated_at': survey.updated_at})


@endpoint('GET', authenticated=True)
def monitor(request, pk):
    user = request.mobile_user
    survey = surveys_for(user).filter(pk=pk).first()
    if not survey:
        return error('not_found', 404)
    if not _can_monitor_site_survey(user, survey):
        return error('forbidden', 403)
    points = list(
        survey.gps_pings.order_by('-captured_at', '-id').values('lat', 'lng', 'captured_at', 'created_at', 'user__name')[:200]
    )
    points.reverse()
    return reply({
        'id': survey.pk,
        'titulo_proyecto': survey.titulo_proyecto or '',
        'cliente_nombre': survey.cliente_nombre or '',
        'cliente_direccion': survey.cliente_direccion or '',
        'ciudad': survey.ciudad or '',
        'proyectista': survey.proyectista or '',
        'en_campo': survey.en_campo,
        'ultima_actividad': survey.ultima_actividad,
        'descripcion': survey.descripcion or '',
        'materiales_sugeridos': survey.materiales_sugeridos or '',
        'servicios_propuestos': survey.servicios_propuestos or '',
        'points': points,
        'photos_count': survey.photos.filter(descartada=False).count(),
        'diagrams_count': survey.diagrams.count(),
    })
