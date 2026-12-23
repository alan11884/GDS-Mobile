"""Native mobile read models and narrow, version-checked offline note updates."""
import uuid
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.contrib.auth import get_user_model
from django.utils import timezone
from dashboard.models import (Report, ReportOfflineEvent, ReporteVisita, SiteSurvey, Cotizacion,
    ReportTechnicalMemory, ReporteFotografico, Notification)
from .views import endpoint, reply, error, body, report_scope, assignment_keys, normalize_assignment


def unique_keys(user):
    keys = {normalize_assignment(x) for x in (user.name,user.username,user.email)} - {''}
    for row in get_user_model().objects.exclude(pk=user.pk).values_list('name','username','email').iterator():
        keys.difference_update(normalize_assignment(x) for x in row)
    return keys


def surveys_for(user):
    role = user.role
    if role in ('admin','admin_ventas','soporte_tecnico'):
        return SiteSurvey.for_user(user)
    keys = unique_keys(user)
    if role in ('tecnicos','tecnico'):
        ids = [pk for pk,a,b in SiteSurvey.objects.values_list('pk','tecnico_nombre','personal_ejecucion').iterator() if keys & (assignment_keys(a)|assignment_keys(b))]
        return SiteSurvey.objects.filter(pk__in=ids)
    if role == 'cotizadores':
        ids = [pk for pk,n in SiteSurvey.objects.values_list('pk','cotizador_nombre').iterator() if normalize_assignment(n) in keys]
        return SiteSurvey.objects.filter(Q(pk__in=ids)|Q(cotizador_asignado=user)|Q(status=SiteSurvey.STATUS_APTO))
    if role in ('proyectistas','proyectista'):
        ids = [pk for pk,*names in SiteSurvey.objects.values_list('pk','proyectista','elaboro_proyectista','elaboro_nombre').iterator() if keys & {normalize_assignment(n) for n in names}]
        return SiteSurvey.objects.filter(pk__in=ids)
    return SiteSurvey.objects.none()


def quotes_for(user):
    if user.role in ('admin','admin_ventas'): return Cotizacion.objects.all()
    if user.role == 'cotizadores':
        keys = unique_keys(user)
        ids = [pk for pk,n in SiteSurvey.objects.values_list('pk','cotizador_nombre').iterator() if normalize_assignment(n) in keys]
        return Cotizacion.objects.filter(Q(user=user)|Q(site_survey__cotizador_asignado=user)|Q(site_survey_id__in=ids))
    if user.role in ('proyectistas','proyectista','tecnicos','tecnico'):
        return Cotizacion.objects.filter(site_survey__in=surveys_for(user))
    return Cotizacion.objects.none()


def catalog(user):
    r = report_scope(user)
    own = Q(created_by=user)
    all_or_own = Q() if user.role == 'admin' else own
    return {
        **({'service_forms': (r, ('id',))} if user.role in ('tecnico','tecnicos') else {}),
        'levantamientos': (surveys_for(user), ('id','titulo_proyecto','cliente_nombre','status','fecha','proyectista','tecnico_nombre','cotizador_nombre','cotizador_asignado_id','soporte_materiales_status','updated_at')),
        'cotizaciones': (quotes_for(user), ('id','site_survey_id','archivo_nombre','monto','status','observaciones_proyectista','observaciones_admin','created_at','updated_at')),
        'visitas': (ReporteVisita.objects.filter(reporte__in=r), ('id','reporte_id','fecha','hora_inicio','hora_fin','estado_documentacion','fecha_real','hora_inicio_real','hora_fin_real')),
        'fotograficos': (ReporteFotografico.objects.filter(all_or_own), ('id','cliente','servicio','fecha','introduccion','updated_at')),
        'memorias': (ReportTechnicalMemory.objects.filter(all_or_own), ('id','project_name','client_name','service_type','service_date','objective','updated_at')),
        'notificaciones': (Notification.objects.filter(recipient=user, read_at__isnull=True).select_related('actor'), ('id','title','body','level','read_at','created_at')),
        **({'usuarios': (get_user_model().objects.all(), ('id','name','username','email','role','is_active','photo'))} if user.role == 'admin' else {}),
    }

@endpoint('GET', authenticated=True)
def modules(request):
    return reply({'modules': list(catalog(request.mobile_user))})

@endpoint('GET', authenticated=True)
def module_rows(request, key):
    entry = catalog(request.mobile_user).get(key)
    if entry is None: return error('not_found',404)
    try:
        after = int(request.GET.get('after_id',0)); limit = int(request.GET.get('limit',100))
        if not 0 <= after <= 9223372036854775807 or not 1 <= limit <= 100: raise ValueError
    except (ValueError,TypeError): return error('invalid_pagination',400)
    qs, fields = entry
    rows = list(qs.filter(pk__gt=after).order_by('pk').values(*fields)[:limit+1]); more = len(rows)>limit; rows=rows[:limit]
    if key == 'service_forms':
        from .service_forms import snapshot
        by_id={r.pk:r for r in qs.filter(pk__in=[x['id'] for x in rows])}
        rows=[snapshot(by_id[x['id']], request.mobile_user) for x in rows]
    elif key == 'notificaciones':
        from dashboard.notifications import serialize_notification
        by_id={n.pk:n for n in qs.filter(pk__in=[x['id'] for x in rows]).select_related('actor')}
        rows=[serialize_notification(by_id[x['id']]) for x in rows if x['id'] in by_id]
    return reply({'results':rows,'next_after_id':rows[-1]['id'] if more else None})

@endpoint('POST', authenticated=True)
def save_note(request, pk):
    user=request.mobile_user; data=body(request) or {}
    if user.role not in ('admin','tecnicos','tecnico','soporte_tecnico'): return error('forbidden',403)
    try:
        event=str(uuid.UUID(data.get('event_id','')))
        note=data['notas']; version=data['base_version']
        if not isinstance(note,str) or len(note)>1500 or not isinstance(version,str): raise ValueError
    except (ValueError,TypeError,AttributeError,KeyError): return error('invalid_payload',400)
    try:
        with transaction.atomic():
            report=Report.objects.select_for_update().filter(pk=pk).first()
            if not report or not report_scope(user).filter(pk=pk).exists(): return error('not_found',404)
            previous=ReportOfflineEvent.objects.filter(event_id=event).first()
            if previous:
                if previous.user_id!=user.pk or previous.report_id!=pk or previous.event_type!='mobile_note': return error('event_conflict',409)
                return reply(previous.result)
            if report.esta_bloqueado_para_usuario(user) or report.status in (Report.STATUS_COMPLETADO,Report.STATUS_CANCELADO): return error('report_locked',403)
            if report.updated_at.isoformat()!=version: return error('version_conflict',409)
            report.notas=note; report.ultima_actividad=timezone.now(); report.save(update_fields=['notas','ultima_actividad','updated_at'])
            result={'status':'ok','event_id':event,'updated_at':report.updated_at.isoformat()}
            ReportOfflineEvent.objects.create(event_id=event,report=report,user=user,event_type='mobile_note',result=result,captured_at=timezone.now())
            from dashboard.notifications import admins_and, notify_users, report_people
            snippet = note.strip()[:160]
            notify_users(
                admins_and(report_people(report)),
                title=f'Nota actualizada en Reporte #{report.pk}',
                body=(f'{user.name} actualizó las notas de {report.cliente or "Sin cliente"} desde la app móvil.' + (f' Nota: {snippet}' if snippet else '')),
                link_url=f'/reportes/{report.pk}/edit/',
                level='info',
                category='reportes',
                target_type='reporte',
                target_id=report.pk,
                actor=user,
                exclude_actor=True,
            )
            return reply(result)
    except IntegrityError: return error('event_conflict',409)
