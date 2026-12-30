"""Native technical service capture. Uses existing report and offline receipt tables."""
import json
import uuid
from django.db import transaction, IntegrityError
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time
from dashboard.models import Report, ReporteVisita, ReportMaterial, ReportOfflineEvent
from dashboard.notifications import admins_and, notify_users, report_people
from reportes import views as web_reports
from .views import endpoint, reply, error, report_scope, assignment_keys
from .modules import unique_keys

FIELDS = ('cliente','direccion','ciudad','cliente_telefono','cliente_contacto','tipo_servicio','cotizacion_numero','inst_especificacion','inst_descripcion','falla_comun','falla_otro','solucion','materiales_extras','validado_por','validado_ref','notas')
ROLES = ('tecnico','tecnicos')

def allowed(user, report):
    if user.role not in ROLES: return False
    keys = unique_keys(user)
    active = report.visitas.filter(hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).first()
    # Do not let a technician assigned to a different visit take over an active one.
    if active and assignment_keys(active.personal): return bool(keys & assignment_keys(active.personal))
    return bool(keys & assignment_keys(report.tecnicos)) or any(keys & assignment_keys(v.personal) for v in report.visitas.exclude(estado_documentacion=ReporteVisita.ESTADO_FINALIZADA))

# A closed visit is a separate document, never an active tracking session.
SUMMARY_KEYS = {'inst_descripcion': 'descripcion', **{f:f for f in ('tipo_servicio','cotizacion_numero','falla_comun','falla_otro','solucion','notas','materiales_extras','validado_por','validado_ref')}}

def closed_visible(user, r, v):
    if user.role not in ROLES or not user.is_active or r.status == Report.STATUS_CANCELADO:
        return False
    keys = unique_keys(user)
    assigned = assignment_keys(v.personal) or assignment_keys(r.tecnicos)
    return bool(keys & assigned)


def closed_allowed(user, r, v):
    # Completado no equivale a informe entregado. El plazo documental sigue vigente.
    return (closed_visible(user, r, v) and not r.bloqueado_por_retraso
            and (not r.fecha_limite_entrega or timezone.now() <= r.fecha_limite_entrega))

def closed_version(r, v):
    return 'closed:' + v.updated_at.isoformat() + ':' + r.updated_at.isoformat()

def last_closed(r):
    return r.visitas.filter(hora_regreso_oficina__isnull=False, estado_documentacion=ReporteVisita.ESTADO_FINALIZADA).order_by('-finalizada_at','-id').first()

def is_last_completed(r,v):
    latest=last_closed(r)
    return r.status==Report.STATUS_COMPLETADO and latest is not None and latest.pk==v.pk

def closed_fields(r, v):
    # The current report remains authoritative for the last completed visit,
    # including edits made in the web editor after closing.
    if is_last_completed(r,v):
        return {f:getattr(r,f) or '' for f in FIELDS}
    summary = v.resumen_diario or {}
    stored = summary.get('mobile_fields', {})
    return {f: stored.get(f, summary.get(SUMMARY_KEYS[f], '') if f in SUMMARY_KEYS else (getattr(r,f) or '')) for f in FIELDS}

def closed_snapshot(r, user, v):
    summary = v.resumen_diario or {}
    final=is_last_completed(r,v)
    return {'id':r.pk,'status':r.status,'base_version':closed_version(r,v),'editable':closed_allowed(user,r,v),'can_start':r.status==Report.STATUS_ASIGNADO and allowed(user,r) and not r.esta_bloqueado_para_usuario(user),
            'fields':closed_fields(r,v),'tecnicos':r.tecnicos,'proyectista':r.proyectista,'fecha_limite_entrega':r.fecha_limite_entrega,
            'visit_id':v.pk,'fecha_real':v.fecha_real,'hora_inicio_real':v.hora_inicio_real,'hora_fin_real':v.hora_fin_real,
            'visitas':list(r.visitas.order_by('fecha','id').values('id','fecha','hora_inicio','hora_fin','personal','colaboradores_externos','fecha_salida_oficina','hora_salida_oficina','fecha_regreso_oficina','hora_regreso_oficina','estado_documentacion')),
            'materials':list(r.materials.order_by('id').values('nombre','cantidad')) if final else summary.get('materiales',[]),'photo_count':len(summary.get('fotos',[])), 'has_signature':bool(summary.get('firma_cliente') or (final and r.firma_cliente))}

def active_photo_count(r, active):
    if active is None: return r.photos.count()
    qs=r.photos.filter(incluir_documento=True,descartada=False)
    old_ids=set()
    for summary in r.visitas.exclude(pk=active.pk).values_list('resumen_diario',flat=True):
        old_ids.update(x['id'] for x in (summary or {}).get('fotos',[]) if isinstance(x,dict) and type(x.get('id')) is int)
    prior=r.visitas.exclude(pk=active.pk).filter(finalizada_at__isnull=False).order_by('-finalizada_at').first()
    if prior: qs=qs.filter(created_at__gt=prior.finalizada_at)
    return qs.exclude(pk__in=old_ids).count()

def snapshot(r, user):
    from .start10 import offer
    start_offer=offer(r,user) if r.status==Report.STATUS_ASIGNADO else {}
    active = r.visitas.filter(hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).order_by('-id').first()
    if active is None and r.status in (Report.STATUS_COMPLETADO,Report.STATUS_ASIGNADO):
        closed = last_closed(r)
        if closed and closed_visible(user,r,closed):
            return {**closed_snapshot(r,user,closed),'offline_start_visit_id':None,**start_offer}
    return {'offline_start_visit_id':None,**start_offer,'id':r.pk,'status':r.status,'base_version':r.updated_at.isoformat(), 'editable': allowed(user,r) and not r.esta_bloqueado_para_usuario(user) and r.status==Report.STATUS_EN_PROGRESO and active is not None,
            'can_start':allowed(user,r) and not r.esta_bloqueado_para_usuario(user) and r.status==Report.STATUS_ASIGNADO,
            'fields':{f:getattr(r,f) or '' for f in FIELDS}, 'tecnicos':r.tecnicos,'proyectista':r.proyectista,'fecha_limite_entrega':r.fecha_limite_entrega,
            'visit_id':active.pk if active else None, 'fecha_real':active.fecha_real if active else None,'hora_inicio_real':active.hora_inicio_real if active else None,'hora_fin_real':active.hora_fin_real if active else None,
            'visitas':list(r.visitas.order_by('fecha','id').values('id','fecha','hora_inicio','hora_fin','personal','colaboradores_externos','fecha_salida_oficina','hora_salida_oficina','fecha_regreso_oficina','hora_regreso_oficina','estado_documentacion')),
            'materials':list(r.materials.order_by('id').values('nombre','cantidad')), 'photo_count':active_photo_count(r,active),
            'photos':[{'id':p.pk,'descripcion':p.descripcion or '','created_at':p.created_at.isoformat()} for p in r.photos.filter(descartada=False).order_by('-id')[:60]],
            'has_signature':bool(r.firma_cliente)}

@endpoint('GET',authenticated=True)
def form(request,pk):
    r=report_scope(request.mobile_user).filter(pk=pk).first()
    if not r: return error('not_found',404)
    if 'visit_id' in request.GET:
        try: visit_id = int(request.GET['visit_id'])
        except (ValueError, TypeError): return error('invalid_visit',400)
        v = r.visitas.filter(pk=visit_id,hora_regreso_oficina__isnull=False,estado_documentacion=ReporteVisita.ESTADO_FINALIZADA).first()
        if not v or not closed_visible(request.mobile_user,r,v): return error('not_found',404)
        return reply(closed_snapshot(r,request.mobile_user,v))
    return reply(snapshot(r,request.mobile_user))

@endpoint('POST',authenticated=True)
def start(request,pk):
    user=request.mobile_user
    with transaction.atomic():
        r=Report.objects.select_for_update().filter(pk=pk).first()
        if not r or not report_scope(user).filter(pk=pk).exists(): return error('not_found',404)
        if not allowed(user,r) or r.esta_bloqueado_para_usuario(user): return error('forbidden',403)
        if r.status==Report.STATUS_EN_PROGRESO: return reply(snapshot(r,user))
        if r.status!=Report.STATUS_ASIGNADO: return error('invalid_state',409)
        # The original start operation selects a planned visit. Reject if that
        # visit belongs to another technician rather than silently taking it.
        pending=list(web_reports._pending_service_visits(r))
        today=timezone.localdate()
        from datetime import time
        pending.sort(key=lambda v:(0 if v.fecha and v.fecha>=today else (1 if v.fecha is None else 2),v.fecha or today,v.hora_inicio or time.min,v.id))
        if pending and assignment_keys(pending[0].personal) and not (unique_keys(user)&assignment_keys(pending[0].personal)): return error('visit_not_assigned',403)
        request.user=user
        # Reuse original notifications and departure/visit logic.
        request._body=json.dumps({'report_id':pk}).encode(); request.content_type='application/json'
        response=web_reports.live_start(request)
        if response.status_code!=200: return response
        r.refresh_from_db()
        return reply(snapshot(r,user))

@endpoint('POST',authenticated=True)
def save(request,pk):
    user=request.mobile_user
    try:
        if request.content_type!='application/json' or len(request.body)>100000: raise ValueError
        data=json.loads(request.body); event=str(uuid.UUID(data['event_id'])); version=data['base_version']; fields=data['fields']; materials=data['materials']; visit_id=data['visit_id']
        if not isinstance(version,str) or not isinstance(fields,dict) or set(fields)!=set(FIELDS) or not isinstance(materials,list) or len(materials)>200 or type(visit_id)!=int: raise ValueError
        for k,v in fields.items():
            if not isinstance(v,str) or len(v)>min(10000,Report._meta.get_field(k).max_length or 10000): raise ValueError
        for m in materials:
            if not isinstance(m,dict) or not isinstance(m.get('nombre'),str) or not 0<len(m['nombre'].strip())<=255 or type(m.get('cantidad'))!=int or not 1<=m['cantidad']<=1000000: raise ValueError
        date=parse_date(data['fecha_real']) if data.get('fecha_real') else None
        st=parse_time(data['hora_inicio_real']) if data.get('hora_inicio_real') else None
        en=parse_time(data['hora_fin_real']) if data.get('hora_fin_real') else None
        if (data.get('fecha_real') and not date) or (data.get('hora_inicio_real') and not st) or (data.get('hora_fin_real') and not en) or ((st or en) and not date) or (en and (not st or en<st)): raise ValueError
    except (ValueError,TypeError,KeyError,AttributeError): return error('invalid_payload',400)
    try:
        with transaction.atomic():
            r=Report.objects.select_for_update().filter(pk=pk).first()
            if not r or not report_scope(user).filter(pk=pk).exists() or user.role not in ROLES: return error('not_found',404)
            old=ReportOfflineEvent.objects.filter(event_id=event).first()
            if old:
                if (old.report_id,old.user_id,old.event_type)!=(pk,user.pk,'mobile_form') or old.result.get('visit_id',visit_id)!=visit_id: return error('event_conflict',409)
                return reply(old.result)
            closed = r.visitas.select_for_update().filter(pk=visit_id,hora_regreso_oficina__isnull=False,estado_documentacion=ReporteVisita.ESTADO_FINALIZADA).first()
            if closed:
                if not closed_allowed(user,r,closed): return error('report_locked',403)
                if closed_version(r,closed)!=version: return error('version_conflict',409)
                if (date,st,en)!=(closed.fecha_real,closed.hora_inicio_real,closed.hora_fin_real): return error('closed_times_immutable',400)
                summary=dict(closed.resumen_diario or {})
                summary['mobile_fields']=fields
                for f,k in SUMMARY_KEYS.items(): summary[k]=fields[f]
                summary['materiales']=materials
                if is_last_completed(r,closed) and r.firma_cliente:
                    summary['firma_cliente']=r.firma_cliente
                # Only the last visit of a completed report may update the live report fields.
                # Earlier visits always stay independent of the current report.
                if is_last_completed(r,closed):
                    for k,val in fields.items(): setattr(r,k,val or None)
                    if list(r.materials.order_by('id').values('nombre','cantidad'))!=materials:
                        r.materials.all().delete()
                        ReportMaterial.objects.bulk_create([ReportMaterial(report=r,user=user,nombre=m['nombre'].strip(),cantidad=m['cantidad']) for m in materials])
                    r.save(update_fields=[*FIELDS,'updated_at'])
                closed.resumen_diario=summary
                closed.save(update_fields=['resumen_diario','updated_at'])
                result={'status':'ok','event_id':event,'updated_at':closed_version(r,closed),'visit_id':visit_id}
                ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_form',captured_at=timezone.now(),result=result)
                notify_users(
                    admins_and(report_people(r)),
                    title=f'Formulario actualizado en Reporte #{r.pk}',
                    body=f'{user.name} actualizó los datos de la visita #{visit_id} en {r.cliente or "Sin cliente"} desde la app móvil ({len(materials)} materiales).',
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
            if r.updated_at.isoformat()!=version: return error('version_conflict',409)
            v=r.visitas.select_for_update().filter(pk=visit_id,hora_salida_oficina__isnull=False,hora_regreso_oficina__isnull=True).first()
            if not v: return error('visit_conflict',409)
            for k,val in fields.items(): setattr(r,k,val or None)
            v.fecha_real=date; v.hora_inicio_real=st; v.hora_fin_real=en; v.save(update_fields=['fecha_real','hora_inicio_real','hora_fin_real','updated_at'])
            # Preserve material rows when the form does not change them.
            existing=list(r.materials.order_by('id').values('nombre','cantidad'))
            if existing!=materials:
                r.materials.all().delete()
                ReportMaterial.objects.bulk_create([ReportMaterial(report=r,user=user,nombre=m['nombre'].strip(),cantidad=m['cantidad']) for m in materials])
            r.ultima_actividad=timezone.now(); r.save(update_fields=[*FIELDS,'ultima_actividad','updated_at'])
            result={'status':'ok','event_id':event,'updated_at':r.updated_at.isoformat(),'visit_id':visit_id}
            ReportOfflineEvent.objects.create(event_id=event,report=r,user=user,event_type='mobile_form',captured_at=timezone.now(),result=result)
            notify_users(
                admins_and(report_people(r)),
                title=f'Avance guardado en Reporte #{r.pk}',
                body=f'{user.name} guardó el formulario de servicio en {r.cliente or "Sin cliente"} desde la app móvil ({len(materials)} materiales).',
                link_url=f'/reportes/{r.pk}/monitor/',
                level='info',
                category='reportes',
                target_type='reporte',
                target_id=r.pk,
                actor=user,
                exclude_actor=True,
            )
            return reply(result)
    except IntegrityError: return error('event_conflict',409)


@endpoint('POST', authenticated=True)
def live_autosave(request, pk):
    """Sincroniza avances parciales del reporte activo al monitor en vivo sin alterar base_version."""
    user = request.mobile_user
    if user.role not in ROLES:
        return error('forbidden', 403)
    try:
        if request.content_type != 'application/json' or len(request.body) > 100000:
            raise ValueError
        data = json.loads(request.body)
        visit_id = data.get('visit_id')
        fields = data.get('fields') or {}
        materials = data.get('materials')
        if type(visit_id) is not int or not isinstance(fields, dict):
            raise ValueError
        clean_fields = {}
        for k, v in fields.items():
            if k not in FIELDS or not isinstance(v, str):
                continue
            max_len = min(10000, Report._meta.get_field(k).max_length or 10000)
            clean_fields[k] = v[:max_len] or None
        clean_materials = None
        if materials is not None:
            if not isinstance(materials, list) or len(materials) > 200:
                raise ValueError
            clean_materials = []
            for m in materials:
                if (
                    not isinstance(m, dict)
                    or not isinstance(m.get('nombre'), str)
                    or not 0 < len(m['nombre'].strip()) <= 255
                    or type(m.get('cantidad')) is not int
                    or not 1 <= m['cantidad'] <= 1000000
                ):
                    raise ValueError
                clean_materials.append({'nombre': m['nombre'].strip(), 'cantidad': m['cantidad']})
        date = parse_date(data['fecha_real']) if data.get('fecha_real') else None
        st = parse_time(data['hora_inicio_real']) if data.get('hora_inicio_real') else None
        en = parse_time(data['hora_fin_real']) if data.get('hora_fin_real') else None
        if (data.get('fecha_real') and not date) or (data.get('hora_inicio_real') and not st) or (data.get('hora_fin_real') and not en):
            date = st = en = None
    except (ValueError, TypeError, KeyError, AttributeError):
        return error('invalid_payload', 400)

    with transaction.atomic():
        r = Report.objects.select_for_update().filter(pk=pk).first()
        if not r or not report_scope(user).filter(pk=pk).exists():
            return error('not_found', 404)
        if not allowed(user, r) or r.esta_bloqueado_para_usuario(user) or r.status != Report.STATUS_EN_PROGRESO:
            return error('report_locked', 403)
        v = r.visitas.select_for_update().filter(
            pk=visit_id, hora_salida_oficina__isnull=False, hora_regreso_oficina__isnull=True
        ).first()
        if not v:
            return error('visit_conflict', 409)

        if clean_fields:
            Report.objects.filter(pk=pk).update(**clean_fields, ultima_actividad=timezone.now())
        else:
            Report.objects.filter(pk=pk).update(ultima_actividad=timezone.now())

        visit_updates = {}
        if date is not None:
            visit_updates['fecha_real'] = date
        elif (st is not None or en is not None) and not v.fecha_real:
            visit_updates['fecha_real'] = timezone.localdate()
        if st is not None:
            visit_updates['hora_inicio_real'] = st
        if en is not None:
            visit_updates['hora_fin_real'] = en
        if visit_updates:
            ReporteVisita.objects.filter(pk=v.pk).update(**visit_updates)

        if clean_materials is not None:
            existing = list(r.materials.order_by('id').values('nombre', 'cantidad'))
            if existing != clean_materials:
                r.materials.all().delete()
                ReportMaterial.objects.bulk_create([
                    ReportMaterial(report=r, user=user, nombre=m['nombre'], cantidad=m['cantidad'])
                    for m in clean_materials
                ])
    return reply({'status': 'ok', 'id': pk})
