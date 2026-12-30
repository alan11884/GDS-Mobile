"""Connected management actions for the existing GDS workflows. No new tables."""
import uuid
import json
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.db import transaction, IntegrityError
from django.core.exceptions import RequestDataTooBig
from .models import MobileSession
from .client_history import register_report_client, client_coordinates
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time, parse_datetime
from dashboard.models import (Vehicle, Report, ReporteVisita, ReportOfflineEvent, SiteSurvey, Cotizacion,
    Notification, SiteSurveyCotizadorAssignment, SiteSurveyActivity, ReportGPSPing)
from dashboard.notifications import admins_and, notify_users, survey_people, report_people, users_by_role
from .views import endpoint, reply, error, body, report_scope, assignment_keys, normalize_assignment
from .modules import surveys_for, quotes_for, unique_keys
from cotizaciones.views import _notify_cotizacion_status
from site_survey.views import _is_project_owner

ADMIN = 'admin'
PROJECT = ('proyectistas', 'proyectista')
TECH = ('tecnicos', 'tecnico')

class Invalid(ValueError): pass

def text(data, key, limit=255, required=False):
    v = data.get(key, '')
    if not isinstance(v, str) or len(v) > limit or (required and not v.strip()): raise Invalid(key)
    return v.strip()

def person(data, key, roles):
    try: pk = int(text(data, key, 20, True))
    except (ValueError, TypeError): raise Invalid(key)
    u = get_user_model().objects.filter(pk=pk, role__in=roles, is_active=True).first()
    if not u: raise Invalid(key)
    return u

def choices(roles, unique_name=False):
    users=get_user_model().objects.filter(role__in=roles,is_active=True).order_by('name','pk')
    return [{'value':str(u.pk),'label':f'{u.name} ({u.username})'} for u in users
            if not unique_name or (',' not in u.name and not u.name.startswith('[') and normalize_assignment(u.name) in unique_keys(u))]

def field(key,label,value='',options=None,required=False,multiple=False):
    return dict(key=key,label=label,value=str(value or ''),options=options or [],required=required,multiple=multiple)

def action(key,label,*fields): return dict(key=key,label=label,fields=list(fields))

def version(obj): return obj.updated_at.isoformat() if hasattr(obj,'updated_at') else ''

def target(user,module,pk,lock=False):
    if module=='reportes': qs=report_scope(user)
    elif module=='levantamientos': qs=surveys_for(user)
    elif module=='cotizaciones': qs=quotes_for(user)
    elif module=='notificaciones': qs=Notification.objects.filter(recipient=user)
    elif module=='usuarios' and user.role==ADMIN: qs=get_user_model().objects.all()
    else: return None
    # Lock the target table, not an arbitrary joined query.
    if not qs.filter(pk=pk).exists(): return None
    base=qs.model.objects
    if lock and module=='cotizaciones':
        parent=base.filter(pk=pk).values_list('site_survey_id',flat=True).first()
        if parent is None: return None
        SiteSurvey.objects.select_for_update().get(pk=parent)
    obj=(base.select_for_update() if lock else base).filter(pk=pk).first()
    return obj if qs.filter(pk=pk).exists() else None

def vehicle_field(current=None):
    options = [{'value': '', 'label': 'Sin vehículo'}]
    for vehicle in Vehicle.objects.order_by('nombre', 'pk'):
        label = f'{vehicle.nombre} · {vehicle.placas or "Sin placas"}'
        options.append({'value': str(vehicle.pk), 'label': label})
    return field('vehicle_id', 'Vehículo del servicio', current, options=options)


def drivers():
    return get_user_model().objects.filter(is_active=True).exclude(role='cliente')


def driver_options():
    return [{'value': '', 'label': 'Sin conductor'}] + [
        {'value': str(u.pk), 'label': f'{u.name} ({u.username})'}
        for u in drivers().order_by('name', 'pk')
    ]


def driver_field(options, visit=None):
    current = visit.conductor_id if visit else None
    if current and not any(o['value'] == str(current) for o in options):
        options = [*options, {'value': str(current), 'label': 'Conductor actual no disponible'}]
    return field('conductor_id', 'Conductor de la visita', current, options=options)


def transport_id(data, key, current=None):
    if key not in data:
        return current
    value = text(data, key, 19)
    if not value:
        return None
    if not value.isascii() or not value.isdigit() or not 0 < int(value) < 2**63:
        raise Invalid(key)
    pk = int(value)
    if pk != current:
        choices = Vehicle.objects.all() if key == 'vehicle_id' else drivers()
        if not choices.filter(pk=pk).exists():
            raise Invalid(key)
    return pk


def visit_fields(required=True):
    return [field('tecnico','Personal técnico',options=choices(TECH,True),required=required,multiple=True),
            field('fecha','Fecha prevista AAAA-MM-DD',timezone.localdate() if required else '',required=required),
            field('inicio','Inicio HH:mm',required=required),field('fin','Fin HH:mm',required=required),
            field('colaboradores','Colaboradores externos')]

def actions(user,module,obj):
    role=user.role
    assign_roles=(ADMIN,'admin_ventas',*PROJECT,*TECH)
    if module=='reportes' and obj is None and role in assign_roles:
        create_fields=[
            field('cliente','Cliente',required=True),
            field('direccion','Dirección'),
            field('ciudad','Ciudad'),
            field('cliente_telefono','Teléfono del cliente'),
            field('cliente_contacto','Contacto del cliente'),
            field('tipo','Tipo de servicio',options=[{'value':'','label':'Sin especificar'},{'value':'Programado','label':'Programado'},{'value':'Falla','label':'Falla'}]),
            field('cotizacion_numero','N.º de cotización'),
            field('forma_pago','Forma de pago'),
            field('inst_especificacion','Especificación técnica'),
            field('descripcion','Descripción del servicio'),
            field('falla_comun','Falla común'),
            field('falla_otro','Otra falla'),
            field('solucion','Solución aplicada'),
            field('materiales_extras','Materiales extras'),
            field('validado_por','Validado por'),
            field('validado_ref','Referencia de validación'),
            field('notas','Notas adicionales'),
            field('proyectista','Proyectista',options=[{'value':'','label':'Sin asignar'}]+choices(PROJECT,True)),
        ]
        if role==ADMIN:
            create_fields.extend([vehicle_field(), driver_field(driver_options())])
            create_fields.append(field('plazo','Entrega (AAAA-MM-DDTHH:mm; opcional)'))
        return [action('crear','Crear servicio y asignar visita',*create_fields,*visit_fields(required=False))]
    if obj is None: return []
    if module=='usuarios':
        if role!=ADMIN or obj.pk==user.pk or obj.role==ADMIN or obj.is_superuser or obj.is_staff: return []
        return [action('desactivar' if obj.is_active else 'activar', 'Desactivar cuenta y revocar sesiones' if obj.is_active else 'Reactivar cuenta')]
    if module=='notificaciones': return [] if obj.read_at else [action('leer','Marcar como leída')]
    if module=='reportes':
        result=[]
        if role in assign_roles and obj.status in (Report.STATUS_ASIGNADO, Report.STATUS_EN_PROGRESO) and not obj.visitas.filter(hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).exists():
            fields = visit_fields()
            if role == ADMIN:
                fields.append(driver_field(driver_options()))
            result.append(action('visita','Agregar visita programada',*fields))
        if role in (ADMIN,'admin_ventas') and obj.status!=Report.STATUS_CANCELADO:
            result.append(action('plazo','Otorgar prórroga documental',field('horas','Horas adicionales','24',required=True),field('motivo','Motivo',required=True)))
        if role in (ADMIN,'admin_ventas','cotizadores') and obj.status!=Report.STATUS_CANCELADO:
            result.append(action(
                'datos_cliente',
                'Datos del cliente y ubicación',
                field('cliente','Cliente',obj.cliente or '',required=True),
                field('cliente_contacto','Contacto (por quién preguntar)',obj.cliente_contacto or ''),
                field('cliente_telefono','Teléfono del cliente',obj.cliente_telefono or ''),
                field('direccion','Dirección',obj.direccion or '',required=True),
                field('ciudad','Ciudad',obj.ciudad or ''),
                field('lat','Latitud',str(obj.lat) if obj.lat is not None else ''),
                field('lng','Longitud',str(obj.lng) if obj.lng is not None else ''),
                field('inst_descripcion','Trabajo a realizar',obj.inst_descripcion or ''),
                field('forma_pago','Forma de pago',obj.forma_pago or ''),
                field('notas','Notas generales',obj.notas or ''),
            ))
            result.append(action('forma_pago','Actualizar forma de pago',field('forma_pago','Forma de pago',obj.forma_pago or '')))
        return result
    if module=='levantamientos':
        s=obj; owner=role==ADMIN or _is_project_owner(user,s)
        result=[]
        if owner and s.is_editable():
            result.extend([action('editar_survey','Editar datos técnicos',field('descripcion','Descripción',s.descripcion),field('materiales','Materiales sugeridos',s.materiales_sugeridos),field('servicios','Servicios propuestos',s.servicios_propuestos)),action('revision','Enviar a revisión administrativa')])
        if owner and s.support_review_required() and s.soporte_materiales_status in ('pendiente','cambios'):
            result.append(action('revision_soporte','Enviar materiales a soporte'))
        if role in (ADMIN,'soporte_tecnico') and s.support_review_required() and s.soporte_materiales_status=='revision':
            result.extend([action('soporte_validar','Validar materiales',field('nota','Observaciones')),action('soporte_cambios','Solicitar cambios de materiales',field('nota','Motivo',required=True))])
        if role==ADMIN and s.status=='revision':
            result.extend([action('survey_validar','Validar Site Survey',field('nota','Observaciones')),action('survey_rechazar','Solicitar cambios del Site Survey',field('nota','Motivo',required=True))])
        if owner and s.can_be_marked_apto() and not s.support_review_pending(): result.append(action('apto','Liberar para cotización'))
        if role in (ADMIN,'admin_ventas') and s.status=='apto':
            current_cot=str(s.cotizador_asignado_id) if s.cotizador_asignado_id else ''
            result.append(action('asignar_cotizador','Reasignar cotizador' if current_cot or s.cotizador_nombre else 'Asignar cotizador',field('cotizador','Cotizador',current_cot,options=choices(('cotizadores',)),required=True)))
        return result
    if module=='cotizaciones':
        owner=role==ADMIN or _is_project_owner(user,obj.site_survey)
        if owner and obj.status=='pendiente': return [action('quote_aceptar','Aceptar revisión de proyectista',field('nota','Observaciones')),action('quote_rechazar','Rechazar revisión de proyectista',field('nota','Motivo',required=True))]
        if role==ADMIN and obj.status=='validada_proyectista': return [action('quote_final','Aprobar definitivamente',field('nota','Observaciones')),action('quote_no','Rechazar cotización',field('nota','Motivo',required=True))]
    return []

def _parse_optional_visit(data, required=True):
    raw_techs = text(data, 'tecnico', 500, required)
    users = []
    if raw_techs:
        ids = [x.strip() for x in raw_techs.split(',') if x.strip()]
        if not 1 <= len(ids) <= 20 or len(set(ids)) != len(ids):
            raise Invalid('tecnicos')
        users = [person({'tecnico': i}, 'tecnico', TECH) for i in ids]
        if any(',' in u.name or u.name.startswith('[') or normalize_assignment(u.name) not in unique_keys(u) for u in users):
            raise Invalid('tecnico_ambiguo')
    raw_fecha = text(data, 'fecha', 10, required)
    raw_st = text(data, 'inicio', 8, required)
    raw_en = text(data, 'fin', 8, required)
    date = parse_date(raw_fecha) if raw_fecha else None
    st = parse_time(raw_st) if raw_st else None
    en = parse_time(raw_en) if raw_en else None
    if (raw_fecha and not date) or (raw_st and not st) or (raw_en and not en):
        raise Invalid('horarios')
    if (st and st.tzinfo) or (en and en.tzinfo):
        raise Invalid('horarios')
    if st and en and en <= st:
        raise Invalid('horarios')
    return users, dict(
        fecha=date,
        hora_inicio=st,
        hora_fin=en,
        personal=', '.join(u.name for u in users) if users else None,
        colaboradores_externos=text(data, 'colaboradores', 1000) or None,
    )

def parse_visit(data):
    return _parse_optional_visit(data, required=True)

def notify(actor, users, module, obj, title, message='', level='info'):
    target_type={'reportes':'reporte','levantamientos':'site_survey','cotizaciones':'cotizacion'}[module]
    link={'reportes':f'/reportes/{obj.pk}/edit/','levantamientos':f'/site-survey/{obj.pk}/edit/','cotizaciones':f'/cotizaciones/{obj.pk}/'}[module]
    notify_users(users,title=title,body=message,link_url=link,level=level,category='site_survey' if module=='levantamientos' else module,target_type=target_type,target_id=obj.pk,actor=actor,exclude_actor=True)

def create_report(user,data,event):
    techs,v= _parse_optional_visit(data, required=False)
    vehicle_id = None
    if user.role == ADMIN:
        vehicle_id = transport_id(data, 'vehicle_id')
        v['conductor_id'] = transport_id(data, 'conductor_id')
    deadline=text(data,'plazo',50) if user.role==ADMIN else ''
    dt=parse_datetime(deadline) if deadline else None
    if deadline and not dt:
        d_only = parse_date(deadline)
        if d_only:
            from datetime import datetime, time
            dt = datetime.combine(d_only, time(23, 59))
    if dt and timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    if deadline and (not dt or dt<=timezone.now()): raise Invalid('plazo')
    tipo=text(data,'tipo',255,False)
    if tipo and tipo not in ('Programado','Falla'): raise Invalid('tipo')
    proj_id=text(data,'proyectista',20)
    proj_user=person({'proyectista':proj_id},'proyectista',PROJECT) if proj_id else None
    r=Report.objects.create(
        vehicle_id=vehicle_id,
        **client_coordinates(data),
        cliente=text(data,'cliente',255,True),
        direccion=text(data,'direccion',1500,False) or None,
        ciudad=text(data,'ciudad') or None,
        cliente_telefono=text(data,'cliente_telefono') or None,
        cliente_contacto=text(data,'cliente_contacto') or None,
        tipo_servicio=tipo or None,
        cotizacion_numero=text(data,'cotizacion_numero') or None,
        forma_pago=text(data,'forma_pago') or None,
        inst_especificacion=text(data,'inst_especificacion',4000) or None,
        inst_descripcion=text(data,'descripcion',4000) or None,
        falla_comun=text(data,'falla_comun') or None,
        falla_otro=text(data,'falla_otro') or None,
        solucion=text(data,'solucion',4000) or None,
        materiales_extras=text(data,'materiales_extras',4000) or None,
        validado_por=text(data,'validado_por') or None,
        validado_ref=text(data,'validado_ref') or None,
        notas=text(data,'notas',4000) or None,
        proyectista=proj_user.name if proj_user else None,
        tecnicos=v['personal'],
        fecha=v['fecha'],
        fecha_limite_entrega=dt,
        status=Report.STATUS_ASIGNADO,
        created_by=user,
        ultima_actividad=timezone.now(),
    )
    register_report_client(r)
    if any(v.values()):
        ReporteVisita.objects.create(reporte=r,**v)
    result={'status':'ok','id':r.pk}
    ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_admin_create',result=result,captured_at=timezone.now())
    recipients=admins_and(techs + ([proj_user] if proj_user else []))
    notify(user,recipients,'reportes',r,f'Nuevo reporte #{r.pk}',r.cliente)
    return result

@endpoint('GET', authenticated=True)
def menu(request,module,pk):
    user=request.mobile_user
    obj=target(user,module,pk) if pk else None
    if pk and obj is None: return error('not_found',404)
    return reply({'version':version(obj),'actions':actions(user,module,obj)})

@endpoint('POST', authenticated=True)
def execute(request,module,pk):
    user=request.mobile_user
    try:
        if request.content_type!='application/json' or len(request.body)>40000: raise Invalid('payload')
        data=json.loads(request.body)
        key=data['action']; params=data['fields']; expected=data['version']; event=str(uuid.UUID(data['event_id']))
        if not isinstance(key,str) or not isinstance(params,dict) or not isinstance(expected,str): raise Invalid('payload')
        with transaction.atomic():
            if module == 'reportes' and user.role != ADMIN and ('vehicle_id' in params or 'conductor_id' in params):
                return error('action_not_allowed', 403)
            assign_roles=(ADMIN,'admin_ventas',*PROJECT,*TECH)
            if module=='reportes' and not pk and key=='crear' and user.role in assign_roles:
                prior=ReportOfflineEvent.objects.filter(event_id=event).first()
                if prior:
                    if prior.user_id!=user.pk or prior.event_type!='mobile_admin_create': return error('event_conflict',409)
                    return reply(prior.result)
                return reply(create_report(user,params,event),201)
            obj=target(user,module,pk,True)
            if obj is None: return error('not_found',404)
            if module=='reportes' and key=='visita':
                prior=ReportOfflineEvent.objects.filter(event_id=event).first()
                if prior:
                    if user.role not in assign_roles or prior.user_id!=user.pk or prior.report_id!=pk or prior.event_type!='mobile_admin_visit': return error('event_conflict',409)
                    return reply(prior.result)
            if version(obj)!=expected: return error('version_conflict',409)
            if key not in {a['key'] for a in actions(user,module,obj)}: return error('action_not_allowed',403)
            result={'status':'ok','id':pk}
            if module=='notificaciones':
                obj.delete()
            elif module=='usuarios':
                obj.is_active=key=='activar'; obj.save(update_fields=['is_active','updated_at'])
                if not obj.is_active: MobileSession.objects.filter(user=obj,revoked_at__isnull=True).update(revoked_at=timezone.now())
            elif module=='reportes':
                if key=='visita':
                    techs,v=parse_visit(params)
                    if user.role == ADMIN:
                        v['conductor_id'] = transport_id(params, 'conductor_id')
                    visit=ReporteVisita.objects.create(reporte=obj,**v)
                    # Preserve legacy assignment names and do not touch completed visits.
                    raw=obj.tecnicos or ''
                    if raw.strip().startswith('['):
                        try: names=json.loads(raw); assert isinstance(names,list) and all(isinstance(n,str) for n in names)
                        except (ValueError,AssertionError): raise Invalid('asignacion_existente')
                    else: names=[x.strip() for x in raw.split(',') if x.strip()]
                    for tech in techs:
                        if normalize_assignment(tech.name) not in assignment_keys(obj.tecnicos): names.append(tech.name)
                    obj.tecnicos=', '.join(names); obj.save(update_fields=['tecnicos','updated_at'])
                    result['visit_id']=visit.pk
                    ReportOfflineEvent.objects.create(event_id=event,report=obj,user=user,event_type='mobile_admin_visit',result=result,captured_at=timezone.now())
                    notify(user,techs,'reportes',obj,f'Nueva visita #{visit.pk}',obj.cliente or '')
                elif key=='datos_cliente':
                    from decimal import Decimal, InvalidOperation
                    obj.cliente=text(params,'cliente',255,True)
                    obj.cliente_contacto=text(params,'cliente_contacto',255) or None
                    obj.cliente_telefono=text(params,'cliente_telefono',255) or None
                    obj.direccion=text(params,'direccion',1500,True)
                    obj.ciudad=text(params,'ciudad',255) or None
                    obj.inst_descripcion=text(params,'inst_descripcion',4000) or None
                    obj.forma_pago=text(params,'forma_pago',255) or None
                    obj.notas=text(params,'notas',4000) or None
                    raw_lat=text(params,'lat',30); raw_lng=text(params,'lng',30)
                    if bool(raw_lat)!=bool(raw_lng): raise Invalid('coordenadas')
                    if raw_lat and raw_lng:
                        try:
                            lat_v=Decimal(raw_lat); lng_v=Decimal(raw_lng)
                        except InvalidOperation: raise Invalid('coordenadas')
                        if not lat_v.is_finite() or not lng_v.is_finite() or abs(lat_v)>90 or abs(lng_v)>180:
                            raise Invalid('coordenadas')
                        obj.lat=lat_v.quantize(Decimal('0.0000001'))
                        obj.lng=lng_v.quantize(Decimal('0.0000001'))
                    else:
                        obj.lat=None; obj.lng=None
                    obj.ultima_actividad=timezone.now()
                    obj.save(update_fields=[
                        'cliente','cliente_contacto','cliente_telefono','direccion','ciudad',
                        'lat','lng','inst_descripcion','forma_pago','notas','ultima_actividad','updated_at'
                    ])
                    register_report_client(obj)
                    notify(
                        user,
                        admins_and(report_people(obj)),
                        'reportes',
                        obj,
                        f'Datos del cliente y ubicación actualizados #{pk}',
                        f'{obj.cliente} · Contacto: {obj.cliente_contacto or "Sin especificar"}',
                    )
                elif key=='forma_pago':
                    obj.forma_pago=text(params,'forma_pago',255) or None
                    obj.save(update_fields=['forma_pago','updated_at'])
                    notify(user,report_people(obj),'reportes',obj,f'Forma de pago actualizada #{pk}',obj.forma_pago or 'Sin especificar')
                else:
                    hrs=int(text(params,'horas',5,True)); motivo=text(params,'motivo',1000,True)
                    if not 1<=hrs<=720: raise Invalid('horas')
                    now=timezone.now()
                    obj.fue_retrasado=obj.fue_retrasado or obj.bloqueado_por_retraso or bool(obj.fecha_limite_entrega and obj.fecha_limite_entrega<now)
                    obj.fecha_limite_entrega=max(now,obj.fecha_limite_entrega or now)+timedelta(hours=hrs)
                    obj.bloqueado_por_retraso=False; obj.desbloqueado_por=user; obj.desbloqueado_at=now; obj.motivo_desbloqueo=motivo
                    obj.save(update_fields=['fecha_limite_entrega','bloqueado_por_retraso','fue_retrasado','desbloqueado_por','desbloqueado_at','motivo_desbloqueo','updated_at'])
                    notify(user,report_people(obj),'reportes',obj,f'Prórroga del reporte #{pk}',timezone.localtime(obj.fecha_limite_entrega).isoformat())
            elif module=='levantamientos':
                s=obj; now=timezone.now(); recipients=admins_and(survey_people(s)); label='Site Survey actualizado'; note=''; level='info'
                if key=='editar_survey':
                    new_values={'descripcion':text(params,'descripcion',2500),'materiales_sugeridos':text(params,'materiales',2500),'servicios_propuestos':text(params,'servicios',2000)}
                    for f,val in new_values.items():
                        if val!=(getattr(s,f) or ''):
                            SiteSurveyActivity.objects.create(site_survey=s,user=user,event='updated',field=f)
                            if f=='materiales_sugeridos':
                                s.soporte_materiales_status='pendiente'; s.soporte_materiales_notas=None; s.soporte_materiales_changed_by=None; s.soporte_materiales_updated_at=None
                            setattr(s,f,val)
                elif key=='asignar_cotizador':
                    cot=person(params,'cotizador',('cotizadores',)); s.cotizador_asignado=cot; s.cotizador_nombre=cot.name
                    SiteSurveyCotizadorAssignment.objects.create(site_survey=s,cotizador=cot,assigned_by=user); recipients=[cot]; label='Site Survey asignado para cotizar'
                elif key=='revision_soporte':
                    s.soporte_materiales_status='revision'; s.soporte_materiales_updated_at=now; s.soporte_materiales_changed_by=None; recipients=users_by_role('admin','soporte_tecnico'); label='Materiales enviados a revisión técnica'
                elif key in ('soporte_validar','soporte_cambios'):
                    s.soporte_materiales_status='validado' if key=='soporte_validar' else 'cambios'; note=text(params,'nota',2000,key=='soporte_cambios'); s.soporte_materiales_notas=note; s.soporte_materiales_updated_at=now; s.soporte_materiales_changed_by=user
                    SiteSurveyActivity.objects.create(site_survey=s,user=user,event='support_materials_validated' if key=='soporte_validar' else 'support_materials_changes_requested'); label='Materiales validados' if key=='soporte_validar' else 'Cambios técnicos solicitados'
                else:
                    s.status={'revision':'revision','survey_validar':'validado','survey_rechazar':'rechazado','apto':'apto'}[key]; s.status_changed_by=user; s.status_updated_at=now
                    if key in ('survey_validar','survey_rechazar'):
                        note=text(params,'nota',2000,key=='survey_rechazar'); s.admin_notas_texto=note
                        if key=='survey_validar' and s.support_review_pending(): s.soporte_materiales_status='validado'; s.soporte_materiales_changed_by=user; s.soporte_materiales_updated_at=now
                    if key=='revision': recipients=users_by_role('admin')
                    if key=='apto': recipients=admins_and(survey_people(s)+([s.cotizador_asignado] if s.cotizador_asignado else users_by_role('cotizadores')))
                    label=f'Site Survey: {s.get_status_display()}'
                s.save(); notify(user,recipients,module,s,f'{label} #{pk}',note or s.cliente_nombre or '',level)
            elif module=='cotizaciones':
                q=obj; now=timezone.now(); final=key in ('quote_final','quote_no'); note=text(params,'nota',2000,key in ('quote_rechazar','quote_no'))
                # Parent was locked before this quote by target().
                q.status={'quote_aceptar':'validada_proyectista','quote_rechazar':'rechazada_proyectista','quote_final':'validada_admin','quote_no':'rechazada_admin'}[key]
                q.status_changed_by=user; q.status_updated_at=now
                if final: q.admin_reviewed_by=user; q.admin_reviewed_at=now; q.observaciones_admin=note
                else: q.proyectista_reviewed_by=user; q.proyectista_reviewed_at=now; q.observaciones_proyectista=note
                if key=='quote_final':
                    Cotizacion.objects.filter(site_survey_id=q.site_survey_id).exclude(pk=q.pk).update(is_authorized=False); q.is_authorized=True
                q.save(); _notify_cotizacion_status(q,user,q.status)
            return reply(result)
    except Invalid as exc:
        detail = str(exc).strip()
        return error(f'invalid_{detail}' if detail else 'invalid_action_payload', 400)
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,RequestDataTooBig): return error('invalid_action_payload',400)
    except IntegrityError: return error('event_conflict',409)

@endpoint('GET', authenticated=True)
def report_monitor(request,pk):
    user=request.mobile_user
    if user.role not in ('admin','admin_ventas','soporte_tecnico'): return error('forbidden',403)
    r=report_scope(user).filter(pk=pk).first()
    if not r: return error('not_found',404)
    points=list(r.gps_pings.order_by('-captured_at','-id').values('lat','lng','captured_at','created_at','user__name')[:200]); points.reverse()
    visits=list(r.visitas.order_by('fecha','id').values('id','fecha','hora_inicio','hora_fin','personal','fecha_salida_oficina','hora_salida_oficina','fecha_regreso_oficina','hora_regreso_oficina','estado_documentacion'))
    materials=list(r.materials.order_by('id').values('nombre','cantidad')[:100])
    photos=[
        {
            'id':p.pk,
            'descripcion':p.descripcion or '',
            'created_at':p.created_at,
            'autor':(p.user.name if p.user else '') or '',
        }
        for p in r.photos.select_related('user').filter(descartada=False).order_by('-id')[:80]
    ]
    return reply({
        'id':r.pk,
        'cliente':r.cliente or '',
        'direccion':r.direccion or '',
        'ciudad':r.ciudad or '',
        'cliente_telefono':r.cliente_telefono or '',
        'cliente_contacto':r.cliente_contacto or '',
        'tipo_servicio':r.tipo_servicio or '',
        'cotizacion_numero':r.cotizacion_numero or '',
        'inst_especificacion':r.inst_especificacion or '',
        'inst_descripcion':r.inst_descripcion or '',
        'falla_comun':r.falla_comun or '',
        'falla_otro':r.falla_otro or '',
        'solucion':r.solucion or '',
        'materiales_extras':r.materiales_extras or '',
        'validado_por':r.validado_por or '',
        'validado_ref':r.validado_ref or '',
        'notas':r.notas or '',
        'has_signature':bool(r.firma_cliente),
        'dest_lat':str(r.lat) if r.lat is not None else '',
        'dest_lng':str(r.lng) if r.lng is not None else '',
        'status':r.status,
        'last_activity':r.ultima_actividad,
        'deadline':r.fecha_limite_entrega,
        'personnel':r.tecnicos or '',
        'proyectista':r.proyectista or '',
        'photos_count':len(photos),
        'photos':photos,
        'materials':materials,
        'visits':visits,
        'points':points,
    })


@endpoint('GET', authenticated=True)
def report_photo(request, pk, photo):
    import base64
    from django.core.files.storage import default_storage
    from django.http import FileResponse, HttpResponse
    user = request.mobile_user
    r = report_scope(user).filter(pk=pk).first()
    if not r:
        return error('not_found', 404)
    if photo == 0:
        sig = r.firma_cliente or ''
        if not sig.startswith(('data:image/png;base64,', 'data:image/jpeg;base64,', 'data:image/webp;base64,')):
            return error('not_found', 404)
        header, b64 = sig.split(',', 1)
        ctype = 'image/png' if 'png' in header else 'image/webp' if 'webp' in header else 'image/jpeg'
        try:
            raw = base64.b64decode(b64, validate=True)
        except Exception:
            return error('not_found', 404)
        resp = HttpResponse(raw, content_type=ctype)
        resp['Cache-Control'] = 'no-store'
        return resp
    p = r.photos.filter(pk=photo, descartada=False).first()
    if not p or not p.path or not default_storage.exists(p.path):
        return error('not_found', 404)
    lower = p.path.lower()
    ctype = 'image/png' if lower.endswith('.png') else 'image/webp' if lower.endswith('.webp') else 'image/jpeg'
    fh = default_storage.open(p.path, 'rb')
    resp = FileResponse(fh, content_type=ctype)
    resp['Cache-Control'] = 'no-store'
    return resp


@endpoint('GET', authenticated=True)
def live_monitor_list(request):
    user=request.mobile_user
    if user.role not in ('admin','admin_ventas','soporte_tecnico'): return error('forbidden',403)
    qs=report_scope(user).exclude(status=Report.STATUS_CANCELADO).order_by('-ultima_actividad','-id')
    items=[]
    for r in qs[:60]:
        last_ping=r.gps_pings.order_by('-captured_at','-id').values('lat','lng','captured_at','created_at','user__name').first()
        items.append({
            'id':r.pk,
            'status':r.status,
            'cliente':r.cliente or 'Sin cliente',
            'direccion':r.direccion or '',
            'ciudad':r.ciudad or '',
            'tecnicos':r.tecnicos or '',
            'tipo_servicio':r.tipo_servicio or '',
            'ultima_actividad':r.ultima_actividad,
            'fecha_limite_entrega':r.fecha_limite_entrega,
            'dest_lat':str(r.lat) if r.lat is not None else '',
            'dest_lng':str(r.lng) if r.lng is not None else '',
            'last_ping':last_ping,
            'photos_count':r.photos.filter(descartada=False).count(),
            'materials_count':r.materials.count(),
        })
    from dashboard.models import SiteSurvey
    surveys=[]
    for s in SiteSurvey.for_user(user).filter(en_campo=True).order_by('-ultima_actividad','-id')[:40]:
        last_ping=s.gps_pings.order_by('-captured_at','-id').values('lat','lng','captured_at','created_at','user__name').first()
        surveys.append({
            'id':s.pk,
            'titulo_proyecto':s.titulo_proyecto or f'Site Survey #{s.pk}',
            'cliente':s.cliente_nombre or 'Sin cliente',
            'direccion':s.cliente_direccion or '',
            'ciudad':s.ciudad or '',
            'proyectista':s.proyectista or '',
            'ultima_actividad':s.ultima_actividad,
            'last_ping':last_ping,
            'photos_count':s.photos.filter(descartada=False).count(),
            'diagrams_count':s.diagrams.count(),
        })
    return reply({'results':items,'surveys':surveys})
