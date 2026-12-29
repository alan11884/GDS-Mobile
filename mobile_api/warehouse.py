from pathlib import Path

from PIL import Image
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, IntegerField, OuterRef, Q, Subquery, When
from django.db.models.functions import Coalesce
from django.http import FileResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_POST

from dashboard.models import Report, ReporteVisita
from .models import MaterialList
from .views import endpoint, error, reply, report_scope

ACTIVE = (Report.STATUS_ASIGNADO, Report.STATUS_EN_PROGRESO)
TYPES = {'pdf': 'application/pdf', 'jpg': 'image/jpeg', 'png': 'image/png'}


def visible(user):
    if user.role == 'almacen':
        return Report.objects.filter(Q(status__in=ACTIVE) |
            Q(status=Report.STATUS_COMPLETADO, pk__in=MaterialList.objects.values('report_id')))
    if user.role in ('admin', 'tecnico', 'tecnicos'):
        return report_scope(user)
    return Report.objects.none()


def queue(user, params):
    latest = MaterialList.objects.filter(report_id=OuterRef('pk'))
    visit = ReporteVisita.objects.filter(reporte_id=OuterRef('pk'),
        estado_documentacion__in=['pendiente', 'en_progreso']).order_by('fecha', 'hora_inicio', 'pk')
    completed = params.get('state') == 'closed'
    reports = visible(user)
    if completed:
        reports = reports.filter(status=Report.STATUS_COMPLETADO, pk__in=MaterialList.objects.values('report_id'))
    else:
        reports = reports.filter(status__in=ACTIVE)
    reports = reports.annotate(
        ext=Subquery(latest.values('extension')[:1]),
        uploaded=Subquery(latest.values('created')[:1]),
        staff=Subquery(visit.values('personal')[:1]),
        scheduled=Coalesce(Subquery(visit.values('fecha')[:1]), 'fecha'))
    term = params.get('q', '').strip()[:100]
    if term:
        match = Q(cliente__icontains=term) | Q(tecnicos__icontains=term) | Q(staff__icontains=term)
        number = term.lstrip('#')
        if number.isdecimal() and len(number) < 19:
            match |= Q(pk=int(number))
        reports = reports.filter(match)
    state = params.get('state')
    if state in ('pending', 'ready'):
        reports = reports.filter(ext__isnull=state == 'pending')
    ready = Case(When(ext__isnull=True, then=0), default=1, output_field=IntegerField())
    page = Paginator(reports.order_by(ready, 'scheduled', 'pk'), 5).get_page(params.get('page', 1))
    rows = [dict(id=r.pk, client=r.cliente or 'Sin cliente', date=r.scheduled or r.fecha,
                 team=r.staff or r.tecnicos or '', service=r.tipo_servicio or '',
                 status=r.get_status_display(), ext=r.ext, uploaded=r.uploaded) for r in page]
    return dict(items=rows, page=page.number, pages=page.paginator.num_pages,
                count=page.paginator.count, q=term, state=state or '')


def file_type(upload):
    if not upload or not 0 < upload.size <= 10 * 1024**2:
        return None
    ext = Path(upload.name).suffix.lower()
    try:
        if ext == '.pdf':
            header = upload.read(8)
            upload.seek(max(0, upload.size - 1024))
            if header.startswith(b'%PDF-') and upload.read().rstrip().endswith(b'%%EOF'):
                return 'pdf'
        elif ext in ('.png', '.jpg', '.jpeg'):
            with Image.open(upload) as image:
                if image.width * image.height > 40000000:
                    return None
                expected = 'PNG' if ext == '.png' else 'JPEG'
                if image.format == expected:
                    image.verify()
                    return 'png' if ext == '.png' else 'jpg'
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        return None
    finally:
        upload.seek(0)
    return None


def save_list(user, pk, upload):
    if user.role != 'almacen':
        return error('forbidden', 403)
    ext = file_type(upload)
    if not ext:
        return error('invalid_material_file', 400)
    with transaction.atomic():
        report = visible(user).select_for_update().filter(pk=pk, status__in=ACTIVE).first()
        if not report:
            return error('report_unavailable', 404)
        MaterialList.objects.create(report=report, author=user, extension=ext, attachment=upload)
    return reply({'status': 'ok'})


def download_list(user, pk, version=None):
    records = MaterialList.objects.filter(report_id=pk, report__in=visible(user))
    if version is not None:
        if not version.isdecimal() or len(version) > 18:
            return error('invalid_document', 400)
        records = records.filter(pk=int(version))
    record = records.first()
    if not record:
        return error('not_found', 404)
    try:
        stream = record.attachment.open('rb')
    except FileNotFoundError:
        return error('not_found', 404)
    return FileResponse(stream, as_attachment=True, content_type=TYPES[record.extension],
                        filename=f'Materiales-{pk}.{record.extension}')


@login_required
@require_GET
def panel(request):
    if request.user.role not in ('almacen', 'admin', 'tecnico', 'tecnicos'):
        return error('forbidden', 403)
    context = queue(request.user, request.GET)
    active_qs = visible(request.user).filter(status__in=ACTIVE)
    latest = MaterialList.objects.filter(report_id=OuterRef('pk'))
    active_annotated = active_qs.annotate(ext=Subquery(latest.values('extension')[:1]))
    context['stats'] = {
        'active': active_qs.count(),
        'pending': active_annotated.filter(ext__isnull=True).count(),
        'ready': active_annotated.filter(ext__isnull=False).count(),
        'closed': visible(request.user).filter(
            status=Report.STATUS_COMPLETADO,
            pk__in=MaterialList.objects.values('report_id')
        ).count(),
    }
    return render(request, 'warehouse.html', context)


@login_required
@require_POST
def upload(request, pk):
    result = save_list(request.user, pk, request.FILES.get('file'))
    if result.status_code == 200:
        messages.success(request, f'Lista guardada para el reporte #{pk}.')
    elif result.status_code == 400:
        messages.error(request, 'Selecciona un PDF, JPG o PNG válido de hasta 10 MB.')
    else:
        return result
    return redirect('warehouse')


@login_required
@require_GET
def download(request, pk):
    return download_list(request.user, pk, request.GET.get('document'))


@endpoint('GET', authenticated=True)
def warehouse_list(request):
    if request.mobile_user.role != 'almacen':
        return error('forbidden', 403)
    return reply(queue(request.mobile_user, request.GET))


@endpoint('POST', authenticated=True)
def warehouse_upload(request, pk):
    return save_list(request.mobile_user, pk, request.FILES.get('file'))


@endpoint('GET', authenticated=True)
def warehouse_file(request, pk):
    return download_list(request.mobile_user, pk, request.GET.get('document'))
