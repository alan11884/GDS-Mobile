"""Administrative mobile actions. Existing permissions remain server-side."""
from decimal import Decimal, InvalidOperation
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from dashboard.models import Report, ReporteVisita, ReportExpense, ReportMaterial, SiteSurvey, SiteSurveyActivity, ReporteFotografico, ReportTechnicalMemory, Notification
from .models import MobileSession
from .views import endpoint, reply, error, assignment_keys
from . import operations09 as op

User=get_user_model()

def options(items): return [dict(value=str(k),label=str(v)) for k,v in items]
def editable_account(actor,obj): return obj is not None and obj.pk!=actor.pk and obj.role!='admin' and not obj.is_staff and not obj.is_superuser

def account_fields(obj=None):
    return [op.field('name','Nombre',getattr(obj,'name',''),required=True),op.field('email','Correo',getattr(obj,'email',''),required=True),op.field('role','Rol',getattr(obj,'role','tecnicos'),options=options([(k,v) for k,v in User.ROLE_CHOICES if k!='admin']),required=True)]

REPORT_FIELDS={'cliente':255,'direccion':1500,'ciudad':255,'cliente_telefono':255,'cliente_contacto':255,'tipo_servicio':255,'cotizacion_numero':255,'inst_especificacion':4000,'inst_descripcion':4000,'falla_comun':255,'falla_otro':255,'solucion':4000,'materiales_extras':4000,'validado_por':255,'validado_ref':255,'notas':4000,'forma_pago':255}
SURVEY_FIELDS={'titulo_proyecto':255,'cliente_nombre':255,'cliente_direccion':1500,'cliente_telefono':255,'cliente_contacto':255,'area':255,'descripcion':4000,'materiales_sugeridos':4000,'servicios_propuestos':4000,'asistentes_levantamiento':2000,'personal_ejecucion':2000}
PHOTO_FIELDS={'cliente':255,'direccion':2000,'servicio':3000,'introduccion':4000,'preparado_por':255,'revisado_por':255,'firma_nombre':255,'firma_cargo':255}
MEMORY_FIELDS={'project_name':255,'client_name':255,'client_address':2000,'client_phone':255,'client_contact':255,'client_city':255,'service_type':255,'client_context':4000,'objective':4000,'audience':2000,'limitations':4000,'solution_overview':4000,'architecture':4000,'physical_connectivity':4000,'technologies':4000,'network_services':4000,'security_notes':4000,'equipment_inventory':4000,'annexes':4000,'prepared_by':255,'reviewed_by':255}

def inputs(spec,obj=None): return [op.field(k,k.replace('_',' ').capitalize(),getattr(obj,k,'')) for k in spec]
def assign_field(key,label,roles,value=''): return op.field(key,label,value,options=[{'value':'','label':'Sin asignar'}]+op.choices(roles,True))
def name_id(value,roles):
    ids=[c['value'] for c in op.choices(roles,True) if User.objects.filter(pk=c['value'],name=value).exists()]
    return ids[0] if len(ids)==1 else ''
def chosen(p,key,roles):
    value=op.text(p,key,20)
    if not value:return ''
    if value not in {c['value'] for c in op.choices(roles,True)}:raise op.Invalid(key)
    return op.person(p,key,roles).name

def idle(r): return r.status==Report.STATUS_ASIGNADO and not r.visitas.filter(hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).exists() and not r.visitas.filter(estado_documentacion=ReporteVisita.ESTADO_EN_PROGRESO).exists()
def pending_visits(r): return r.visitas.filter(estado_documentacion=ReporteVisita.ESTADO_PENDIENTE,hora_salida_oficina__isnull=True)
def expense_fields(e=None): return [op.field('category','Categoría',getattr(e,'category','otro'),options=options(ReportExpense.CATEGORY_CHOICES),required=True),op.field('concept','Concepto',getattr(e,'concept',''),required=True),op.field('amount','Importe MXN',getattr(e,'amount',''),required=True),op.field('expense_date','Fecha AAAA-MM-DD',getattr(e,'expense_date',timezone.localdate()),required=True),op.field('recipient','Beneficiario',getattr(e,'recipient','')),op.field('notes','Notas',getattr(e,'notes',''))]

def get_target(module,pk,lock=False):
    model={'reportes':Report,'usuarios':User,'levantamientos':SiteSurvey,'fotograficos':ReporteFotografico,'memorias':ReportTechnicalMemory}.get(module)
    if not model or not pk:return None
    return (model.objects.select_for_update() if lock else model.objects).filter(pk=pk).first()

def extra_actions(actor,module,obj):
    if actor.role!='admin':return []
    a=op.action; f=op.field
    if obj is None:
        if module=='notificaciones':return [a('a11_read_all','Marcar todas mis notificaciones como leídas')]
        if module=='usuarios':return [a('a11_user_create','Crear usuario',f('username','Usuario',required=True),*account_fields(),f('password','Contraseña inicial',required=True))]
        if module=='levantamientos':return [a('a11_survey_create','Nuevo levantamiento',*inputs(SURVEY_FIELDS),f('ciudad','Ciudad'),f('fecha','Fecha AAAA-MM-DD',timezone.localdate(),required=True),assign_field('project','Proyectista',op.PROJECT),assign_field('tech','Técnico',op.TECH))]
        if module=='fotograficos':return [a('a11_photo_create','Nuevo reporte fotográfico (datos generales)',*inputs(PHOTO_FIELDS),f('fecha','Fecha AAAA-MM-DD',timezone.localdate(),required=True))]
        if module=='memorias':
            from .project12 import memory_fields
            return [a('a11_memory_create','Nueva memoria técnica',*memory_fields(actor))]
        return []
    if module=='usuarios' and editable_account(actor,obj):
        # Legacy assignments use names; changing those or roles needs a coordinated migration.
        return [a('a11_user_edit','Editar datos de cuenta',*account_fields(obj)),a('a11_user_password','Restablecer contraseña y revocar sesiones',f('password','Nueva contraseña',required=True))]
    if module=='reportes':
        r=obj; result=[]
        if r.status!=Report.STATUS_CANCELADO:
            if r.status!=Report.STATUS_EN_PROGRESO:result.append(a('a11_deadline','Establecer fecha límite documental',f('deadline','Fecha ISO con zona horaria (vacío = sin límite)',r.fecha_limite_entrega.isoformat() if r.fecha_limite_entrega else ''),f('reason','Motivo',required=True)))
            can_schedule = idle(r)
            # Avoid modifying the active technician's base version while in the field.
            if r.status!=Report.STATUS_EN_PROGRESO:
                transport = [op.vehicle_field(r.vehicle_id)]
                if can_schedule:
                    driver_choices = op.driver_options()
                    visits = list(pending_visits(r).order_by('fecha', 'pk'))
                    for visit in visits:
                        driver = op.driver_field(driver_choices, visit)
                        driver['key'] = f'conductor_id_{visit.pk}'
                        driver['label'] = f'Conductor · visita #{visit.pk} · {visit.fecha or "Sin fecha"}'
                        transport.append(driver)
                result.append(a('a11_report_edit','Editar datos del servicio',*inputs(REPORT_FIELDS,r), *transport,
                    f('lat','Latitud',format(r.lat, 'f') if r.lat is not None else ''),
                    f('lng','Longitud',format(r.lng, 'f') if r.lng is not None else '')))
                result.append(a('a11_report_project','Asignar proyectista',assign_field('project','Proyectista',op.PROJECT,name_id(r.proyectista,op.PROJECT))))
            if can_schedule:
                if not r.visitas.filter(hora_salida_oficina__isnull=False).exists() and not r.visitas.filter(estado_documentacion=ReporteVisita.ESTADO_FINALIZADA).exists():
                    result.append(a('a11_cancel','Cancelar servicio sin iniciar',f('confirm','Escribe CANCELAR',required=True)))
                for v in visits:
                    selected=','.join(c['value'] for c in op.choices(op.TECH,True) if assignment_keys(User.objects.get(pk=c['value']).name)&assignment_keys(v.personal))
                    fields=op.visit_fields(); values={'tecnico':selected,'fecha':v.fecha,'inicio':v.hora_inicio.strftime('%H:%M') if v.hora_inicio else '', 'fin':v.hora_fin.strftime('%H:%M') if v.hora_fin else '', 'colaboradores':v.colaboradores_externos or ''}
                    for field in fields:field['value']=str(values[field['key']] or '')
                    fields.append(op.driver_field(driver_choices, v))
                    result.append(a('a11_visit_edit_'+str(v.pk),f'Reprogramar visita #{v.pk}',*fields))
        if r.status==Report.STATUS_EN_PROGRESO:return result
        if idle(r):
            result.append(a('a11_material_add','Agregar material al reporte',f('nombre','Material',required=True),f('cantidad','Cantidad',required=True)))
            for m in r.materials.all()[:100]:
                result.append(a('a11_material_edit_'+str(m.pk),f'Editar material: {m.nombre}',f('nombre','Material',m.nombre,required=True),f('cantidad','Cantidad',m.cantidad,required=True)))
                result.append(a('a11_material_delete_'+str(m.pk),f'Quitar material: {m.nombre}',f('confirm','Escribe ELIMINAR',required=True)))
        result.append(a('a11_expense_add','Registrar gasto administrativo',*expense_fields()))
        for e in r.admin_expenses.all()[:100]:
            if not e.is_external:
                result.append(a('a11_expense_edit_'+str(e.pk),f'Editar gasto #{e.pk}: {e.concept} (${e.amount})',*expense_fields(e)))
                result.append(a('a11_expense_delete_'+str(e.pk),f'Eliminar gasto #{e.pk}: {e.concept}',f('confirm','Escribe ELIMINAR',required=True)))
        return result
    if module=='levantamientos':
        return [a('a11_survey_force','Cambiar estado administrativo',f('status','Estado',obj.status,options=options(SiteSurvey.STATUS_CHOICES),required=True),f('reason','Justificación',required=True)),a('a11_survey_edit','Editar datos generales',*inputs({k:v for k,v in SURVEY_FIELDS.items() if k not in ('materiales_sugeridos','servicios_propuestos')},obj),
                f('ciudad','Ciudad',obj.ciudad),
                f('lat','Latitud',str(obj.lat) if obj.lat is not None else ''),
                f('lng','Longitud',str(obj.lng) if obj.lng is not None else '')),
                a('a11_survey_assign','Asignar personal',assign_field('project','Proyectista',op.PROJECT,name_id(obj.proyectista,op.PROJECT)),assign_field('tech','Técnico',op.TECH,name_id(obj.tecnico_nombre,op.TECH)))]
    if module=='fotograficos':return [a('a11_photo_edit','Editar datos del reporte fotográfico',*inputs(PHOTO_FIELDS,obj))]
    if module=='memorias':
        from .project12 import memory_fields
        result=[a('a11_memory_edit','Editar memoria técnica completa',*memory_fields(actor,obj))]
        if not obj.report_id:
            result.append(a('a11_memory_delete','Eliminar memoria independiente',f('confirm','Escribe ELIMINAR para confirmar',required=True)))
        return result
    return []

def save_fields(obj,p,spec):
    for k,n in spec.items():
        if k not in p:raise op.Invalid(k)
        setattr(obj,k,op.text(p,k,n))

def unique_identity(obj):
    if ',' in obj.name or obj.name.startswith('['):raise op.Invalid('name_format')
    keys={op.normalize_assignment(x) for x in (obj.name,obj.username,obj.email)}
    for row in User.objects.exclude(pk=obj.pk).values_list('name','username','email').iterator():
        if keys & {op.normalize_assignment(x) for x in row}:raise op.Invalid('ambiguous_identity')

def password(p,obj):
    raw=p.get('password')
    if not isinstance(raw,str) or not 8<=len(raw)<=128:raise op.Invalid('password')
    validate_password(raw,obj);return raw

def apply(actor,module,obj,key,p):
    if key=='a11_read_all':
        Notification.objects.filter(recipient=actor,read_at__isnull=True).update(read_at=timezone.now());return 0
    if key=='a11_user_create':
        role=op.text(p,'role',50,True); email=op.text(p,'email',254,True);validate_email(email)
        if role not in dict(User.ROLE_CHOICES) or role=='admin':raise op.Invalid('role')
        u=User(username=op.text(p,'username',255,True),name=op.text(p,'name',255,True),email=email,role=role)
        unique_identity(u);u.set_password(password(p,u));u.save(force_insert=True);return u.pk
    if key=='a11_user_edit':
        name=op.text(p,'name',255,True);email=op.text(p,'email',254,True);role=op.text(p,'role',50,True);validate_email(email)
        if role not in dict(User.ROLE_CHOICES) or role=='admin':raise op.Invalid('role')
        if (name,email,role)!=(obj.name,obj.email,obj.role):
            keys={op.normalize_assignment(x) for x in (obj.name,obj.username,obj.email)}
            for model,columns in ((Report,('tecnicos','proyectista','cotizado_por')),(ReporteVisita,('personal',)),(SiteSurvey,('proyectista','tecnico_nombre','cotizador_nombre','asistentes_levantamiento','personal_ejecucion','soporte_nombre','elaboro_proyectista','elaboro_nombre'))):
                if any(keys & assignment_keys(v) for row in model.objects.values_list(*columns).iterator() for v in row):raise op.Invalid('account_has_legacy_assignments')
            if SiteSurvey.objects.filter(cotizador_asignado=obj).exists():raise op.Invalid('account_has_assignments')
        obj.name=name;obj.email=email;obj.role=role;unique_identity(obj);obj.save(update_fields=['name','email','role','updated_at'])
        MobileSession.objects.filter(user=obj,revoked_at__isnull=True).update(revoked_at=timezone.now())
    elif key=='a11_user_password':
        obj.set_password(password(p,obj));obj.save(update_fields=['password','updated_at']);MobileSession.objects.filter(user=obj,revoked_at__isnull=True).update(revoked_at=timezone.now())
    elif key=='a11_report_edit':
        save_fields(obj,p,REPORT_FIELDS)
        if not obj.cliente:raise op.Invalid('cliente')
        changed=[*REPORT_FIELDS,'updated_at']
        if 'vehicle_id' in p:
            obj.vehicle_id = op.transport_id(p, 'vehicle_id', obj.vehicle_id)
            changed.append('vehicle')
        selected = {k for k in p if k.startswith('conductor_id_')}
        if selected:
            if not idle(obj):
                raise op.Invalid('visita')
            for visit in pending_visits(obj).select_for_update():
                key = f'conductor_id_{visit.pk}'
                if key not in selected:
                    continue
                selected.remove(key)
                driver_id = op.transport_id(p, key, visit.conductor_id)
                if visit.conductor_id != driver_id:
                    visit.conductor_id = driver_id
                    visit.save(update_fields=['conductor', 'updated_at'])
            if selected:
                raise op.Invalid('visita')
        if 'lat' in p or 'lng' in p:
            from .client_history import client_coordinates
            if not {'lat','lng'} <= p.keys():
                raise op.Invalid('coordinates')
            coords=client_coordinates(p, decimal_places=8)
            obj.lat,obj.lng=coords['lat'],coords['lng']
            changed.extend(['lat','lng'])
        obj.save(update_fields=changed)
    elif key=='a11_report_project':
        obj.proyectista=chosen(p,'project',op.PROJECT);obj.save(update_fields=['proyectista','updated_at'])
    elif key=='a11_deadline':
        raw=op.text(p,'deadline',50);dt=parse_datetime(raw) if raw else None
        if raw and (not dt or timezone.is_naive(dt) or dt<=timezone.now()):raise op.Invalid('deadline')
        reason=op.text(p,'reason',1000,True);now=timezone.now()
        obj.fue_retrasado=obj.fue_retrasado or obj.bloqueado_por_retraso or bool(obj.fecha_limite_entrega and obj.fecha_limite_entrega<now)
        obj.fecha_limite_entrega=dt;obj.bloqueado_por_retraso=False;obj.desbloqueado_por=actor;obj.desbloqueado_at=now;obj.motivo_desbloqueo=reason
        obj.save(update_fields=['fecha_limite_entrega','bloqueado_por_retraso','fue_retrasado','desbloqueado_por','desbloqueado_at','motivo_desbloqueo','updated_at'])
        op.notify(actor,op.report_people(obj),'reportes',obj,'Plazo documental actualizado',reason)
    elif key=='a11_cancel':
        if p.get('confirm')!='CANCELAR' or not idle(obj) or obj.visitas.filter(hora_salida_oficina__isnull=False).exists() or obj.visitas.filter(estado_documentacion=ReporteVisita.ESTADO_FINALIZADA).exists():raise op.Invalid('confirm')
        obj.status=Report.STATUS_CANCELADO;obj.save(update_fields=['status','updated_at'])
        op.notify(actor,op.report_people(obj),'reportes',obj,'Servicio cancelado',obj.cliente or '')
    elif key.startswith('a11_visit_edit_'):
        v=pending_visits(obj).select_for_update().get(pk=int(key.rsplit('_',1)[1])); old=op.assignment_keys(v.personal)
        techs,fields=op.parse_visit(p)
        fields['conductor_id'] = op.transport_id(p, 'conductor_id', v.conductor_id)
        # Preserve technicians from other visits and legacy assignments not attributable to this visit.
        names=op.assignment_keys(obj.tecnicos)
        if old!=op.assignment_keys(fields['personal']):
            raw=obj.tecnicos or ''; existing=json.loads(raw) if raw.strip().startswith('[') else [x.strip() for x in raw.split(',') if x.strip()]
            if not isinstance(existing,list) or not all(isinstance(x,str) for x in existing):raise op.Invalid('legacy_assignments')
            other=set()
            for personal in obj.visitas.exclude(pk=v.pk).values_list('personal',flat=True):other.update(assignment_keys(personal))
            new_keys=assignment_keys(fields['personal']);removed=old-new_keys-other
            # Reject aliases that would leave former technicians assigned through the report.
            for u in User.objects.filter(role__in=op.TECH):
                aliases={op.normalize_assignment(x) for x in (u.name,u.username,u.email)}
                if aliases & removed and aliases & (names-removed) and not aliases & (other|new_keys):raise op.Invalid('ambiguous_legacy_assignment')
            existing=[x for x in existing if op.normalize_assignment(x) not in removed]
            retained={op.normalize_assignment(x) for x in existing}
            for t in techs:
                if op.normalize_assignment(t.name) not in retained:existing.append(t.name)
            obj.tecnicos=', '.join(existing)
        for k,val in fields.items():setattr(v,k,val)
        v.save();obj.fecha=obj.visitas.order_by('fecha','id').first().fecha;obj.save(update_fields=['tecnicos','fecha','updated_at']);op.notify(actor,techs,'reportes',obj,f'Visita #{v.pk} actualizada',obj.cliente or '')
    elif key.startswith('a11_material_'):
        m=None if key=='a11_material_add' else obj.materials.select_for_update().get(pk=int(key.rsplit('_',1)[1]))
        if key.startswith('a11_material_delete_'):
            if p.get('confirm')!='ELIMINAR':raise op.Invalid('confirm')
            m.delete()
        else:
            if m is None:m=ReportMaterial(report=obj,user=actor)
            m.nombre=op.text(p,'nombre',255,True);m.cantidad=int(op.text(p,'cantidad',8,True))
            if not 1<=m.cantidad<=1000000:raise op.Invalid('cantidad')
            m.save()
        obj.save(update_fields=['updated_at'])
    elif key.startswith('a11_expense_'):
        e=None if key=='a11_expense_add' else obj.admin_expenses.select_for_update().get(pk=int(key.rsplit('_',1)[1]))
        if e and e.is_external:raise op.Invalid('external')
        if key.startswith('a11_expense_delete_'):
            if p.get('confirm')!='ELIMINAR' or e.receipt:raise op.Invalid('receipt_or_confirm')
            e.delete()
        else:
            if e is None:e=ReportExpense(report=obj,created_by=actor)
            e.category=op.text(p,'category',30,True);e.concept=op.text(p,'concept',255,True);e.amount=Decimal(op.text(p,'amount',20,True));e.expense_date=parse_date(op.text(p,'expense_date',10,True));e.recipient=op.text(p,'recipient',255);e.notes=op.text(p,'notes',3000)
            if e.category not in dict(ReportExpense.CATEGORY_CHOICES) or not e.amount.is_finite() or not 0<e.amount<=Decimal('9999999999.99') or e.amount!=e.amount.quantize(Decimal('.01')) or not e.expense_date:raise op.Invalid('expense')
            e.save()
        obj.save(update_fields=['updated_at'])
    elif key=='a11_survey_force':
        status=op.text(p,'status',50,True);reason=op.text(p,'reason',2000,True)
        if status not in dict(SiteSurvey.STATUS_CHOICES):raise op.Invalid('status')
        if status in ('validado','apto') and obj.support_review_pending():
            obj.soporte_materiales_status='validado';obj.soporte_materiales_changed_by=actor;obj.soporte_materiales_updated_at=timezone.now()
        obj.status=status;obj.status_changed_by=actor;obj.status_updated_at=timezone.now();obj.admin_notas_texto=reason;obj.save()
        SiteSurveyActivity.objects.create(site_survey=obj,user=actor,event='updated',field='status')
        recipients=op.admins_and(op.survey_people(obj))
        if status=='apto':recipients=op.admins_and(list(recipients)+([obj.cotizador_asignado] if obj.cotizador_asignado else list(op.users_by_role('cotizadores'))))
        op.notify(actor,recipients,'levantamientos',obj,'Estado administrativo actualizado',reason)
    elif key.startswith('a11_survey_'):
        create=obj is None
        if create:
            obj=SiteSurvey(fecha=parse_date(op.text(p,'fecha',10,True)))
        if create or key=='a11_survey_edit':
            from .client_history import client_coordinates
            if 'ciudad' in p:
                obj.ciudad=op.text(p,'ciudad')
            if 'lat' in p or 'lng' in p:
                if not {'lat','lng'} <= p.keys():
                    raise ValueError('coordinates')
                coords=client_coordinates(p)
                obj.lat,obj.lng=coords['lat'],coords['lng']
            save_fields(obj,p,SURVEY_FIELDS if create else {k:v for k,v in SURVEY_FIELDS.items() if k not in ('materiales_sugeridos','servicios_propuestos')})
            if not obj.titulo_proyecto or not obj.cliente_nombre or (create and not obj.fecha):raise op.Invalid('survey')
            from site_survey.views import _sync_cliente_from_site_payload
            obj.cliente_ref=_sync_cliente_from_site_payload({k:getattr(obj,k) for k in (*SURVEY_FIELDS, 'ciudad')})
        if create or key=='a11_survey_assign':obj.proyectista=chosen(p,'project',op.PROJECT);obj.tecnico_nombre=chosen(p,'tech',op.TECH)
        obj.save();SiteSurveyActivity.objects.create(site_survey=obj,user=actor,event='created' if create else 'updated');op.notify(actor,op.admins_and(op.survey_people(obj)),'levantamientos',obj,'Levantamiento actualizado',obj.cliente_nombre or '')
        from .technician10 import sync_site_survey_folder
        transaction.on_commit(lambda:sync_site_survey_folder(obj),robust=True)
    elif key=='a11_memory_delete':
        if obj.report_id or op.text(p,'confirm',20,True)!='ELIMINAR':raise op.Invalid('confirm')
        pk=obj.pk;obj.delete();return pk
    elif key in ('a11_memory_create','a11_memory_edit'):
        from .project12 import apply_memory
        return apply_memory(actor,obj,p)
    elif key.startswith('a11_photo_'):
        create=obj is None; spec=PHOTO_FIELDS
        if create:
            d=parse_date(op.text(p,'fecha',10,True))
            if not d:raise op.Invalid('fecha')
            obj=ReporteFotografico(created_by=actor,fecha=d)
        save_fields(obj,p,spec)
        if not obj.cliente:raise op.Invalid('nombre')
        obj.save()
    else:raise op.Invalid('action')
    return obj.pk

import uuid
import json
from django.db import IntegrityError
from django.core.exceptions import ObjectDoesNotExist, RequestDataTooBig
from .models import AdminActionReceipt11

@endpoint('GET',authenticated=True)
def menu(request,module,pk):
    u=request.mobile_user
    if u.role!='admin':return op.menu(request,module,pk)
    obj=get_target(module,pk) if pk else None
    if module not in ('reportes','usuarios','levantamientos','fotograficos','memorias','notificaciones') or (module=='notificaciones' and pk):
        return op.menu(request,module,pk)
    if pk and obj is None:return error('not_found',404)
    return reply({'version':op.version(obj),'actions':op.actions(u,module,obj)+extra_actions(u,module,obj)})

@endpoint('POST',authenticated=True)
def execute(request,module,pk):
    try:
        if request.content_type!='application/json' or len(request.body)>80000:return error('invalid_action_payload',400)
        data=json.loads(request.body)
        key=data['action']
        if not isinstance(key,str):raise ValueError
    except (ValueError,TypeError,KeyError,RequestDataTooBig):return error('invalid_action_payload',400)
    if not key.startswith('a11_'):return op.execute(request,module,pk)
    if request.mobile_user.role!='admin':return error('forbidden',403)
    try:
        event=uuid.UUID(data['event_id']);p=data['fields'];expected=data['version']
        if not isinstance(p,dict) or not isinstance(expected,str):raise ValueError
        with transaction.atomic():
            actor=User.objects.select_for_update().get(pk=request.mobile_user.pk)
            if actor.role!='admin' or not actor.is_active:return error('forbidden',403)
            prior=AdminActionReceipt11.objects.filter(event_id=event).first()
            if prior:
                if prior.actor_id!=actor.pk or prior.module!=module or prior.target_id!=pk or prior.action!=key:return error('event_conflict',409)
                return reply(prior.result)
            obj=get_target(module,pk,True) if pk else None
            if pk and obj is None:return error('not_found',404)
            if expected!=op.version(obj):return error('version_conflict',409)
            if key not in {a['key'] for a in extra_actions(actor,module,obj)}:return error('action_not_allowed',403)
            result={'status':'ok','id':apply(actor,module,obj,key,p)}
            AdminActionReceipt11.objects.create(event_id=event,actor=actor,module=module,target_id=pk,action=key,result=result)
            return reply(result)
    except ValidationError as exc:
        msg=' '.join(str(m) for m in getattr(exc,'messages',[]) if m).strip()
        return error(msg or 'invalid_fields_or_password',400)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,InvalidOperation,ObjectDoesNotExist):return error('invalid_action_payload',400)
    except IntegrityError:return error('duplicate_or_conflict',409)

@endpoint('GET', authenticated=True)
def parque_preview(request, pk):
    from reportes.external_expenses import ExternalExpensesError, fetch_external_expenses, selection_signature

    if request.mobile_user.role != 'admin':
        return error('forbidden', 403)
    if not Report.objects.filter(pk=pk).exists():
        return error('not_found', 404)
    cursor = request.GET.get('despues_de', '0')
    if not (cursor.isascii() and cursor.isdigit() and len(cursor) <= 19 and int(cursor) < 2**63):
        return error('invalid_cursor', 400)
    try:
        page = fetch_external_expenses(filters={'limite': 5, 'despues_de': int(cursor)})
    except ExternalExpensesError:
        return error('parque_unavailable', 502)

    # Issue a report- and user-specific signature only for available expenses.
    trips = {t['id']: {**t, 'expenses': []} for t in page['trips']}
    for item in page['items']:
        trip = trips.get(item.get('receipt_id'))
        if trip is None:
            return error('parque_invalid_response', 502)
        expense = {key: item.get(key) for key in (
            'concept', 'category_label', 'expense_date', 'amount', 'payment', 'imported_report_id'
        )}
        if not item['imported_report_id']:
            expense['external_id'] = item['external_id']
            expense['signature'] = selection_signature(pk, request.mobile_user.pk, item)
        trip['expenses'].append(expense)
    return reply({'trips': list(trips.values()), 'next_cursor': page['next_cursor']})


@endpoint('POST', authenticated=True)
def parque_import(request, pk):
    from reportes.external_expenses import ExternalExpensesError, import_selection

    user = request.mobile_user
    if user.role != 'admin':
        return error('forbidden', 403)
    report = Report.objects.filter(pk=pk).first()
    if not report:
        return error('not_found', 404)
    try:
        payload = json.loads(request.body)
    except (ValueError, RecursionError):
        return error('invalid_json', 400)
    try:
        summary = import_selection(report, user, payload)
    except ExternalExpensesError:
        return error('parque_selection_unconfirmed', 400)
    return reply(summary)


@endpoint('GET',authenticated=True)
def expenses(request,pk):
    if request.mobile_user.role!='admin':return error('forbidden',403)
    r=Report.objects.filter(pk=pk).first()
    if not r:return error('not_found',404)
    qs=r.admin_expenses.all()
    return reply({'total':qs.aggregate(total=Sum('amount'))['total'] or Decimal('0.00'),'count':qs.count(),'rows':list(qs.values('id','category','concept','amount','expense_date','recipient','notes','external_source')[:100])})

@endpoint('GET',authenticated=True)
def word(request,module,pk,visit):
    if request.mobile_user.role!='admin':return error('forbidden',403)
    from reportes import views as reports
    from site_survey import views as surveys
    from django.http import Http404
    request.user=request.mobile_user
    try:
        if module=='reportes': response=reports.export_visit_word(request,pk,visit) if visit else reports.export_word(request,pk)
        elif module=='levantamientos' and not visit: response=surveys.export_word(request,pk)
        elif module=='fotograficos' and not visit:response=reports.fotografico_export(request,pk)
        elif module=='memorias' and not visit:
            memory=ReportTechnicalMemory.objects.get(pk=pk)
            if memory.report_id:response=reports.memoria_tecnica_download(request,memory.report_id)
            else:
                request.path='/reportes/memorias-tecnicas/%s/descargar/'%pk
                response=reports.memoria_tecnica_standalone_download(request,pk)
        else:return error('not_found',404)
    except (Http404,ObjectDoesNotExist):return error('not_found',404)
    if response.status_code!=200:return error('document_unavailable',409)
    if 'wordprocessingml' not in response.get('Content-Type',''):return error('document_unavailable',409)
    response['Cache-Control']='no-store';return response


def _save_user_photo_base64(user_obj, raw_b64):
    import base64, binascii, io
    from PIL import Image
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage
    if not isinstance(raw_b64, str) or not raw_b64.strip():
        raise ValueError('invalid_image')
    raw = base64.b64decode(raw_b64, validate=True)
    if not raw or len(raw) > 1_200_000:
        raise ValueError('image_too_large')
    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ('PNG', 'JPEG', 'WEBP') or im.width * im.height > 16_000_000:
            raise ValueError('unsupported_format')
        im.load()
        im.thumbnail((800, 800))
        out = io.BytesIO()
        im.convert('RGB').save(out, format='JPEG', quality=88)
    content = out.getvalue()
    old_path = user_obj.photo
    new_path = default_storage.save(f'personal/user_{user_obj.pk}_{uuid.uuid4().hex[:12]}.jpg', ContentFile(content))
    user_obj.photo = new_path
    user_obj.save(update_fields=['photo', 'updated_at'])
    if old_path and old_path != new_path:
        try:
            if default_storage.exists(old_path):
                default_storage.delete(old_path)
        except Exception:
            pass
    return new_path


@endpoint('GET', authenticated=True)
def _user_photo_get(request, pk):
    from django.core.files.storage import default_storage
    from django.http import FileResponse
    actor = request.mobile_user
    if actor.role != 'admin' and actor.pk != pk:
        return error('forbidden', 403)
    target = User.objects.filter(pk=pk).first()
    if not target or not target.photo or not default_storage.exists(target.photo):
        return error('not_found', 404)
    lower = target.photo.lower()
    ctype = 'image/png' if lower.endswith('.png') else 'image/webp' if lower.endswith('.webp') else 'image/jpeg'
    fh = default_storage.open(target.photo, 'rb')
    resp = FileResponse(fh, content_type=ctype)
    resp['Cache-Control'] = 'no-store'
    return resp


@endpoint('POST', authenticated=True)
def _user_photo_post(request, pk):
    from django.core.files.storage import default_storage
    actor = request.mobile_user
    if actor.role != 'admin' and actor.pk != pk:
        return error('forbidden', 403)
    target = User.objects.filter(pk=pk).first()
    if not target:
        return error('not_found', 404)
    try:
        if request.content_type != 'application/json' or len(request.body) > 1_600_000:
            return error('invalid_payload', 400)
        data = json.loads(request.body)
        if not isinstance(data, dict):
            return error('invalid_payload', 400)
        if data.get('remove') is True:
            old_path = target.photo
            target.photo = None
            target.save(update_fields=['photo', 'updated_at'])
            if old_path:
                try:
                    if default_storage.exists(old_path):
                        default_storage.delete(old_path)
                except Exception:
                    pass
            return reply({'status': 'ok', 'photo': None})
        saved = _save_user_photo_base64(target, data.get('image'))
        return reply({'status': 'ok', 'photo': saved})
    except (ValueError, TypeError, OSError, RequestDataTooBig):
        return error('invalid_image', 400)


from django.views.decorators.csrf import csrf_exempt


@csrf_exempt
def user_photo(request, pk):
    if request.method == 'GET':
        return _user_photo_get(request, pk)
    if request.method == 'POST':
        return _user_photo_post(request, pk)
    return _user_photo_get(request, pk)
