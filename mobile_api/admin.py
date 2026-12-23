from django import forms
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from usuarios.views import admin_required
from .models import AppRelease


class ReleaseForm(forms.ModelForm):
    class Meta:
        model = AppRelease
        fields = ('code', 'version', 'notes', 'apk', 'mandatory', 'published')


@admin_required
@require_http_methods(['GET', 'POST'])
def manage_updates(request):
    form = ReleaseForm()
    if request.method == 'POST':
        if 'release_id' in request.POST:
            item = get_object_or_404(AppRelease, pk=request.POST['release_id'])
            item.mandatory = 'mandatory' in request.POST
            item.published = 'published' in request.POST
            item.save(update_fields=['mandatory', 'published'])
            messages.success(request, 'Política de actualización guardada.')
            return redirect('manage_updates')
        form = ReleaseForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, 'Versión registrada.')
            return redirect('manage_updates')
    return render(request, 'usuarios/updates.html', {
        'form': form, 'releases': AppRelease.objects.all(),
        'latest': AppRelease.objects.filter(published=True).first(),
    })
