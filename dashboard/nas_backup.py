import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from django.conf import settings
from django.utils import timezone


def _safe_folder_part(value, fallback):
    text = (value or fallback or '').strip()
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '-', text)
    text = re.sub(r'\s+', ' ', text).strip(' .')
    return text[:90] or fallback


def build_site_survey_folder_name(survey):
    project = _safe_folder_part(survey.titulo_proyecto, 'Sin proyecto')
    client = _safe_folder_part(survey.cliente_nombre, 'Sin cliente')
    return f"SS-{survey.id:05d} - {client} - {project}"


def _mark_disabled(survey):
    survey.nas_sync_status = survey.NAS_SYNC_DISABLED
    survey.nas_path = None
    survey.nas_error = None
    survey.nas_last_sync_at = None
    survey.save(update_fields=['nas_sync_status', 'nas_path', 'nas_error', 'nas_last_sync_at', 'updated_at'])
    return False


def _mark_synced(survey, path):
    survey.nas_sync_status = survey.NAS_SYNC_SYNCED
    survey.nas_path = path
    survey.nas_error = None
    survey.nas_last_sync_at = timezone.now()
    survey.save(update_fields=['nas_sync_status', 'nas_path', 'nas_error', 'nas_last_sync_at', 'updated_at'])
    return True


def _mark_error(survey, exc):
    survey.nas_sync_status = survey.NAS_SYNC_ERROR
    survey.nas_error = str(exc)
    survey.nas_last_sync_at = timezone.now()
    survey.save(update_fields=['nas_sync_status', 'nas_error', 'nas_last_sync_at', 'updated_at'])
    return False


def _folder_parts(survey):
    year = str((survey.fecha or timezone.localdate()).year)
    return ['Site Surveys', year, build_site_survey_folder_name(survey)]


def _local_sync(survey, root):
    base_path = Path(root)
    survey_folder = base_path.joinpath(*_folder_parts(survey))
    for folder_name in ['01_Evidencias', '02_Word', '03_PDF', '04_Cotizaciones', '05_Reportes']:
        (survey_folder / folder_name).mkdir(parents=True, exist_ok=True)
    return _mark_synced(survey, str(survey_folder))


def _webdav_url(base_url, parts):
    base = base_url.rstrip('/')
    encoded = '/'.join(urllib.parse.quote(str(part).strip('/'), safe='') for part in parts if str(part).strip('/'))
    return f'{base}/{encoded}' if encoded else base


def _webdav_mkcol(url, username, password, timeout):
    request = urllib.request.Request(url, method='MKCOL')
    if username or password:
        token = f'{username}:{password}'.encode('utf-8')
        import base64
        request.add_header('Authorization', f'Basic {base64.b64encode(token).decode("ascii")}')
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status in (200, 201, 204)
    except urllib.error.HTTPError as exc:
        if exc.code in (301, 302, 405):
            return True
        raise


def _webdav_sync(survey):
    base_url = getattr(settings, 'GDS_NAS_WEBDAV_URL', '').strip()
    username = getattr(settings, 'GDS_NAS_WEBDAV_USER', '').strip()
    password = getattr(settings, 'GDS_NAS_WEBDAV_PASSWORD', '')
    root = getattr(settings, 'GDS_NAS_BACKUP_ROOT', '').strip().strip('/')
    timeout = int(getattr(settings, 'GDS_NAS_BACKUP_TIMEOUT', 12))

    if not base_url:
        return _mark_disabled(survey)

    root_parts = [part for part in root.split('/') if part]
    current_parts = []
    for part in root_parts + _folder_parts(survey):
        current_parts.append(part)
        _webdav_mkcol(_webdav_url(base_url, current_parts), username, password, timeout)

    for folder_name in ['01_Evidencias', '02_Word', '03_PDF', '04_Cotizaciones', '05_Reportes']:
        _webdav_mkcol(_webdav_url(base_url, current_parts + [folder_name]), username, password, timeout)

    return _mark_synced(survey, '/' + '/'.join(root_parts + _folder_parts(survey)))


def sync_site_survey_folder(survey):
    protocol = getattr(settings, 'GDS_NAS_BACKUP_PROTOCOL', '').strip().lower()
    root = getattr(settings, 'GDS_NAS_BACKUP_ROOT', '').strip()
    webdav_url = getattr(settings, 'GDS_NAS_WEBDAV_URL', '').strip()

    if not protocol:
        protocol = 'webdav' if webdav_url else 'local'
    if protocol == 'local' and not root:
        return _mark_disabled(survey)
    if protocol == 'webdav' and not webdav_url:
        return _mark_disabled(survey)

    try:
        if protocol == 'webdav':
            return _webdav_sync(survey)
        return _local_sync(survey, root)
    except Exception as exc:
        return _mark_error(survey, exc)
