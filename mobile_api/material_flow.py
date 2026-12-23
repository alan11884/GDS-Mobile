import uuid
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from dashboard.models import Report
from .models import MaterialList, MaterialReceipt, MaterialReturn, WarehouseConfirmation
from .modules import unique_keys
from .views import assignment_keys, body, endpoint, error, reply
from .warehouse import ACTIVE, visible


class ReturnForm(forms.Form):
    event = forms.UUIDField()
    material = forms.CharField(max_length=160)
    quantity = forms.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal('0.001'))
    unit = forms.CharField(max_length=30)


def assigned(user, report):
    if user.role not in ('tecnicos', 'tecnico'):
        return False
    keys = unique_keys(user)
    return bool(keys & assignment_keys(report.tecnicos)) or any(
        keys & assignment_keys(team) for team in report.visitas.values_list('personal', flat=True))


def stamp(value):
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime('%d/%m/%Y %H:%M')


def details(user, pk):
    report = visible(user).filter(pk=pk).first()
    if not report:
        return None
    documents = report.material_lists.prefetch_related('receipts__returns__confirmation').order_by('-pk')
    can_write = assigned(user, report) and report.status in (*ACTIVE, Report.STATUS_COMPLETADO)
    versions = []
    for doc in documents:
        receipts = []
        mine = False
        for receipt in doc.receipts.all():
            mine |= receipt.technician_id == user.pk
            rows = []
            for entry in receipt.returns.all():
                confirmation = getattr(entry, 'confirmation', None)
                rows.append(dict(
                    id=entry.pk, material=entry.material, unit=entry.unit, date=stamp(entry.created),
                    quantity=format(entry.quantity, 'f').rstrip('0').rstrip('.'),
                    confirmed_by=confirmation.name if confirmation else None,
                    confirmed_at=stamp(confirmation.confirmed_at) if confirmation else None,
                    can_confirm=user.role == 'almacen' and confirmation is None,
                ))
            receipts.append(dict(name=receipt.name, date=stamp(receipt.received), entries=rows))
        versions.append(dict(id=doc.pk, date=stamp(doc.created), receipts=receipts,
                             receive=can_write and not versions and not mine,
                             giveback=can_write and mine))
    return dict(id=pk, client=report.cliente or 'Sin cliente', versions=versions)


@transaction.atomic
def record(user, pk, data):
    if data.get('action') == 'confirm_return':
        if user.role != 'almacen':
            return error('forbidden', 403)
        entry_id = str(data.get('entry', ''))
        if not entry_id.isdecimal() or len(entry_id) > 18:
            return error('invalid_entry', 400)
        entry = MaterialReturn.objects.select_for_update().filter(
            pk=int(entry_id), receipt__document__report_id=pk,
            receipt__document__report__status__in=(*ACTIVE, Report.STATUS_COMPLETADO),
        ).first()
        if not entry:
            return error('not_found', 404)
        WarehouseConfirmation.objects.get_or_create(
            entry=entry, defaults={'receiver': user, 'name': user.name or user.username})
        return reply({'status': 'ok'})
    if user.role not in ('tecnico', 'tecnicos'):
        return error('forbidden', 403)
    report = Report.objects.select_for_update().filter(pk=pk, status__in=(*ACTIVE, Report.STATUS_COMPLETADO)).first()
    if not report or not assigned(user, report):
        return error('forbidden', 403)
    document = str(data.get('document', ''))
    if not document.isdecimal() or len(document) > 18:
        return error('invalid_document', 400)
    doc = MaterialList.objects.filter(pk=int(document), report=report).first()
    if not doc:
        return error('not_found', 404)
    if data.get('action') == 'receive':
        if doc.pk != report.material_lists.first().pk:
            return error('replaced', 409)
        MaterialReceipt.objects.get_or_create(document=doc, technician=user, defaults={'name': user.name or user.username})
    elif data.get('action') == 'return':
        receipt = doc.receipts.filter(technician=user).first()
        if not receipt:
            return error('receipt_required', 409)
        form = ReturnForm(data)
        if not form.is_valid():
            return error('invalid_return', 400)
        values = form.cleaned_data
        event = values.pop('event')
        entry, created = MaterialReturn.objects.get_or_create(event=event, defaults=dict(receipt=receipt, **values))
        if not created and (entry.receipt_id != receipt.pk or any(getattr(entry, k) != v for k, v in values.items())):
            return error('conflict', 409)
    else:
        return error('invalid_action', 400)
    return reply({'status': 'ok'})


@login_required
@require_http_methods(['GET', 'POST'])
def history(request, pk):
    if request.method == 'POST':
        result = record(request.user, pk, request.POST)
        if result.status_code in (403, 404):
            return result
        if result.status_code == 200:
            if request.POST.get('action') == 'confirm_return':
                messages.success(request, 'Recepción física confirmada en Almacén.')
            else:
                messages.success(request, 'Movimiento registrado.')
        elif result.status_code == 409:
            messages.error(request, 'Revisa la lista vigente y tu confirmación antes de continuar.')
        else:
            messages.error(request, 'Revisa el material, la unidad y la cantidad positiva con hasta tres decimales.')
        return redirect('material_history', pk=pk)
    data = details(request.user, pk)
    if data is None:
        return error('not_found', 404)
    for version in data['versions']:
        version['event'] = uuid.uuid4()
    return render(request, 'material_history.html', data)


@endpoint('GET', authenticated=True)
def mobile_history(request, pk):
    data = details(request.mobile_user, pk)
    return reply(data) if data else error('not_found', 404)


@endpoint('POST', authenticated=True)
def mobile_record(request, pk):
    return record(request.mobile_user, pk, body(request) or {})

