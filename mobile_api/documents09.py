"""Authenticated PDF exchange and bounded visit document previews."""
import base64
import binascii
import io
import uuid
from pathlib import PurePosixPath
from PIL import Image
from django.db import transaction
from django.core.files.storage import default_storage
from django.core.exceptions import RequestDataTooBig
from django.http import FileResponse
from django.utils import timezone
from dashboard.models import SiteSurvey, Cotizacion, Report, ReporteVisita
from dashboard.notifications import notify_users, survey_people, users_by_role
from .views import endpoint, reply, error, report_scope, normalize_assignment
from .modules import quotes_for, unique_keys
from .service_forms import ROLES, allowed, closed_visible, closed_fields, is_last_completed, FIELDS

MAX_PDF = 10 * 1024 * 1024
MAX_IMAGE = 16 * 1024 * 1024

@endpoint('POST',authenticated=True)
def upload_quote(request,pk):
    user=request.mobile_user
    if user.role not in ('admin','cotizadores'): return error('forbidden',403)
    path=None
    try:
        upload=request.FILES.get('archivo')
        event=str(uuid.UUID(request.POST.get('event_id','')))
        notes=request.POST.get('comentarios','')
        name=PurePosixPath((upload.name if upload else '').replace('\\','/')).name
        if not upload or not 5<=upload.size<=MAX_PDF or len(name)>255 or not name.lower().endswith('.pdf') or len(notes)>2000: return error('invalid_pdf',400)
        if upload.read(5)!=b'%PDF-': return error('invalid_pdf',400)
        upload.seek(0)
        with transaction.atomic():
            survey=SiteSurvey.objects.select_for_update().filter(pk=pk).first()
            if not survey: return error('not_found',404)
            # Explicit assignee, never the entire catalog of apt surveys.
            assigned=(survey.cotizador_asignado_id==user.pk or (survey.cotizador_asignado_id is None and normalize_assignment(survey.cotizador_nombre) in unique_keys(user)))
            if user.role!='admin' and not assigned: return error('forbidden',403)
            desired=f'cotizaciones/mobile_{pk}_{user.pk}_{event}.pdf'
            old=Cotizacion.objects.filter(site_survey=survey,user=user,archivo_path=desired).first()
            if old: return reply({'status':'ok','id':old.pk})
            if survey.status!='apto': return error('invalid_state',409)
            if default_storage.exists(desired): return error('file_conflict',409)
            path=default_storage.save(desired,upload)
            if path!=desired: raise ValueError('unexpected_storage_path')
            q=Cotizacion.objects.create(site_survey=survey,user=user,comentarios=notes,archivo_path=path,archivo_nombre=name)
            notify_users(survey_people(survey)+users_by_role('admin','admin_ventas'),title=f'Nueva cotización #{q.pk}',body=f'{user.name} subió una cotización.',link_url=f'/cotizaciones/{q.pk}/',category='cotizaciones',target_type='cotizacion',target_id=q.pk,actor=user,exclude_actor=True)
            result={'status':'ok','id':q.pk}
        return reply(result,201)
    except (ValueError,TypeError,AttributeError,RequestDataTooBig):
        if path: default_storage.delete(path)
        return error('invalid_pdf',400)
    except Exception:
        if path: default_storage.delete(path)
        raise

@endpoint('GET',authenticated=True)
def download_quote(request,pk):
    user=request.mobile_user
    allowed_roles=('admin','admin_ventas','proyectistas','proyectista','cotizadores','tecnicos','tecnico')
    if user.role not in allowed_roles: return error('forbidden',403)
    q=quotes_for(user).filter(pk=pk).first()
    if not q or not q.archivo_path or not q.archivo_nombre.lower().endswith('.pdf'): return error('not_found',404)
    if user.role in ('tecnicos','tecnico'):
        from pathlib import Path
        from django.conf import settings
        from cotizaciones.pdf_vista_tecnica import build_technical_pdf
        try:
            original_path=Path(default_storage.path(q.archivo_path))
        except (OSError,ValueError,NotImplementedError):
            return error('not_found',404)
        if not original_path.exists() or original_path.stat().st_size>MAX_PDF:
            return error('not_found',404)
        cache_key=f'cotizacion_{q.pk}_{int(q.updated_at.timestamp())}_v2.pdf'
        technical_path=Path(settings.MEDIA_ROOT)/'cotizaciones'/'vista_tecnica'/cache_key
        if not technical_path.exists():
            try:
                build_technical_pdf(original_path,technical_path)
            except Exception:
                return error('technical_pdf_unavailable',422)
        try:
            fh=open(technical_path,'rb')
            if fh.read(5)!=b'%PDF-': fh.close(); return error('invalid_pdf',422)
            fh.seek(0)
        except OSError:
            return error('not_found',404)
        response=FileResponse(fh,as_attachment=True,filename=f'cotizacion_{q.pk}_sin_precios.pdf',content_type='application/pdf')
        response['Cache-Control']='no-store'; response['X-Content-Type-Options']='nosniff'; return response
    try:
        if default_storage.size(q.archivo_path)>MAX_PDF: return error('file_too_large',413)
        fh=default_storage.open(q.archivo_path,'rb')
        if fh.read(5)!=b'%PDF-': fh.close(); return error('invalid_pdf',422)
        fh.seek(0)
    except (OSError,ValueError): return error('not_found',404)
    response=FileResponse(fh,as_attachment=True,filename=f'cotizacion_{q.pk}.pdf',content_type='application/pdf')
    response['Cache-Control']='no-store'; response['X-Content-Type-Options']='nosniff'; return response

def visit_doc(user,pk,visit_id):
    r=report_scope(user).filter(pk=pk).first()
    if not r or user.role not in (*ROLES,'admin','admin_ventas','soporte_tecnico'): return None
    v=r.visitas.filter(pk=visit_id,hora_salida_oficina__isnull=False).first()
    if not v: return None
    closed=v.hora_regreso_oficina is not None and v.estado_documentacion==ReporteVisita.ESTADO_FINALIZADA
    if not closed and (v.hora_regreso_oficina is not None or r.status!=Report.STATUS_EN_PROGRESO or r.visitas.filter(hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).count()!=1): return None
    if user.role in ROLES and not (closed_visible(user,r,v) if closed else allowed(user,r) and r.status==Report.STATUS_EN_PROGRESO): return None
    photos=r.photos.filter(incluir_documento=True,descartada=False)
    summary=v.resumen_diario or {}
    if closed:
        ids=[x['id'] for x in summary.get('fotos',[]) if isinstance(x,dict) and type(x.get('id')) is int]
        photos=photos.filter(pk__in=ids)
        signature=(r.firma_cliente if is_last_completed(r,v) else None) or summary.get('firma_cliente')
        fields=closed_fields(r,v)
        materials=list(r.materials.order_by('id').values('nombre','cantidad')) if is_last_completed(r,v) else summary.get('materiales',[])
    else:
        old_ids=set()
        for old in r.visitas.exclude(pk=v.pk).values_list('resumen_diario',flat=True):
            old_ids.update(x['id'] for x in (old or {}).get('fotos',[]) if isinstance(x,dict) and type(x.get('id')) is int)
        photos=photos.exclude(pk__in=old_ids)
        prior=r.visitas.exclude(pk=v.pk).filter(finalizada_at__isnull=False).order_by('-finalizada_at').first()
        if prior: photos=photos.filter(created_at__gt=prior.finalizada_at)
        signature=r.firma_cliente; fields={f:getattr(r,f) or '' for f in FIELDS}; materials=list(r.materials.order_by('id').values('nombre','cantidad'))
    return r,v,photos,signature,fields,materials

@endpoint('GET',authenticated=True)
def visit_document(request,pk,visit):
    doc=visit_doc(request.mobile_user,pk,visit)
    if not doc: return error('not_found',404)
    r,v,photos,signature,fields,materials=doc
    return reply({'id':v.pk,'fecha_real':v.fecha_real,'hora_inicio_real':v.hora_inicio_real,'hora_fin_real':v.hora_fin_real,'fields':fields,'materials':materials,'photos':list(photos.order_by('id').values('id','descripcion')[:200]),'has_signature':bool(signature)})

@endpoint('GET',authenticated=True)
def visit_image(request,pk,visit,photo):
    doc=visit_doc(request.mobile_user,pk,visit)
    if not doc: return error('not_found',404)
    _,_,photos,signature,_,_=doc
    try:
        if photo==0:
            if not isinstance(signature,str) or not signature.startswith(('data:image/png;base64,','data:image/jpeg;base64,','data:image/webp;base64,')) or len(signature)>MAX_IMAGE*2: return error('not_found',404)
            raw=base64.b64decode(signature.split(',',1)[1],validate=True)
        else:
            p=photos.filter(pk=photo).first()
            if not p: return error('not_found',404)
            with default_storage.open(p.path,'rb') as fh: raw=fh.read(MAX_IMAGE+1)
        if len(raw)>MAX_IMAGE: return error('image_too_large',413)
        with Image.open(io.BytesIO(raw)) as im:
            if im.width*im.height>20_000_000: return error('image_too_large',413)
            im.thumbnail((1000,1000)); out=io.BytesIO(); im.convert('RGB').save(out,format='JPEG',quality=80)
        return reply({'image':base64.b64encode(out.getvalue()).decode('ascii')})
    except (ValueError,TypeError,OSError,binascii.Error,Image.DecompressionBombError): return error('image_unavailable',422)
