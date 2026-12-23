import mimetypes
from pathlib import Path

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from dashboard.models import SiteSurvey, Cotizacion, SiteSurveyCotizadorAssignment
from dashboard.notifications import admins_and, notify_roles, notify_users, survey_people
from accounts.models import CustomUser
from .pdf_vista_tecnica import build_technical_pdf


def _can_upload_cotizacion(user):
    return user.is_authenticated and user.role in ['admin', 'cotizadores']


def _can_assign_cotizacion(user):
    return user.is_authenticated and user.role in ['admin', 'admin_ventas']


def _is_technical_view_user(user):
    return user.is_authenticated and user.role in ['tecnicos', 'tecnico']


def _cotizaciones_for_user(user):
    base = Cotizacion.objects.select_related(
        'site_survey',
        'user',
        'status_changed_by',
        'proyectista_reviewed_by',
        'admin_reviewed_by',
    )
    if not user or not user.is_authenticated:
        return base.none()
    if user.role in ['admin', 'admin_ventas']:
        return base
    if user.role == 'cotizadores':
        return base.filter(
            Q(user=user) |
            Q(site_survey__cotizador_asignado=user) |
            Q(site_survey__cotizador_nombre=user.name)
        )
    if user.role in ['proyectistas', 'proyectista']:
        return base.filter(
            Q(site_survey__proyectista=user.name) |
            Q(site_survey__elaboro_nombre=user.name) |
            Q(site_survey__elaboro_proyectista=user.name)
        )
    if user.role in ['tecnicos', 'tecnico']:
        return base.filter(
            Q(site_survey__tecnico_nombre__icontains=user.name) |
            Q(site_survey__personal_ejecucion__icontains=user.name)
        )
    return base.none()


@login_required
def index(request):
    user = request.user
    cotizaciones = _cotizaciones_for_user(user).order_by('-created_at')

    total_count = cotizaciones.count()
    approved_count = cotizaciones.filter(status=Cotizacion.STATUS_VALIDADA_ADMIN).count()
    pending_count = cotizaciones.filter(status__in=[Cotizacion.STATUS_PENDIENTE, Cotizacion.STATUS_VALIDADA_PROYECTISTA, Cotizacion.STATUS_RECHAZADA_PROYECTISTA]).count()
    pending_quote_surveys = [
        survey for survey in SiteSurvey.for_user(user)
        .filter(status=SiteSurvey.STATUS_APTO)
        .prefetch_related('cotizaciones')
        .order_by('status_updated_at', 'created_at')
        if not survey.has_cotizacion()
    ]
    cotizadores = CustomUser.objects.filter(role='cotizadores', is_active=True).order_by('name') if _can_assign_cotizacion(user) else []
    pending_quote_summary = {
        'total': len(pending_quote_surveys),
        'green': sum(1 for survey in pending_quote_surveys if survey.quote_alert_level() == 'green'),
        'yellow': sum(1 for survey in pending_quote_surveys if survey.quote_alert_level() == 'yellow'),
        'red': sum(1 for survey in pending_quote_surveys if survey.quote_alert_level() == 'red'),
    }

    return render(request, 'cotizaciones/index.html', {
        'cotizaciones': cotizaciones,
        'total_count': total_count,
        'approved_count': approved_count,
        'pending_count': pending_count,
        'pending_quote_surveys': pending_quote_surveys,
        'pending_quote_summary': pending_quote_summary,
        'cotizadores': cotizadores,
        'can_assign_cotizaciones': _can_assign_cotizacion(user),
    })


@login_required
def create(request):
    if not _can_upload_cotizacion(request.user):
        messages.warning(request, 'Tu rol puede consultar cotizaciones relacionadas, pero no subir nuevas cotizaciones.')
        return redirect('cotizaciones.index')

    # Only surveys approved for quotation can receive a quotation file.
    if request.user.role == 'admin':
        surveys = SiteSurvey.objects.filter(status=SiteSurvey.STATUS_APTO).order_by('-created_at')
    else:
        surveys = SiteSurvey.objects.filter(
            Q(cotizador_asignado=request.user) | Q(cotizador_nombre=request.user.name),
            status=SiteSurvey.STATUS_APTO,
        ).order_by('-created_at')

    site_survey_id = request.GET.get('site_survey_id')
    survey = None
    if site_survey_id:
        survey = surveys.filter(pk=site_survey_id).first()
        if not survey:
            messages.warning(
                request,
                'Ese Site Survey aun no esta apto para cotizar o no esta asignado a tu usuario.'
            )

    survey_context = []
    for item in surveys:
        survey_context.append({
            'id': item.id,
            'titulo_proyecto': item.titulo_proyecto or 'Sin proyecto',
            'opcion': item.opcion,
            'opcion_label': item.opcion_label(),
            'cliente_nombre': item.cliente_nombre or 'Sin cliente',
            'cliente_direccion': item.cliente_direccion or 'Sin dirección',
            'cliente_contacto': item.cliente_contacto or 'Sin contacto',
            'cliente_telefono': item.cliente_telefono or 'Sin teléfono',
            'fecha': item.fecha.isoformat() if item.fecha else '',
            'ciudad': item.ciudad or '',
            'proyectista': item.proyectista or 'Sin proyectista',
            'descripcion': item.descripcion or 'Sin descripción registrada.',
            'materiales_sugeridos': item.materiales_sugeridos or 'Sin materiales sugeridos registrados.',
            'servicios_propuestos': item.servicios_propuestos or 'Sin servicios propuestos registrados.',
            'status_label': item.status_label(),
            'status_color': item.status_color(),
        })

    return render(request, 'cotizaciones/create.html', {
        'surveys': surveys,
        'preloaded_survey': survey,
        'survey_context': survey_context,
    })


@login_required
def store(request):
    if request.method != 'POST':
        return redirect('cotizaciones.create')

    user = request.user
    if not _can_upload_cotizacion(user):
        messages.error(request, 'No tienes permiso para subir cotizaciones.')
        return redirect('cotizaciones.index')

    try:
        with transaction.atomic():
            survey_id = request.POST.get('site_survey_id')
            if user.role == 'admin':
                survey = SiteSurvey.objects.filter(pk=survey_id, status=SiteSurvey.STATUS_APTO).first()
            else:
                survey = SiteSurvey.objects.filter(
                    pk=survey_id,
                    status=SiteSurvey.STATUS_APTO,
                ).filter(
                    Q(cotizador_asignado=user) | Q(cotizador_nombre=user.name)
                ).first()

            if not survey:
                messages.error(request, 'Solo se puede subir cotizacion a un Site Survey apto para cotizar y asignado correctamente.')
                return redirect('cotizaciones.create')

            archivo = request.FILES.get('archivo')
            if not archivo:
                messages.error(request, 'Debes adjuntar un archivo de cotización.')
                return redirect('cotizaciones.create')

            extension = archivo.name.rsplit('.', 1)[-1].lower() if '.' in archivo.name else ''
            if extension != 'pdf':
                messages.error(request, 'La cotización debe subirse en formato PDF.')
                return redirect('cotizaciones.create')

            from django.core.files.storage import default_storage
            path = default_storage.save(f'cotizaciones/{archivo.name}', archivo)

            cotizacion = Cotizacion.objects.create(
                site_survey=survey,
                user=user,
                comentarios=request.POST.get('comentarios') or None,
                archivo_path=path,
                archivo_nombre=archivo.name,
            )

            notify_users(
                survey_people(survey),
                title=f'Nueva cotizacion #{cotizacion.id}',
                body=f'{user.name} subio una cotizacion para {survey.cliente_nombre or "Sin cliente"}.',
                link_url=f'/cotizaciones/{cotizacion.id}/',
                level='info',
                category='cotizaciones',
                target_type='cotizacion',
                target_id=cotizacion.id,
                actor=user,
                exclude_actor=True,
            )
            notify_roles(
                ['admin', 'admin_ventas'],
                title=f'Nueva cotizacion #{cotizacion.id}',
                body=f'{user.name} subio una cotizacion para {survey.cliente_nombre or "Sin cliente"}.',
                link_url=f'/cotizaciones/{cotizacion.id}/',
                level='info',
                category='cotizaciones',
                target_type='cotizacion',
                target_id=cotizacion.id,
                actor=user,
                exclude_actor=True,
            )

        messages.success(request, f'Cotización #{cotizacion.id} guardada con éxito.')
        return redirect('cotizaciones.index')

    except Exception as e:
        messages.error(request, f'Error al guardar la cotización: {e}')
        return redirect('cotizaciones.create')


@login_required
def assign(request, pk):
    if request.method != 'POST' or not _can_assign_cotizacion(request.user):
        messages.error(request, 'Solo el administrador o el administrador de ventas pueden asignar cotizaciones.')
        return redirect('cotizaciones.index')

    survey = get_object_or_404(SiteSurvey, pk=pk, status=SiteSurvey.STATUS_APTO)
    cotizador = CustomUser.objects.filter(
        pk=request.POST.get('cotizador_id'),
        role='cotizadores',
        is_active=True,
    ).first()
    if not cotizador:
        messages.error(request, 'Selecciona un cotizador activo válido.')
        return redirect('cotizaciones.index')

    previous = survey.cotizador_asignado
    survey.cotizador_asignado = cotizador
    survey.cotizador_nombre = cotizador.name
    survey.save(update_fields=['cotizador_asignado', 'cotizador_nombre', 'updated_at'])
    SiteSurveyCotizadorAssignment.objects.create(
        site_survey=survey,
        cotizador=cotizador,
        assigned_by=request.user,
    )

    notify_users(
        [cotizador],
        title=f'Site Survey #{survey.id} asignado para cotizar',
        body=f'{request.user.name} te asignó la cotización de {survey.cliente_nombre or "Sin cliente"}.',
        link_url=f'/cotizaciones/create/?site_survey_id={survey.id}',
        level='success',
        category='cotizaciones',
        target_type='site_survey',
        target_id=survey.id,
        actor=request.user,
        exclude_actor=True,
    )
    if previous and previous.pk != cotizador.pk:
        messages.success(request, f'La cotización fue reasignada a {cotizador.name}.')
    else:
        messages.success(request, f'La cotización fue asignada a {cotizador.name}.')
    return redirect('cotizaciones.index')


@login_required
def show(request, pk):
    user = request.user

    cotizacion = _cotizaciones_for_user(user).filter(pk=pk).first()
    if not cotizacion:
        exists = Cotizacion.objects.filter(pk=pk).exists()
        if exists:
            messages.warning(request, 'La cotización existe, pero no está relacionada con tu usuario o rol.')
        else:
            messages.warning(request, 'La cotización solicitada ya no existe o fue eliminada.')
        return redirect('cotizaciones.index')

    preview_url = None
    download_url = None
    preview_type = 'none'
    preview_extension = ''
    preview_label = 'Vista previa'
    download_label = 'Descargar archivo'
    if cotizacion.archivo_path:
        preview_extension = cotizacion.archivo_nombre.rsplit('.', 1)[-1].lower() if '.' in cotizacion.archivo_nombre else ''
        if preview_extension == 'pdf':
            preview_type = 'pdf'
            preview_url = f'/cotizaciones/{cotizacion.id}/archivo/'
            download_url = f'/cotizaciones/{cotizacion.id}/archivo/?download=1'
            if _is_technical_view_user(user):
                preview_label = 'Vista tecnica'
                download_label = 'Descargar vista tecnica'
        elif preview_extension in ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp']:
            preview_type = 'image'
            preview_url = f'/cotizaciones/{cotizacion.id}/archivo/'
            download_url = f'/cotizaciones/{cotizacion.id}/archivo/?download=1'
        elif preview_extension in ['txt', 'csv']:
            preview_type = 'text'
            preview_url = f'/cotizaciones/{cotizacion.id}/archivo/'
            download_url = f'/cotizaciones/{cotizacion.id}/archivo/?download=1'
        else:
            preview_type = 'unsupported'
            download_url = f'/cotizaciones/{cotizacion.id}/archivo/?download=1'

    return render(request, 'cotizaciones/show.html', {
        'cotizacion': cotizacion,
        'preview_url': preview_url,
        'download_url': download_url,
        'preview_type': preview_type,
        'preview_extension': preview_extension,
        'preview_label': preview_label,
        'download_label': download_label,
        'is_technical_quote_view': _is_technical_view_user(user),
        'can_review_as_proyectista': (
            cotizacion.status == Cotizacion.STATUS_PENDIENTE and (
                user.role == 'admin' or (
                    user.role in ['proyectistas', 'proyectista'] and user.name in [
                        cotizacion.site_survey.proyectista,
                        cotizacion.site_survey.elaboro_nombre,
                        cotizacion.site_survey.elaboro_proyectista,
                    ]
                )
            )
        ),
    })


@login_required
def archivo(request, pk):
    user = request.user
    cotizacion = _cotizaciones_for_user(user).filter(pk=pk).first()
    if not cotizacion or not cotizacion.archivo_path:
        raise Http404('Archivo no disponible.')

    from django.core.files.storage import default_storage

    try:
        original_path = Path(default_storage.path(cotizacion.archivo_path))
    except Exception as exc:
        raise Http404('Archivo no disponible.') from exc

    if not original_path.exists():
        raise Http404('Archivo no disponible.')

    extension = cotizacion.archivo_nombre.rsplit('.', 1)[-1].lower() if '.' in cotizacion.archivo_nombre else ''
    file_path = original_path
    filename = cotizacion.archivo_nombre

    if _is_technical_view_user(user) and extension == 'pdf':
        cache_key = f'cotizacion_{cotizacion.id}_{int(cotizacion.updated_at.timestamp())}_v2.pdf'
        technical_path = Path(settings.MEDIA_ROOT) / 'cotizaciones' / 'vista_tecnica' / cache_key
        if not technical_path.exists():
            try:
                build_technical_pdf(original_path, technical_path)
            except Exception as exc:
                return HttpResponse(
                    'Vista tecnica no disponible: no fue posible ocultar los precios de este PDF. '
                    'Verifica que el archivo sea un PDF con texto seleccionable.',
                    status=422,
                    content_type='text/plain; charset=utf-8',
                )
        file_path = technical_path
        filename = f'Vista tecnica - {Path(cotizacion.archivo_nombre).stem}.pdf'

    content_type = mimetypes.guess_type(str(file_path))[0] or 'application/octet-stream'
    response = FileResponse(open(file_path, 'rb'), content_type=content_type)
    disposition = 'attachment' if request.GET.get('download') else 'inline'
    response['Content-Disposition'] = f'{disposition}; filename="{filename}"'
    return response


@login_required
def destroy(request, pk):
    if request.method != 'POST':
        return redirect('cotizaciones.index')

    user = request.user
    if user.role == 'admin':
        cotizacion = get_object_or_404(Cotizacion, pk=pk)
    else:
        cotizacion = get_object_or_404(Cotizacion, pk=pk, user=user)
        if cotizacion.status not in [
            Cotizacion.STATUS_PENDIENTE,
            Cotizacion.STATUS_RECHAZADA_PROYECTISTA,
            Cotizacion.STATUS_RECHAZADA_ADMIN,
        ]:
            messages.error(request, 'Solo administración puede eliminar cotizaciones que ya avanzaron en revisión.')
            return redirect('cotizaciones.show', pk=pk)

    try:
        cotizacion_id = cotizacion.id
        survey = cotizacion.site_survey
        recipients = admins_and(survey_people(survey) + [cotizacion.user, user])
        from django.core.files.storage import default_storage
        if default_storage.exists(cotizacion.archivo_path):
            default_storage.delete(cotizacion.archivo_path)
        cotizacion.delete()
        notify_users(
            recipients,
            title=f'Cotizacion #{cotizacion_id} eliminada',
            body=f'La cotizacion de {survey.cliente_nombre or "Sin cliente"} fue eliminada por {user.name}.',
            link_url='/cotizaciones/',
            level='danger',
            category='cotizaciones',
            target_type='cotizacion',
            target_id=cotizacion_id,
            actor=user,
        )
        messages.success(request, 'Cotización eliminada correctamente.')
    except Exception as e:
        messages.error(request, f'Error al eliminar: {e}')

    return redirect('cotizaciones.index')


# ─── Workflow Actions ────────────────────────────────────────────────────────

def _notify_cotizacion_status(cotizacion, actor, new_status):
    survey = cotizacion.site_survey
    link_url = f'/cotizaciones/{cotizacion.id}/'

    if new_status == Cotizacion.STATUS_VALIDADA_PROYECTISTA:
        notify_users(
            [cotizacion.user],
            title=f'Cotizacion #{cotizacion.id} aceptada por proyectista',
            body=f'{survey.cliente_nombre or "Sin cliente"} paso a revision administrativa.',
            link_url=link_url,
            level='success',
            category='cotizaciones',
            target_type='cotizacion',
            target_id=cotizacion.id,
            actor=actor,
            exclude_actor=True,
        )
        notify_roles(
            ['admin'],
            title=f'Cotizacion #{cotizacion.id} lista para admin',
            body=f'{survey.cliente_nombre or "Sin cliente"} fue aceptada por el proyectista.',
            link_url=link_url,
            level='warning',
            category='cotizaciones',
            target_type='cotizacion',
            target_id=cotizacion.id,
            actor=actor,
            exclude_actor=True,
        )
    elif new_status == Cotizacion.STATUS_RECHAZADA_PROYECTISTA:
        notify_users(
            [cotizacion.user],
            title=f'Cotizacion #{cotizacion.id} rechazada por proyectista',
            body=cotizacion.observaciones_proyectista or 'Revisa las observaciones del proyectista.',
            link_url=link_url,
            level='danger',
            category='cotizaciones',
            target_type='cotizacion',
            target_id=cotizacion.id,
            actor=actor,
            exclude_actor=True,
        )
    elif new_status == Cotizacion.STATUS_VALIDADA_ADMIN:
        notify_users(
            [cotizacion.user] + survey_people(survey),
            title=f'Cotizacion #{cotizacion.id} aprobada definitivamente',
            body=f'{survey.cliente_nombre or "Sin cliente"} ya quedo aprobada por administracion.',
            link_url=link_url,
            level='success',
            category='cotizaciones',
            target_type='cotizacion',
            target_id=cotizacion.id,
            actor=actor,
            exclude_actor=True,
        )
    elif new_status == Cotizacion.STATUS_RECHAZADA_ADMIN:
        notify_users(
            [cotizacion.user] + survey_people(survey),
            title=f'Cotizacion #{cotizacion.id} rechazada por administracion',
            body=cotizacion.observaciones_admin or 'Revisa las observaciones de administracion.',
            link_url=link_url,
            level='danger',
            category='cotizaciones',
            target_type='cotizacion',
            target_id=cotizacion.id,
            actor=actor,
            exclude_actor=True,
        )

def _update_cotizacion_status(request, pk, new_status, nota_field, success_msg, warning=False):
    """Helper to update cotizacion status."""
    qs = Cotizacion.objects.select_related('site_survey', 'user')
    if request.user.role in ['proyectistas', 'proyectista']:
        qs = qs.filter(
            Q(site_survey__proyectista=request.user.name) |
            Q(site_survey__elaboro_nombre=request.user.name) |
            Q(site_survey__elaboro_proyectista=request.user.name)
        )
    cotizacion = get_object_or_404(qs, pk=pk)

    proyectista_statuses = [
        Cotizacion.STATUS_VALIDADA_PROYECTISTA,
        Cotizacion.STATUS_RECHAZADA_PROYECTISTA,
    ]
    admin_statuses = [
        Cotizacion.STATUS_VALIDADA_ADMIN,
        Cotizacion.STATUS_RECHAZADA_ADMIN,
    ]
    if new_status in proyectista_statuses and cotizacion.status != Cotizacion.STATUS_PENDIENTE:
        messages.error(request, 'La cotización ya no está pendiente de revisión por proyectista.')
        return redirect('cotizaciones.show', pk=pk)
    if new_status in admin_statuses and cotizacion.status != Cotizacion.STATUS_VALIDADA_PROYECTISTA:
        messages.error(request, 'La cotización debe estar aceptada por proyectista antes de revisión administrativa.')
        return redirect('cotizaciones.show', pk=pk)

    now = timezone.now()
    setattr(cotizacion, nota_field, request.POST.get(nota_field) or None)
    cotizacion.status = new_status
    cotizacion.status_changed_by = request.user
    cotizacion.status_updated_at = now
    if nota_field == 'observaciones_proyectista':
        cotizacion.proyectista_reviewed_by = request.user
        cotizacion.proyectista_reviewed_at = now
    elif nota_field == 'observaciones_admin':
        cotizacion.admin_reviewed_by = request.user
        cotizacion.admin_reviewed_at = now
    cotizacion.save()
    # If this cotizacion is approved by admin, mark it as the authorized one and deactivate others
    if new_status == Cotizacion.STATUS_VALIDADA_ADMIN:
        Cotizacion.objects.filter(site_survey=cotizacion.site_survey).exclude(pk=cotizacion.pk).update(is_authorized=False)
        cotizacion.is_authorized = True
        cotizacion.save(update_fields=['is_authorized'])
    _notify_cotizacion_status(cotizacion, request.user, new_status)
    if warning:
        messages.warning(request, success_msg)
    else:
        messages.success(request, success_msg)
    return redirect('cotizaciones.show', pk=pk)


@login_required
def validar_proyectista(request, pk):
    if request.method != 'POST': return redirect('cotizaciones.index')
    if request.user.role not in ['proyectistas', 'proyectista', 'admin']:
        messages.error(request, 'No tienes permisos.')
        return redirect('cotizaciones.index')
    return _update_cotizacion_status(
        request, pk,
        Cotizacion.STATUS_VALIDADA_PROYECTISTA,
        'observaciones_proyectista',
        '✅ Cotización aceptada por proyectista.'
    )


@login_required
def rechazar_proyectista(request, pk):
    if request.method != 'POST': return redirect('cotizaciones.index')
    if request.user.role not in ['proyectistas', 'proyectista', 'admin']:
        messages.error(request, 'No tienes permisos.')
        return redirect('cotizaciones.index')
    return _update_cotizacion_status(
        request, pk,
        Cotizacion.STATUS_RECHAZADA_PROYECTISTA,
        'observaciones_proyectista',
        '⚠️ Cotización rechazada por proyectista.',
        warning=True
    )


@login_required
def validar_admin(request, pk):
    if request.method != 'POST': return redirect('cotizaciones.index')
    if request.user.role != 'admin':
        messages.error(request, 'No tienes permisos.')
        return redirect('cotizaciones.index')
    return _update_cotizacion_status(
        request, pk,
        Cotizacion.STATUS_VALIDADA_ADMIN,
        'observaciones_admin',
        '✅ Cotización aprobada definitivamente.'
    )


@login_required
def rechazar_admin(request, pk):
    if request.method != 'POST': return redirect('cotizaciones.index')
    if request.user.role != 'admin':
        messages.error(request, 'No tienes permisos.')
        return redirect('cotizaciones.index')
    return _update_cotizacion_status(
        request, pk,
        Cotizacion.STATUS_RECHAZADA_ADMIN,
        'observaciones_admin',
        '⚠️ Cotización rechazada por administración.',
        warning=True
    )
