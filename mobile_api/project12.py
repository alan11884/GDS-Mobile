"""Project role: scoped actions and attachments, using existing receipt table."""
import io,json,uuid
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.exceptions import ValidationError
from django.db import transaction,IntegrityError
from django.utils import timezone
from django.utils.dateparse import parse_date,parse_time
from django.http import FileResponse
from PIL import Image
from dashboard.models import SiteSurvey,SiteSurveyActivity,SiteSurveyPhoto,SiteSurveyDiagram,ReportTechnicalMemory,ReporteFotografico
from site_survey.views import _is_project_owner,_sync_cliente_from_site_payload
from . import operations09 as op, admin11 as adm
from .models import AdminActionReceipt11
from .views import endpoint,reply,error,report_scope
from .modules import surveys_for,unique_keys
from .views import normalize_assignment
from reportes.views import MEMORY_SERVICE_OPTIONS,MEMORY_SECTION_CATALOG,DEFAULT_MEMORY_SECTIONS,MEMORY_TABLE_FIELDS

SURVEY={**adm.SURVEY_FIELDS,'ciudad':255,'elaboro_proyectista':255,'elaboro_nombre':255}
# Identity fields are assigned by the server, not editable by the client.
SURVEY.pop('elaboro_proyectista');SURVEY.pop('elaboro_nombre')
MEMORY={**adm.MEMORY_FIELDS,'credentials_notes':4000}

def project(u):return u.role in op.PROJECT

def target(u,module,pk,lock=False):
    if module=='levantamientos': qs=surveys_for(u)
    elif module=='memorias': qs=ReportTechnicalMemory.objects.filter(created_by=u)
    elif module=='fotograficos': qs=ReporteFotografico.objects.filter(created_by=u)
    else:return None
    if not qs.filter(pk=pk).exists():return None
    model=qs.model
    obj=(model.objects.select_for_update() if lock else model.objects).filter(pk=pk).first()
    if obj is None or not qs.filter(pk=pk).exists():return None
    if module=='levantamientos' and not _is_project_owner(u,obj):return None
    if module=='memorias' and obj.report_id and not report_scope(u).filter(pk=obj.report_id).exists():return None
    return obj

def survey_fields(obj=None):
    return adm.inputs(SURVEY,obj)+[
        op.field('proyectista','Proyectista',getattr(obj,'proyectista','') or '',options=[{'value':c['label'],'label':c['label']} for c in op.choices(op.PROJECT)]),
        op.field('tecnico_nombre','Técnico asignado',getattr(obj,'tecnico_nombre','') or '',options=[{'value':c['label'],'label':c['label']} for c in op.choices(op.TECH,True)],multiple=True),
        op.field('fecha','Fecha AAAA-MM-DD',getattr(obj,'fecha',timezone.localdate()),required=True),
        op.field('hora_inicio','Inicio HH:mm',getattr(obj,'hora_inicio','')),
        op.field('hora_fin','Fin HH:mm',getattr(obj,'hora_fin','')),
        op.field('lat','Latitud',str(obj.lat) if obj and obj.lat is not None else ''),
        op.field('lng','Longitud',str(obj.lng) if obj and obj.lng is not None else ''),
    ]

def memory_fields(u,obj=None):
    fields=adm.inputs(MEMORY,obj)+[
        op.field('service_date','Fecha AAAA-MM-DD',getattr(obj,'service_date',timezone.localdate()),required=True),
        op.field('service_categories','Categorías de servicio',','.join(obj.service_categories or []) if obj else '',options=adm.options(MEMORY_SERVICE_OPTIONS),multiple=True),
        op.field('active_sections','Apartados del documento',','.join(obj.active_sections or DEFAULT_MEMORY_SECTIONS) if obj else ','.join(DEFAULT_MEMORY_SECTIONS),options=adm.options([(x['id'],x['name']) for x in MEMORY_SECTION_CATALOG]),multiple=True),
        op.field('content_blocks_json','Secciones personalizadas',json.dumps(obj.content_blocks or [],ensure_ascii=False) if obj else '[]'),
    ]
    fields += [op.field(k,'Tabla: '+k.replace('_',' '),(obj.technical_tables or {}).get(k,'') if obj else '') for k in MEMORY_TABLE_FIELDS]
    if obj is None:
        reports=report_scope(u).filter(technical_memory__isnull=True).order_by('-pk')[:80]
        fields.append(op.field('report_id','Vincular reporte (opcional)',options=[{'value':'','label':'Memoria independiente'}]+[{'value':str(r.pk),'label':f'#{r.pk} {r.cliente or ""}'} for r in reports]))
    return fields


def actions(u,module,obj):
    a=op.action; f=op.field
    if module=='levantamientos':
        if obj is None:return [a('p12_create','Nuevo Site Survey',*survey_fields())]
        result=[]
        if obj.next_available_option():result.append(a('p12_variant','Crear siguiente opción B/C'))
        if obj.is_editable():
            result.append(a('p12_edit','Editar levantamiento completo',*survey_fields(obj)))
            for photo in obj.photos.all()[:100]:
                result.append(a('p12_photo','Foto #%s: descripción e inclusión'%photo.pk,f('photo','Identificador',photo.pk),f('descripcion','Descripción',photo.descripcion),f('categoria','Categoría',photo.categoria),f('incluir','Incluir en documento','1' if photo.incluir_documento else '0',options=[{'value':'1','label':'Sí'},{'value':'0','label':'No'}]),f('descartada','Descartada','1' if photo.descartada else '0',options=[{'value':'1','label':'Sí'},{'value':'0','label':'No'}])))
        return result
    if module=='fotograficos':
        if obj is None:return []
        return [a('p12_photo_report_edit','Editar datos del reporte fotográfico',*adm.inputs(adm.PHOTO_FIELDS,obj),f('fecha','Fecha AAAA-MM-DD',obj.fecha))]
    if module=='memorias':
        fields=memory_fields(u,obj)
        result=[a('p12_memory_edit' if obj else 'p12_memory_create','Editar memoria técnica' if obj else 'Nueva memoria técnica',*fields)]
        if obj and not obj.report_id:result.append(a('p12_memory_delete','Eliminar memoria independiente',f('confirm','Escribe ELIMINAR para confirmar',required=True)))
        return result
    return []

def date_value(p,k,required=False):
    s=op.text(p,k,10,required);v=parse_date(s) if s else None
    if s and v is None:raise ValueError(k)
    return v

def time_value(p,k):
    s=op.text(p,k,16);v=parse_time(s) if s else None
    if s and (v is None or v.tzinfo):raise ValueError(k)
    return v

def apply(u,module,obj,key,p):
    if key in ('p12_create','p12_edit'):
        create=obj is None;s=obj or SiteSurvey(proyectista=u.name)
        if create and normalize_assignment(u.name) not in unique_keys(u):raise ValueError('ambiguous_identity')
        old=s.materiales_sugeridos or ''
        adm.save_fields(s,p,SURVEY)
        if 'proyectista' in p:
            proj=op.text(p,'proyectista',255)
            if proj: s.proyectista=proj
        if 'tecnico_nombre' in p:
            s.tecnico_nombre=op.text(p,'tecnico_nombre',255) or None
        if not s.titulo_proyecto or not s.cliente_nombre:raise ValueError('titulo_cliente')
        s.fecha=date_value(p,'fecha',True);s.hora_inicio=time_value(p,'hora_inicio');s.hora_fin=time_value(p,'hora_fin')
        if s.hora_inicio and s.hora_fin and s.hora_fin<s.hora_inicio:raise ValueError('horarios')
        if 'lat' in p or 'lng' in p:
            from .client_history import client_coordinates
            if not {'lat','lng'} <= p.keys():
                raise ValueError('coordinates')
            coords=client_coordinates(p)
            s.lat,s.lng=coords['lat'],coords['lng']
        if old.strip()!=(s.materiales_sugeridos or '').strip():
            s.soporte_materiales_status=SiteSurvey.SUPPORT_STATUS_PENDIENTE;s.soporte_materiales_notas=None;s.soporte_materiales_updated_at=None;s.soporte_materiales_changed_by=None
        s.cliente_ref=_sync_cliente_from_site_payload({k:getattr(s,k) for k in ('cliente_nombre','cliente_direccion','cliente_telefono','cliente_contacto','ciudad')})
        s.full_clean();s.save();SiteSurveyActivity.objects.create(site_survey=s,user=u,event='created' if create else 'updated')
        op.notify(u,op.admins_and(op.survey_people(s)),'levantamientos',s,'Levantamiento actualizado',s.cliente_nombre or '')
        return s.pk
    if key=='p12_variant':
        root=SiteSurvey.objects.select_for_update().get(pk=obj.parent_survey_id or obj.pk)
        if not _is_project_owner(u,root):raise ValueError('root')
        option=root.next_available_option()
        if not option:raise ValueError('option')
        fields=('titulo_proyecto','fecha','hora_inicio','hora_fin','cliente_nombre','cliente_direccion','cliente_telefono','cliente_contacto','cliente_ref','lat','lng','ciudad','proyectista','tecnico_nombre','cotizador_nombre','asistentes_levantamiento','personal_ejecucion','descripcion','elaboro_proyectista','elaboro_nombre')
        variant=SiteSurvey.objects.create(parent_survey=root,opcion=option,materiales_sugeridos=obj.materiales_sugeridos,servicios_propuestos=obj.servicios_propuestos,**{k:getattr(root,k) for k in fields})
        for photo in root.photos.all():
            SiteSurveyPhoto.objects.create(site_survey=variant,path=photo.path,categoria=photo.categoria,descripcion=photo.descripcion,incluir_documento=photo.incluir_documento,descartada=photo.descartada,user=u)
        for d in root.diagrams.all():
            SiteSurveyDiagram.objects.create(site_survey=variant,origen=d.origen,path=d.path,original_name=d.original_name,descripcion=d.descripcion,user=u)
        SiteSurveyActivity.objects.create(site_survey=variant,user=u,event='created',field=f'opcion_{option}')
        root.save(update_fields=['updated_at']);return variant.pk
    if key=='p12_photo':
        photo=obj.photos.filter(pk=int(op.text(p,'photo',20,True))).first()
        if not photo:raise ValueError('photo')
        photo.descripcion=op.text(p,'descripcion',4000);photo.categoria=op.text(p,'categoria',255)
        for k,attr in [('incluir','incluir_documento'),('descartada','descartada')]:
            v=op.text(p,k,1,True)
            if v not in ('0','1'):raise ValueError(k)
            setattr(photo,attr,v=='1')
        photo.save();obj.save(update_fields=['updated_at']);return obj.pk
    if key=='p12_photo_report_edit':
        adm.save_fields(obj,p,adm.PHOTO_FIELDS);obj.fecha=date_value(p,'fecha');obj.full_clean();obj.save();return obj.pk
    if key=='p12_memory_delete':
        if obj.report_id or op.text(p,'confirm',20,True)!='ELIMINAR':raise ValueError('confirm')
        pk=obj.pk;obj.delete();return pk
    if key in ('p12_memory_create','p12_memory_edit'):
        return apply_memory(u,obj,p)
    raise ValueError('action')


def apply_memory(u,obj,p):
    m=obj or ReportTechnicalMemory(created_by=u)
    if obj is None and p.get('report_id'):
        report=report_scope(u).filter(pk=int(op.text(p,'report_id',20,True))).first()
        if not report or ReportTechnicalMemory.objects.filter(report=report).exists():raise ValueError('report_id')
        m.report=report
    def selection(key,allowed):
        values=[v for v in op.text(p,key,1000).split(',') if v]
        if len(values)!=len(set(values)) or not set(values)<=set(allowed):raise ValueError(key)
        return values
    m.service_categories=selection('service_categories',dict(MEMORY_SERVICE_OPTIONS))
    selected=selection('active_sections',[x['id'] for x in MEMORY_SECTION_CATALOG]);m.active_sections=['portada']+[v for v in selected if v!='portada']
    tables=dict(m.technical_tables or {})
    for k in MEMORY_TABLE_FIELDS:
        value=op.text(p,k,4000)
        if value:tables[k]=value
        else:tables.pop(k,None)
    m.technical_tables=tables
    raw_blocks=p.get('content_blocks_json')
    if raw_blocks is not None:
        try:
            parsed=json.loads(raw_blocks) if isinstance(raw_blocks,str) else raw_blocks
            if not isinstance(parsed,list) or len(parsed)>30:raise ValueError('content_blocks_json')
            cleaned=[]
            for b in parsed:
                if not isinstance(b,dict):continue
                t=str(b.get('title') or '').strip()[:200]
                s=str(b.get('subtitle') or '').strip()[:300]
                c=str(b.get('body') or '').strip()[:6000]
                if t or s or c:cleaned.append({'title':t,'subtitle':s,'body':c})
            m.content_blocks=cleaned
        except (ValueError,TypeError):
            raise ValueError('content_blocks_json')
    adm.save_fields(m,p,MEMORY);m.service_date=date_value(p,'service_date')
    if not m.project_name:raise ValueError('project_name')
    m.full_clean();m.save();return m.pk

@endpoint('GET',authenticated=True)
def menu(request,module,pk):
    u=request.mobile_user
    if not project(u) or module not in ('levantamientos','memorias','fotograficos'):return adm.menu(request,module,pk)
    obj=target(u,module,pk) if pk else None
    if pk and obj is None:return error('not_found',404)
    return reply({'version':op.version(obj),'actions':(op.actions(u,module,obj) if module=='levantamientos' else [])+actions(u,module,obj)})

@endpoint('POST',authenticated=True)
def execute(request,module,pk):
    try:
        if request.content_type!='application/json' or len(request.body)>100000:return error('invalid_action_payload',400)
        data=json.loads(request.body);key=data['action']
        if not isinstance(key,str):raise ValueError
    except (ValueError,TypeError,KeyError):return error('invalid_action_payload',400)
    if not key.startswith('p12_'):return adm.execute(request,module,pk)
    if not project(request.mobile_user):return error('forbidden',403)
    try:
        event=uuid.UUID(data['event_id']);p=data['fields'];expected=data['version']
        if not isinstance(p,dict) or not isinstance(expected,str):raise ValueError
        with transaction.atomic():
            u=get_user_model().objects.select_for_update().get(pk=request.mobile_user.pk)
            if not u.is_active or not project(u):return error('forbidden',403)
            prior=AdminActionReceipt11.objects.filter(event_id=event).first()
            if prior:
                if (prior.actor_id,prior.module,prior.target_id,prior.action)!=(u.pk,module,pk,key):return error('event_conflict',409)
                return reply(prior.result)
            obj=target(u,module,pk,True) if pk else None
            if pk and obj is None:return error('not_found',404)
            if expected!=op.version(obj):return error('version_conflict',409)
            if key not in {a['key'] for a in actions(u,module,obj)}:return error('action_not_allowed',403)
            result={'status':'ok','id':apply(u,module,obj,key,p)}
            AdminActionReceipt11.objects.create(event_id=event,actor=u,module=module,target_id=pk,action=key,result=result)
            return reply(result)
    except (ValueError,TypeError,KeyError,ValidationError,OverflowError):return error('invalid_fields',400)
    except IntegrityError:return error('duplicate_or_conflict',409)

@endpoint('GET',authenticated=True)
def attachments(request,pk):
    u=request.mobile_user
    if not project(u):return error('forbidden',403)
    s=target(u,'levantamientos',pk)
    if not s:return error('not_found',404)
    rows=[{'kind':'photo','id':p.pk,'name':p.path.rsplit('/',1)[-1],'description':p.descripcion or ''} for p in s.photos.all()[:200]]
    rows += [{'kind':'diagram','origin':d.origen,'id':d.pk,'name':d.original_name or f'Diagrama_{d.pk}','description':d.descripcion or ''} for d in s.diagrams.all()[:200]]
    if s.materiales_hoja_path:rows.append({'kind':'sheet','id':0,'name':s.materiales_hoja_original_name or 'Materiales.jpg','description':'Hoja de materiales'})
    options=[{'id':o.pk,'option':o.opcion,'status':o.status} for o in s.get_sibling_options().filter(pk__in=surveys_for(u))]
    quotes=[{'id':q.pk,'status':q.status,'name':q.archivo_nombre or ''} for q in s.cotizaciones.order_by('-pk')[:100]]
    linked=list(report_scope(u).filter(site_survey=s).values('id','status')[:100])
    return reply({'version':op.version(s),'editable':s.is_editable(),'rows':rows,'status':s.status,'support_status':s.soporte_materiales_status,'support_notes':s.soporte_materiales_notas or '', 'admin_notes':s.admin_notas_texto or '', 'options':options,'quotes':quotes,'reports':linked})

@endpoint('POST',authenticated=True)
def upload(request,pk):
    u=request.mobile_user
    if not project(u):return error('forbidden',403)
    kind=request.POST.get('kind');f=request.FILES.get('archivo');saved=None
    try:
        event=uuid.UUID(request.POST.get('event_id',''));description=op.text(request.POST,'description',4000)
        if kind not in ('photo','gds','cliente') or not f or not 0<f.size<=8*1024*1024:raise ValueError
        raw=f.read();ext='jpg';mime='image/jpeg'
        if kind in ('gds','cliente') and raw.startswith(b'%PDF-'):ext='pdf';mime='application/pdf'
        else:
            with Image.open(io.BytesIO(raw)) as im:
                if im.width*im.height>20_000_000 or im.format not in ('JPEG','PNG','WEBP'):raise ValueError
                im.thumbnail((2400,2400));out=io.BytesIO();im.convert('RGB').save(out,format='JPEG',quality=90);raw=out.getvalue()
        with transaction.atomic():
            u=get_user_model().objects.select_for_update().get(pk=u.pk)
            if not u.is_active or not project(u):return error('forbidden',403)
            s=target(u,'levantamientos',pk,True)
            if not s:return error('not_found',404)
            prior=AdminActionReceipt11.objects.filter(event_id=event).first()
            if prior:
                if (prior.actor_id,prior.module,prior.target_id,prior.action)!=(u.pk,'levantamientos',pk,'p12_upload_'+kind):return error('event_conflict',409)
                return reply(prior.result)
            if not s.is_editable():return error('action_not_allowed',403)
            if request.POST.get('version')!=op.version(s):return error('version_conflict',409)
            saved=default_storage.save(f'site-surveys/mobile12/{pk}/{event}.{ext}',ContentFile(raw))
            if kind=='photo':SiteSurveyPhoto.objects.create(site_survey=s,path=saved,descripcion=description,user=u)
            elif kind=='sheet':
                s.materiales_hoja_path=saved;s.materiales_hoja_original_name='Materiales.jpg'
                s.soporte_materiales_status=SiteSurvey.SUPPORT_STATUS_PENDIENTE;s.soporte_materiales_notas=None;s.soporte_materiales_updated_at=None;s.soporte_materiales_changed_by=None
            else:SiteSurveyDiagram.objects.create(site_survey=s,path=saved,origen=kind,original_name=f'Diagrama_{event}.{ext}',descripcion=description,user=u)
            s.save();SiteSurveyActivity.objects.create(site_survey=s,user=u,event='updated',field='materiales_hoja_path' if kind=='sheet' else 'planos_diagramas' if kind!='photo' else 'photos')
            kind_label = 'una foto' if kind=='photo' else 'la hoja de materiales' if kind=='sheet' else f'un diagrama ({kind.upper()})'
            op.notify(u,op.admins_and(op.survey_people(s)),'levantamientos',s,f'Archivo subido en Site Survey #{s.pk}',f'{u.name} subió {kind_label} en {s.cliente_nombre or "Sin cliente"} desde la app móvil.' + (f' Detalle: {description}' if description else ''))
            result={'status':'ok','id':pk};AdminActionReceipt11.objects.create(event_id=event,actor=u,module='levantamientos',target_id=pk,action='p12_upload_'+kind,result=result)
            return reply(result)
    except (ValueError,TypeError,OSError,Image.DecompressionBombError,ValidationError):
        if saved:default_storage.delete(saved)
        return error('invalid_file',400)
    except Exception:
        if saved:default_storage.delete(saved)
        raise

@endpoint('GET',authenticated=True)
def download(request,pk,kind,attachment):
    u=request.mobile_user
    if not project(u):return error('forbidden',403)
    s=target(u,'levantamientos',pk)
    if not s:return error('not_found',404)
    if kind=='photo':obj=s.photos.filter(pk=attachment).first();path=obj.path if obj else None
    elif kind=='diagram':obj=s.diagrams.filter(pk=attachment).first();path=obj.path if obj else None
    elif kind=='sheet' and attachment==0:path=s.materiales_hoja_path
    else:path=None
    if not path or not default_storage.exists(path):return error('not_found',404)
    if default_storage.size(path)>32*1024*1024:return error('file_too_large',409)
    response=FileResponse(default_storage.open(path,'rb'),as_attachment=True,filename=path.rsplit('/',1)[-1]);response['Cache-Control']='no-store';return response

@endpoint('GET',authenticated=True)
def word(request,module,pk,visit):
    if not project(request.mobile_user):return adm.word(request,module,pk,visit)
    u=request.mobile_user
    from django.http import Http404
    from reportes import views as reports
    from site_survey import views as surveys
    request.user=u
    try:
        if module=='levantamientos' and not visit and target(u,module,pk):response=surveys.export_word(request,pk)
        elif module=='fotograficos' and not visit and target(u,module,pk):response=reports.fotografico_export(request,pk)
        elif module=='reportes' and report_scope(u).filter(pk=pk).exists():
            response=reports.export_visit_word(request,pk,visit) if visit else reports.export_word(request,pk)
        elif module=='memorias' and not visit:
            m=target(u,module,pk)
            if not m:return error('not_found',404)
            if m.report_id:response=reports.memoria_tecnica_download(request,m.report_id)
            else:
                request.path=f'/reportes/memorias-tecnicas/{pk}/descargar/';response=reports.memoria_tecnica_standalone_download(request,pk)
        else:return error('not_found',404)
    except Http404:return error('not_found',404)
    if response.status_code!=200 or 'wordprocessingml' not in response.get('Content-Type',''):return error('document_unavailable',409)
    response['Cache-Control']='no-store';return response


@endpoint('POST',authenticated=True)
def memory_photo(request,pk):
    import base64, io
    from dashboard.models import ReportPhoto
    from dashboard.notifications import admins_and, notify_users, report_people
    u=request.mobile_user
    if u.role!='admin' and not project(u):return error('forbidden',403)
    try:
        if request.content_type!='application/json' or len(request.body)>2_000_000:raise ValueError
        data=json.loads(request.body)
        raw=base64.b64decode(data['image'],validate=True)
        desc=op.text(data,'description',1000)
        section=op.text(data,'section',40) or 'annex'
        if section not in ('intro','architecture','physical','technologies','security','materials','annex'):section='annex'
        if not raw or len(raw)>1_500_000:raise ValueError
        with Image.open(io.BytesIO(raw)) as im:
            if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>16_000_000:raise ValueError
            im.load();im.thumbnail((2400,2400));out=io.BytesIO();im.convert('RGB').save(out,format='JPEG',quality=88)
        content=out.getvalue()
    except (ValueError,TypeError,KeyError,OSError,Image.DecompressionBombError):
        return error('invalid_image',400)
    saved=None
    try:
        with transaction.atomic():
            m=ReportTechnicalMemory.objects.select_for_update().filter(pk=pk).first()
            if not m:return error('not_found',404)
            if u.role!='admin' and m.created_by_id!=u.pk:return error('forbidden',403)
            saved=default_storage.save(f'reportes/memorias/mobile_{pk}_{uuid.uuid4().hex[:12]}.jpg',ContentFile(content))
            photo=ReportPhoto.objects.create(technical_memory=m,report=m.report,user=u,path=saved,descripcion=desc or 'Evidencia de memoria técnica',incluir_documento=True)
            placements=dict(m.image_placements or {})
            placements[str(photo.pk)]={
                'include':True,
                'include_annex':section=='annex',
                'section':section,
                'caption':photo.descripcion,
                'order':len(placements)+1,
            }
            m.image_placements=placements
            m.save(update_fields=['image_placements','updated_at'])
            notify_users(
                admins_and(report_people(m.report) if m.report else []),
                title=f'Imagen agregada a memoria técnica #{m.pk}',
                body=f'{u.name} adjuntó una fotografía a {m.project_name or "la memoria técnica"} desde la app móvil.',
                link_url=f'/reportes/memorias-tecnicas/{m.pk}/' if not m.report_id else f'/reportes/{m.report_id}/memoria-tecnica/',
                level='info',
                category='memoria_tecnica',
                target_type='memoria_tecnica',
                target_id=m.pk,
                actor=u,
                exclude_actor=True,
            )
            return reply({'status':'ok','photo_id':photo.pk,'path':saved},201)
    except Exception:
        if saved:default_storage.delete(saved)
        raise


@endpoint('POST',authenticated=True)
def memory_ai(request,pk):
    from .views import limited
    from ai_assistant import views as ai
    from reportes.views import MEMORY_AUTOFILL_TEMPLATES,_report_memory_table_suggestions,_report_memory_defaults
    from dashboard.models import Report
    u=request.mobile_user
    if u.role!='admin' and not project(u):return error('forbidden',403)
    if pk:
        m=ReportTechnicalMemory.objects.filter(pk=pk).first()
        if not m:return error('not_found',404)
        if u.role!='admin' and m.created_by_id!=u.pk:return error('forbidden',403)
    try:
        if request.content_type!='application/json' or len(request.body)>48000:raise ValueError
        data=json.loads(request.body)
        mode=str(data.get('mode') or '').strip()
        if mode not in ('refine','autofill'):raise ValueError
    except (ValueError,TypeError,KeyError):
        return error('invalid_ai_request',400)
    if limited(f'memory-ai:{u.pk}',30,300):return error('too_many_attempts',429)
    request.user=u
    if mode=='refine':
        text=str(data.get('text') or '').strip()
        if not 0<len(text)<=8000:return error('invalid_ai_request',400)
        request._body=json.dumps({'text':text}).encode()
        resp=ai.refine(request)
        if resp.status_code!=200:return error('ai_unavailable',502)
        payload=json.loads(resp.content)
        return reply({'refined_text':payload.get('refined_text',text),'warning':payload.get('warning','')})
    cats=[c for c in str(data.get('service_categories') or '').split(',') if c in dict(MEMORY_SERVICE_OPTIONS)]
    if not cats:cats=['cableado']
    suggestions={}
    for cat in cats:
        for k,v in MEMORY_AUTOFILL_TEMPLATES.get(cat,{}).items():
            if not suggestions.get(k):suggestions[k]=v
    rep=None
    rid=str(data.get('report_id') or '').strip()
    if rid.isdigit():
        rep=report_scope(u).filter(pk=int(rid)).first()
    if rep:
        for k,v in _report_memory_defaults(rep).items():
            if v and not suggestions.get(k):suggestions[k]=str(v)
    tables=_report_memory_table_suggestions(rep,cats) if rep else {}
    context_hint=str(data.get('context_hint') or '').strip()
    warning=''
    if context_hint:
        request._body=json.dumps({'text':context_hint}).encode()
        resp=ai.refine(request)
        if resp.status_code==200:
            payload=json.loads(resp.content)
            suggestions['solution_overview']=payload.get('refined_text',context_hint)
            warning=payload.get('warning','')
    return reply({'fields':suggestions,'tables':tables,'warning':warning})
