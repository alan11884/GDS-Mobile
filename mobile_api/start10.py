"""Idempotent departure for a downloaded, pre-existing assigned visit."""
import uuid
from datetime import timedelta, time
from django.db import transaction, IntegrityError
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from dashboard.models import Report, ReporteVisita, ReportOfflineEvent
from dashboard.notifications import notify_users, users_by_role
from reportes import views as web_reports
from .views import endpoint, reply, error, body, report_scope, assignment_keys
from .modules import unique_keys
from .service_forms import allowed, ROLES, FIELDS, snapshot


def candidate(r, user, day):
    if r.status != Report.STATUS_ASIGNADO or not allowed(user,r) or r.esta_bloqueado_para_usuario(user):
        return None
    if r.visitas.filter(hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).exists():
        return None
    # The server chooses the same planned visit as the web workflow. No implicit creation offline.
    pending = list(web_reports._pending_service_visits(r))
    pending.sort(key=lambda v:(0 if v.fecha and v.fecha>=day else (1 if v.fecha is None else 2),v.fecha or day,v.hora_inicio or time.min,v.id))
    if not pending: return None
    v = pending[0]
    assigned = assignment_keys(v.personal) or assignment_keys(r.tecnicos)
    if v.estado_documentacion != ReporteVisita.ESTADO_PENDIENTE or not (unique_keys(user)&assigned): return None
    return v


def offer(r,user):
    # A separate fresh operational template prevents copying a prior visit's document.
    v=candidate(r,user,timezone.localdate())
    if not v: return {}
    return {'offline_start_visit_id':v.pk,'offline_start_offer':{
        'visit_id':v.pk,'visit_version':v.updated_at.isoformat(),'report_version':r.updated_at.isoformat(),
        'fields':{f:getattr(r,f) or '' for f in FIELDS},
        'materials':list(r.materials.order_by('id').values('nombre','cantidad')),
        'photo_count':0 if r.visitas.filter(hora_regreso_oficina__isnull=False).exists() else r.photos.count(),
        'has_signature':bool(r.firma_cliente),
    }}


@endpoint('POST',authenticated=True)
def start_offline(request,pk):
    user=request.mobile_user
    if user.role not in ROLES: return error('forbidden',403)
    try:
        d=body(request); event=str(uuid.UUID(d['event_id'])); visit=d['visit_id']; version=d['base_version']; visit_version=d['visit_version']; captured=parse_datetime(d['captured_at'])
        if type(visit)!=int or not isinstance(version,str) or not isinstance(visit_version,str) or not captured or timezone.is_naive(captured): raise ValueError
    except (TypeError,ValueError,KeyError,AttributeError,OverflowError): return error('invalid_start',400)
    try:
        with transaction.atomic():
            r=Report.objects.select_for_update().filter(pk=pk).first()
            if not r or not report_scope(user).filter(pk=pk).exists(): return error('not_found',404)
            old=ReportOfflineEvent.objects.filter(event_id=event).first()
            if old:
                if (old.report_id,old.user_id,old.event_type,old.result.get('visit_id'),old.result.get('original_version'),old.result.get('original_visit_version'))!=(pk,user.pk,'mobile_start',visit,version,visit_version) or old.captured_at!=captured: return error('event_conflict',409)
                return reply(old.result)
            now=timezone.now()
            if not now-timedelta(days=7)<=captured<=now+timedelta(minutes=2): return error('invalid_departure_time',400)
            if r.updated_at.isoformat()!=version: return error('version_conflict',409)
            local=timezone.localtime(captured)
            v=candidate(r,user,local.date())
            if not v or v.pk!=visit: return error('visit_conflict',409)
            v=r.visitas.select_for_update().get(pk=visit)
            if v.updated_at.isoformat()!=visit_version: return error('visit_version_conflict',409)
            v.fecha_salida_oficina=local.date(); v.hora_salida_oficina=local.time().replace(tzinfo=None,microsecond=0)
            v.estado_documentacion=ReporteVisita.ESTADO_EN_PROGRESO
            v.save(update_fields=['fecha_salida_oficina','hora_salida_oficina','estado_documentacion','updated_at'])
            r.status=Report.STATUS_EN_PROGRESO; r.fecha=local.date(); r.hora_inicio=v.hora_salida_oficina; r.hora_fin=None; r.ultima_actividad=now
            r.save(update_fields=['status','fecha','hora_inicio','hora_fin','ultima_actividad','updated_at'])
            # Serialize dates/times for the existing JSONField receipt.
            import json
            from django.core.serializers.json import DjangoJSONEncoder
            result={'status':'ok','event_id':event,'visit_id':visit,'original_version':version,'original_visit_version':visit_version,'form':snapshot(r,user)}
            result=json.loads(json.dumps(result,cls=DjangoJSONEncoder))
            ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_start',captured_at=captured,result=result)
            notify_users(users_by_role('admin','admin_ventas'),title=f'Salida de oficina registrada #{r.pk}',body=f'{user.name} registró la salida sin conexión.',link_url=f'/reportes/{r.pk}/monitor/',level='info',category='reportes',target_type='reporte',target_id=r.pk,actor=user)
            return reply(result)
    except IntegrityError: return error('event_conflict',409)
