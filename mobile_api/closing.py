"""Close a specific active visit via the existing web workflow."""
import json
import uuid
from datetime import datetime, timedelta
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from dashboard.models import Report, ReportOfflineEvent
from reportes import views as web_reports
from .views import endpoint, reply, error, body, report_scope
from .service_forms import allowed, ROLES

@endpoint('POST', authenticated=True)
def close_visit(request, pk):
    user = request.mobile_user
    data = body(request)
    try:
        event = str(uuid.UUID(data['event_id']))
        visit = data['visit_id']; version = data['base_version']
        captured = parse_datetime(data['captured_at'])
        if type(visit) is not int or not isinstance(version, str) or not captured or timezone.is_naive(captured):
            raise ValueError
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError):
        return error('invalid_close', 400)
    if user.role not in ROLES:
        return error('forbidden', 403)
    with transaction.atomic():
        r = Report.objects.select_for_update().filter(pk=pk).first()
        old = ReportOfflineEvent.objects.filter(event_id=event).first()
        if old:
            if (old.report_id, old.user_id, old.event_type, old.result.get('visit_id')) != (pk,user.pk,'complete',visit):
                return error('event_conflict',409)
            return reply(old.result)
        if not r or not report_scope(user).filter(pk=pk).exists():
            return error('not_found',404)
        # Documentary deadline is NOT an operational closure permission.
        if not user.is_active or not allowed(user,r):
            return error('forbidden',403)
        if r.status != Report.STATUS_EN_PROGRESO:
            return error('invalid_state',409)
        if r.updated_at.isoformat() != version:
            return error('version_conflict',409)
        active = list(r.visitas.select_for_update().filter(hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True))
        if len(active) != 1 or active[0].pk != visit:
            return error('visit_conflict',409)
        v = active[0]
        if not all((v.fecha_real,v.hora_inicio_real,v.hora_fin_real,v.fecha_salida_oficina)) or v.hora_fin_real < v.hora_inicio_real:
            return error('missing_real_times',400)
        # Match original local time semantics; preserve the original return time on retry.
        now = timezone.now()
        local = timezone.localtime(captured)
        if not now-timedelta(days=7) <= captured <= now+timedelta(minutes=2):
            return error('invalid_return_time',400)
        if local.replace(tzinfo=None) < max(datetime.combine(v.fecha_real,v.hora_fin_real),datetime.combine(v.fecha_salida_oficina,v.hora_salida_oficina)):
            return error('invalid_return_time',400)
        from .service_forms import FIELDS
        captured_fields = {f: getattr(r, f) or "" for f in FIELDS}
        request.user = user
        request._body = json.dumps({'_offline_event_id':event,'_offline_captured_at':captured.isoformat()}).encode()
        request.content_type = 'application/json'
        response = web_reports._complete_authorized_visit(request,r,user)
        if response.status_code != 200:
            transaction.set_rollback(True)
            return response
        result = json.loads(response.content)
        if not result.get('success') or result.get('visit_id') != visit:
            transaction.set_rollback(True)
            return error('close_not_confirmed',409)
        v.refresh_from_db()
        summary = dict(v.resumen_diario or {})
        summary["mobile_fields"] = captured_fields
        v.resumen_diario = summary
        v.save(update_fields=["resumen_diario", "updated_at"])
        return reply(result)
