"""Bounded, authenticated evidence upload with idempotent receipts."""
import base64
import binascii
import io
import json
import uuid
from PIL import Image, UnidentifiedImageError
from django.core.exceptions import RequestDataTooBig
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils import timezone
from dashboard.models import Report, ReportPhoto, ReportOfflineEvent
from dashboard.notifications import admins_and, notify_users, report_people
from .views import endpoint, reply, error, report_scope
from .service_forms import allowed, closed_allowed, is_last_completed
from dashboard.models import ReporteVisita

@endpoint('POST', authenticated=True)
def upload(request, pk):
    user = request.mobile_user
    try:
        if request.content_type != 'application/json' or len(request.body) > 1_500_000:
            raise ValueError
        data = json.loads(request.body)
        event = str(uuid.UUID(data['event_id']))
        visit = data['visit_id']; kind = data['kind']; description = data.get('description','')
        if type(visit) is not int or kind not in ('photo','signature') or not isinstance(description,str) or len(description)>1000:
            raise ValueError
        raw = base64.b64decode(data['image'],validate=True)
        if not raw or len(raw)>1_000_000: raise ValueError
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('PNG','JPEG') or im.width*im.height>4_000_000: raise ValueError
            im.load(); output=io.BytesIO()
            im.convert('RGB').save(output,format='PNG' if kind=='signature' else 'JPEG', **({} if kind=='signature' else {'quality':85}))
        content=output.getvalue()
        if len(content)>1_000_000: raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError, OSError, binascii.Error, RequestDataTooBig, Image.DecompressionBombError):
        return error('invalid_evidence',400)
    path=None
    try:
        with transaction.atomic():
            r=Report.objects.select_for_update().filter(pk=pk).first()
            if not r or not report_scope(user).filter(pk=pk).exists(): return error('not_found',404)
            old=ReportOfflineEvent.objects.filter(event_id=event).first()
            if old:
                if (old.report_id,old.user_id,old.event_type,old.result.get('visit_id'))!=(pk,user.pk,'mobile_'+kind,visit): return error('event_conflict',409)
                return reply(old.result)
            closed=r.visitas.select_for_update().filter(pk=visit,hora_regreso_oficina__isnull=False,estado_documentacion=ReporteVisita.ESTADO_FINALIZADA).first()
            if closed:
                if user.role!='admin' and not closed_allowed(user,r,closed): return error('report_locked',403)
                final=is_last_completed(r,closed)
                summary=dict(closed.resumen_diario or {})
                result={'status':'ok','event_id':event,'visit_id':visit}
                if kind=='signature':
                    if summary.get('firma_cliente') or (final and r.firma_cliente): return error('signature_already_exists',409)
                    signature='data:image/png;base64,'+base64.b64encode(content).decode('ascii')
                    summary['firma_cliente']=signature
                    if final:
                        r.firma_cliente=signature
                        r.save(update_fields=['firma_cliente','updated_at'])
                else:
                    path=default_storage.save(f'reportes/mobile_{event}.jpg',ContentFile(content))
                    photo=ReportPhoto.objects.create(report=r,user=user,path=path,descripcion=description.strip())
                    summary['fotos']=[*(summary.get('fotos') or []),{'id':photo.pk,'path':path,'descripcion':photo.descripcion,'autor':user.name or user.username}]
                    result['photo_id']=photo.pk
                closed.resumen_diario=summary
                closed.save(update_fields=['resumen_diario','updated_at'])
                ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_'+kind,captured_at=timezone.now(),result=result)
                notify_users(
                    admins_and(report_people(r)),
                    title=(f'Firma agregada en Reporte #{r.pk}' if kind=='signature' else f'Evidencia fotográfica agregada en Reporte #{r.pk}'),
                    body=(f'{user.name} adjuntó {"la firma del cliente" if kind=="signature" else "una fotografía"} en la visita #{visit} de {r.cliente or "Sin cliente"} (desde la app móvil).' + (f' Detalle: {description.strip()}' if description.strip() else '')),
                    link_url=f'/reportes/{r.pk}/edit/',
                    level='info',
                    category='reportes',
                    target_type='reporte',
                    target_id=r.pk,
                    actor=user,
                    exclude_actor=True,
                )
                return reply(result)
            if user.role=='admin':
                if r.status==Report.STATUS_CANCELADO: return error('report_locked',403)
                result={'status':'ok','event_id':event,'visit_id':visit}
                if kind=='signature':
                    signature='data:image/png;base64,'+base64.b64encode(content).decode('ascii')
                    r.firma_cliente=signature
                    r.save(update_fields=['firma_cliente','updated_at'])
                else:
                    path=default_storage.save(f'reportes/mobile_{event}.jpg',ContentFile(content))
                    photo=ReportPhoto.objects.create(report=r,user=user,path=path,descripcion=description.strip())
                    result['photo_id']=photo.pk
                ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_'+kind,captured_at=timezone.now(),result=result)
                notify_users(
                    admins_and(report_people(r)),
                    title=(f'Firma registrada en Reporte #{r.pk}' if kind=='signature' else f'Nueva evidencia fotográfica en Reporte #{r.pk}'),
                    body=(f'{user.name} subió {"la firma del cliente" if kind=="signature" else "una fotografía de evidencia"} para {r.cliente or "Sin cliente"} (desde la app móvil).' + (f' Detalle: {description.strip()}' if description.strip() else '')),
                    link_url=f'/reportes/{r.pk}/edit/',
                    level='info',
                    category='reportes',
                    target_type='reporte',
                    target_id=r.pk,
                    actor=user,
                    exclude_actor=True,
                )
                return reply(result)
            if not allowed(user,r) or r.esta_bloqueado_para_usuario(user) or r.status!=Report.STATUS_EN_PROGRESO: return error('report_locked',403)
            if not r.visitas.filter(pk=visit,hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).exists(): return error('visit_conflict',409)
            result={'status':'ok','event_id':event,'visit_id':visit}
            if kind=='signature':
                if r.firma_cliente: return error('signature_already_exists',409)
                r.firma_cliente='data:image/png;base64,'+base64.b64encode(content).decode('ascii')
                r.save(update_fields=['firma_cliente','updated_at'])
            else:
                path=default_storage.save(f'reportes/mobile_{event}.jpg',ContentFile(content))
                photo=ReportPhoto.objects.create(report=r,user=user,path=path,descripcion=description.strip())
                result['photo_id']=photo.pk
            ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_'+kind,captured_at=timezone.now(),result=result)
            notify_users(
                admins_and(report_people(r)),
                title=(f'Firma registrada en Reporte #{r.pk}' if kind=='signature' else f'Nueva evidencia fotográfica en Reporte #{r.pk}'),
                body=(f'{user.name} subió {"la firma del cliente" if kind=="signature" else "una fotografía de evidencia"} para {r.cliente or "Sin cliente"} (desde la app móvil).' + (f' Detalle: {description.strip()}' if description.strip() else '')),
                link_url=f'/reportes/{r.pk}/monitor/',
                level='info',
                category='reportes',
                target_type='reporte',
                target_id=r.pk,
                actor=user,
                exclude_actor=True,
            )
            return reply(result)
    except Exception:
        if path: default_storage.delete(path)
        raise
