"""Technician-specific survey capture, assigned material sheet and authorized Word documents."""
import io
import uuid
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.db import transaction
from django.utils.dateparse import parse_date,parse_time
from dashboard.models import SiteSurvey,SiteSurveyActivity,ReporteFotografico
from dashboard.notifications import admins_and,notify_users,survey_people
from dashboard.nas_backup import sync_site_survey_folder
from site_survey.views import _sync_cliente_from_site_payload
from reportes import views as web_reports
from .views import endpoint,reply,error,body,assignment_keys
from .modules import surveys_for,unique_keys
from .service_forms import ROLES
from .documents09 import visit_doc


def txt(data,key,maxlen=255,required=False):
    v=data.get(key,'')
    if not isinstance(v,str) or len(v)>maxlen or (required and not v.strip()): raise ValueError(key)
    return v.strip() or None


@endpoint('POST',authenticated=True)
def create_survey(request):
    u=request.mobile_user
    if u.role not in ROLES: return error('forbidden',403)
    try:
        d=body(request); event=str(uuid.UUID(d['event_id']))
        if ',' in u.name or u.name.startswith('[') or not (unique_keys(u)&assignment_keys(u.name)): return error('ambiguous_technician',409)
        fields={k:txt(d,k,maxlen,required) for k,maxlen,required in (
            ('titulo_proyecto',255,True),('cliente_nombre',255,True),('cliente_direccion',1000,False),('cliente_telefono',255,False),('cliente_contacto',255,False),('ciudad',255,False),('descripcion',2000,True),('materiales_sugeridos',1000,False),('servicios_propuestos',1000,False))}
        from .client_history import client_coordinates
        fields.update(client_coordinates(d))
        date=txt(d,'fecha',10,True); fields['fecha']=parse_date(date)
        if not fields['fecha']: raise ValueError('fecha')
        for k in ('hora_inicio','hora_fin'):
            t=txt(d,k,8); fields[k]=parse_time(t) if t else None
            if t and (not fields[k] or fields[k].tzinfo): raise ValueError(k)
        if fields['hora_fin'] and (not fields['hora_inicio'] or fields['hora_fin']<fields['hora_inicio']): raise ValueError('horario')
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError): return error('invalid_survey',400)
    with transaction.atomic():
        # Serialize retries for this creator without introducing a new database table.
        get_user_model().objects.select_for_update().get(pk=u.pk)
        old=SiteSurveyActivity.objects.filter(user=u,event='mobile_create',field=event).first()
        if old: return reply({'status':'ok','id':old.site_survey_id})
        # Original technician creation sets proyectista to the author unless
        # explicitly chosen. Record this author in personal_ejecucion too so
        # the existing technical scope can find their survey.
        assigned_proj=txt(d,'proyectista',255)
        assigned_tech=txt(d,'tecnico_nombre',255)
        fields.update(
            proyectista=assigned_proj or u.name,
            tecnico_nombre=assigned_tech,
            personal_ejecucion=u.name,
        )
        fields['cliente_ref']=_sync_cliente_from_site_payload(fields)
        s=SiteSurvey.objects.create(**fields)
        SiteSurveyActivity.objects.create(site_survey=s,user=u,event='created')
        SiteSurveyActivity.objects.create(site_survey=s,user=u,event='mobile_create',field=event)
        notify_users(admins_and(survey_people(s)),title=f'Nuevo Site Survey #{s.pk}',body=f'{u.name} registró un levantamiento desde Android.',link_url=f'/site-survey/{s.pk}/edit/',level='info',category='site_survey',target_type='site_survey',target_id=s.pk,actor=u,exclude_actor=True)
        transaction.on_commit(lambda: sync_site_survey_folder(s),robust=True)
        return reply({'status':'ok','id':s.pk},201)


@endpoint('POST',authenticated=True)
def material_sheet(request,pk):
    u=request.mobile_user
    if u.role not in ROLES: return error('forbidden',403)
    upload=request.FILES.get('archivo')
    try:
        event=str(uuid.UUID(request.POST.get('event_id',''))); version=request.POST.get('base_version','')
        if not upload or not 0<upload.size<=8*1024*1024: raise ValueError
        with Image.open(upload) as im:
            if im.width*im.height>20_000_000 or im.format not in ('JPEG','PNG','WEBP'): raise ValueError
            im.thumbnail((2000,2000)); output=io.BytesIO(); im.convert('RGB').save(output,format='JPEG',quality=88)
    except (ValueError,TypeError,OSError,Image.DecompressionBombError): return error('invalid_image',400)
    saved=None
    try:
        with transaction.atomic():
            s=SiteSurvey.objects.select_for_update().filter(pk=pk).first()
            # The web permits sheet upload for explicitly assigned technician, not all survey participants.
            if not s or not (unique_keys(u)&assignment_keys(s.tecnico_nombre)): return error('not_found',404)
            old=SiteSurveyActivity.objects.filter(site_survey=s,user=u,event='mobile_sheet',field=event).first()
            if old: return reply({'status':'ok','id':pk})
            if s.updated_at.isoformat()!=version: return error('version_conflict',409)
            name=f'site-surveys/material-sheets/mobile-{pk}-{u.pk}-{event}.jpg'
            if default_storage.exists(name): return error('file_conflict',409)
            saved=default_storage.save(name,ContentFile(output.getvalue()))
            # Keep the previous file to avoid destructive replacement if other documents refer to it.
            s.materiales_hoja_path=saved; s.materiales_hoja_original_name='hoja_materiales.jpg'
            s.save(update_fields=['materiales_hoja_path','materiales_hoja_original_name','updated_at'])
            SiteSurveyActivity.objects.create(site_survey=s,user=u,event='updated',field='materiales_hoja_path')
            SiteSurveyActivity.objects.create(site_survey=s,user=u,event='mobile_sheet',field=event)
            notify_users(admins_and(survey_people(s)+[u]),title=f'Hoja de materiales actualizada en Site Survey #{s.pk}',body=f'{u.name} adjuntó la hoja desde Android.',link_url=f'/site-survey/{s.pk}/edit/',level='info',category='site_survey',target_type='site_survey',target_id=s.pk,actor=u)
            return reply({'status':'ok','id':pk})
    except Exception:
        if saved: default_storage.delete(saved)
        raise


@endpoint('GET',authenticated=True)
def survey_detail(request,pk):
    u=request.mobile_user
    if u.role not in ROLES: return error('forbidden',403)
    s=surveys_for(u).filter(pk=pk).first()
    if not s: return error('not_found',404)
    fields=('titulo_proyecto','fecha','hora_inicio','hora_fin','cliente_nombre','cliente_direccion','cliente_telefono','cliente_contacto','ciudad','descripcion','materiales_sugeridos','servicios_propuestos','personal_ejecucion','status','soporte_materiales_status')
    return reply({'id':pk,'fields':{k:getattr(s,k) for k in fields},'has_sheet':bool(s.materiales_hoja_path),'can_upload_sheet':bool(unique_keys(u)&assignment_keys(s.tecnico_nombre)),'base_version':s.updated_at.isoformat()})


@endpoint('GET',authenticated=True)
def visit_word(request,pk,visit):
    u=request.mobile_user
    if u.role not in ROLES: return error('forbidden',403)
    doc=visit_doc(u,pk,visit)
    if not doc: return error('not_found',404)
    if not doc[1].hora_regreso_oficina or not doc[1].resumen_diario: return error('visit_not_closed',409)
    request.user=u
    response=web_reports.export_visit_word(request,pk,visit)
    response['Cache-Control']='no-store'
    return response


@endpoint('GET',authenticated=True)
def photo_word(request,pk):
    u=request.mobile_user
    if u.role not in ROLES: return error('forbidden',403)
    if not ReporteFotografico.objects.filter(pk=pk,created_by=u).exists(): return error('not_found',404)
    request.user=u
    response=web_reports.fotografico_export(request,pk)
    response['Cache-Control']='no-store'
    return response
