"""Live field-mode start, GPS tracking, collaborative autosave, and monitor for Site Surveys."""
import math
import uuid
from datetime import timedelta
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime, parse_time
from PIL import Image
import io
from dashboard.models import SiteSurvey, SiteSurveyGPSPing, SiteSurveyPhoto, SiteSurveyActivity
from dashboard.notifications import notify_users, users_by_role
from site_survey.views import _can_monitor_site_survey, _is_project_owner
from .models import AdminActionReceipt11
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
        changed = ['en_campo', 'ultima_actividad', 'updated_at']
        if not survey.inicio_campo:
            survey.inicio_campo = now
            changed.append('inicio_campo')
        if survey.fin_campo is not None:
            survey.fin_campo = None
            changed.append('fin_campo')
        survey.en_campo = True
        survey.ultima_actividad = now
        survey.save(update_fields=changed)

    if not was_active:
        notify_users(
            users_by_role('admin', 'admin_ventas'),
            title=f'Salida de oficina · Levantamiento #{survey.id}',
            body=f'{user.name} salió de oficina hacia {survey.cliente_nombre or survey.titulo_proyecto or "un sitio"}.',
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
        'fin_campo': survey.fin_campo,
        'hora_inicio': survey.hora_inicio.strftime('%H:%M') if survey.hora_inicio else '',
        'hora_fin': survey.hora_fin.strftime('%H:%M') if survey.hora_fin else '',
    })


@endpoint('POST', authenticated=True)
def checkpoint(request, pk):
    user = request.mobile_user
    data = body(request)
    stage = str(data.get('stage') or '').strip()
    if stage not in ('arrived_site', 'left_site'):
        return error('invalid_stage', 400)

    with transaction.atomic():
        survey = SiteSurvey.objects.select_for_update().filter(pk=pk).first()
        if not survey or not surveys_for(user).filter(pk=pk).exists():
            return error('not_found', 404)
        if not _can_drive_survey_live(user, survey):
            return error('forbidden', 403)
        now = timezone.now()
        local_now = timezone.localtime(now)
        changed = ['ultima_actividad', 'updated_at']
        if stage == 'arrived_site':
            survey.hora_inicio = local_now.time().replace(tzinfo=None, microsecond=0)
            changed.append('hora_inicio')
            if not survey.fecha:
                survey.fecha = local_now.date()
                changed.append('fecha')
        else:
            survey.hora_fin = local_now.time().replace(tzinfo=None, microsecond=0)
            changed.append('hora_fin')
        survey.ultima_actividad = now
        survey.save(update_fields=changed)
    return reply({
        'status': 'ok',
        'id': survey.pk,
        'hora_inicio': survey.hora_inicio.strftime('%H:%M') if survey.hora_inicio else '',
        'hora_fin': survey.hora_fin.strftime('%H:%M') if survey.hora_fin else '',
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
        now = timezone.now()
        survey.en_campo = False
        survey.fin_campo = now
        survey.ultima_actividad = now
        survey.save(update_fields=['en_campo', 'fin_campo', 'ultima_actividad', 'updated_at'])
    return reply({
        'status': 'ok',
        'id': survey.pk,
        'en_campo': False,
        'fin_campo': survey.fin_campo,
        'hora_fin': survey.hora_fin.strftime('%H:%M') if survey.hora_fin else '',
    })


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
        if 'fecha' in data:
            raw_d = str(data.get('fecha') or '').strip()[:10]
            if not raw_d:
                survey.fecha = None
                changed.append('fecha')
            else:
                parsed_d = parse_date(raw_d)
                if parsed_d:
                    survey.fecha = parsed_d
                    changed.append('fecha')
        for tkey in ('hora_inicio', 'hora_fin'):
            if tkey in data:
                raw_t = str(data.get(tkey) or '').strip()[:16]
                if not raw_t:
                    setattr(survey, tkey, None)
                    changed.append(tkey)
                else:
                    parsed_t = parse_time(raw_t)
                    if parsed_t and not parsed_t.tzinfo:
                        setattr(survey, tkey, parsed_t)
                        changed.append(tkey)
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
        'inicio_campo': survey.inicio_campo,
        'fin_campo': survey.fin_campo,
        'hora_inicio': survey.hora_inicio.strftime('%H:%M') if survey.hora_inicio else '',
        'hora_fin': survey.hora_fin.strftime('%H:%M') if survey.hora_fin else '',
        'ultima_actividad': survey.ultima_actividad,
        'descripcion': survey.descripcion or '',
        'materiales_sugeridos': survey.materiales_sugeridos or '',
        'servicios_propuestos': survey.servicios_propuestos or '',
        'points': points,
        'photos_count': survey.photos.filter(descartada=False).count(),
        'diagrams_count': survey.diagrams.count(),
    })


@endpoint('POST', authenticated=True)
def live_photo(request, pk):
    user = request.mobile_user
    f = request.FILES.get('archivo')
    try:
        event = str(uuid.UUID(request.POST.get('event_id', '')))
        description = str(request.POST.get('description', '') or '').strip()[:4000]
        categoria = str(request.POST.get('categoria', '') or '').strip()[:120]
        if not f or not 0 < f.size <= 8 * 1024 * 1024:
            raise ValueError
        raw = f.read()
        with Image.open(io.BytesIO(raw)) as im:
            if im.width * im.height > 20_000_000 or im.format not in ('JPEG', 'PNG', 'WEBP'):
                raise ValueError
            im.thumbnail((2400, 2400))
            out = io.BytesIO()
            im.convert('RGB').save(out, format='JPEG', quality=90)
            raw = out.getvalue()
    except Exception:
        return error('invalid_photo', 400)

    with transaction.atomic():
        survey = SiteSurvey.objects.select_for_update().filter(pk=pk).first()
        if not survey or not surveys_for(user).filter(pk=pk).exists():
            return error('not_found', 404)
        if not _can_drive_survey_live(user, survey) or not survey.is_editable():
            return error('forbidden', 403)
        prior = AdminActionReceipt11.objects.filter(event_id=event).first()
        if prior:
            if (prior.actor_id, prior.module, prior.target_id, prior.action) != (
                user.pk, 'levantamientos', pk, 'live_photo'
            ):
                return error('event_conflict', 409)
            return reply(prior.result)

        saved = default_storage.save(f'site-surveys/mobile12/{pk}/{event}.jpg', ContentFile(raw))
        photo = SiteSurveyPhoto.objects.create(
            site_survey=survey,
            path=saved,
            descripcion=description,
            categoria=categoria or None,
            user=user,
        )
        survey.ultima_actividad = timezone.now()
        survey.save(update_fields=['ultima_actividad', 'updated_at'])
        SiteSurveyActivity.objects.create(site_survey=survey, user=user, event='updated', field='photos')
        result = {'status': 'ok', 'id': pk, 'photo_id': photo.pk}
        AdminActionReceipt11.objects.create(
            event_id=event,
            actor=user,
            module='levantamientos',
            target_id=pk,
            action='live_photo',
            result=result,
        )
    return reply(result)
