"""Authenticated mobile presence and route ingestion; independent of form version."""
import math
import uuid
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from dashboard.models import Report, ReportGPSPing, ReportOfflineEvent
from .views import endpoint, reply, error, body, report_scope
from .service_forms import allowed

@endpoint('POST', authenticated=True)
def track(request, pk):
    user = request.mobile_user
    data = body(request)
    try:
        visit = data['visit_id']
        points = data.get('points', [])
        if type(visit) is not int or not isinstance(points, list) or len(points)>20: raise ValueError
        now = timezone.now()
        parsed = []
        for p in points:
            event = str(uuid.UUID(p['event_id']))
            dt = parse_datetime(p['captured_at'])
            lat, lng = float(p['lat']), float(p['lng'])
            acc = float(p['accuracy']) if p.get('accuracy') is not None else None
            if not dt or timezone.is_naive(dt) or not now-timedelta(days=7)<=dt<=now+timedelta(minutes=2): raise ValueError
            if not (-90<=lat<=90 and -180<=lng<=180) or (acc is not None and (not math.isfinite(acc) or acc<0)): raise ValueError
            parsed.append((event,dt,lat,lng,acc))
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError): return error('invalid_tracking',400)
    with transaction.atomic():
        r=Report.objects.select_for_update().filter(pk=pk).first()
        if not r or not report_scope(user).filter(pk=pk).exists(): return error('not_found',404)
        if not user.is_active or not allowed(user,r) or r.status!=Report.STATUS_EN_PROGRESO: return error('tracking_not_allowed',403)
        if not r.visitas.filter(pk=visit,hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).exists(): return error('visit_conflict',409)
        ack=[]
        for event,dt,lat,lng,acc in parsed:
            old=ReportOfflineEvent.objects.filter(event_id=event).first()
            if old and ((old.report_id,old.user_id,old.event_type)!=(pk,user.pk,'mobile_gps') or old.result.get('visit_id')!=visit): return error('event_conflict',409)
        for event,dt,lat,lng,acc in parsed:
            old=ReportOfflineEvent.objects.filter(event_id=event).first()
            if old:
                pass
            else:
                ReportGPSPing.objects.create(report=r,user=user,lat=lat,lng=lng,accuracy=acc,captured_at=dt)
                ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_gps',captured_at=dt,result={'visit_id':visit})
            ack.append(event)
        # Never change updated_at: heartbeat is not a form mutation.
        updates={'ultima_actividad':now}
        latest=r.gps_pings.order_by('-captured_at','-created_at').first()
        if latest and parsed:
            updates.update(lat=latest.lat,lng=latest.lng)
        Report.objects.filter(pk=pk).update(**updates)
        return reply({'status':'ok','accepted':ack})
