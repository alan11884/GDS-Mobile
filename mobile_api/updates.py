from django.http import FileResponse, JsonResponse
from .models import AppRelease
from .views import endpoint


@endpoint('GET', authenticated=True)
def latest(request):
    releases = AppRelease.objects.filter(published=True)
    release = releases.first()
    if not release:
        return JsonResponse({'code': 0})
    minimum = releases.filter(mandatory=True).values_list('code', flat=True).first()
    return JsonResponse(dict(code=release.code, version=release.version, notes=release.notes,
                             minimum=minimum or 0, sha256=release.sha256, size=release.size))


@endpoint('GET', authenticated=True)
def download(request, code):
    release = AppRelease.objects.filter(published=True).first()
    if not release or release.code != code:
        return JsonResponse({'error': 'update_unavailable'}, status=404)
    try:
        stream = release.apk.open('rb')
    except FileNotFoundError:
        return JsonResponse({'error': 'update_unavailable'}, status=404)
    return FileResponse(stream, as_attachment=True, filename=f'GDS-{code}.apk',
                        content_type='application/vnd.android.package-archive')

