import json
from datetime import timedelta
from functools import wraps
from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.core.cache import cache
from django.core.exceptions import RequestDataTooBig
from django.db import transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from dashboard.models import Report, ReporteVisita
from .authentication import authenticate_bearer, credential_digest, digest, issue_tokens, valid_session
from .models import MobileSession


def reply(data, status=200):
    response = JsonResponse(data, status=status)
    response['Cache-Control'] = 'no-store'
    return response


def error(code, status):
    response = reply({'error': code}, status)
    if status == 401:
        response['WWW-Authenticate'] = 'Bearer'
    return response


def endpoint(method, authenticated=False):
    def decorate(view):
        @csrf_exempt  # API uses explicit bearer tokens; never browser session cookies.
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            if not request.is_secure() and not (settings.DEBUG and settings.MOBILE_API_ALLOW_INSECURE_DEV):
                return error('https_required', 403)
            if request.method != method:
                response = error('method_not_allowed', 405)
                response['Allow'] = method
                return response
            if authenticated:
                session = authenticate_bearer(request)
                if session is None:
                    return error('invalid_or_expired_token', 401)
                if session.user.role == 'almacen' and request.resolver_match.url_name not in {
                    'profile', 'logout', 'updates', 'update_download', 'warehouse_list',
                    'warehouse_upload', 'warehouse_file', 'material_history', 'material_record', 'notifications_unread_count'
                }:
                    return error('forbidden', 403)
                request.mobile_session = session
                request.mobile_user = session.user
            return view(request, *args, **kwargs)
        return wrapped
    return decorate


def body(request):
    if request.content_type != 'application/json':
        return None
    try:
        raw = request.body
        if len(raw) > 8192:
            return None
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except (ValueError, UnicodeError, RequestDataTooBig):
        return None


def limited(key, maximum, seconds=300):
    key = 'gds-mobile:' + digest(key)
    if cache.add(key, 1, seconds):
        return False
    try:
        return cache.incr(key) > maximum
    except ValueError:
        cache.add(key, 1, seconds)
        return False


def profile_data(user):
    return {'id': user.pk, 'username': user.username, 'name': user.name,
            'email': user.email, 'role': user.role}


@endpoint('GET')
def health(request):
    # Readiness verifies actual DB connectivity, without leaking configuration.
    from django.db import connection, DatabaseError
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except DatabaseError:
        return error('database_unavailable', 503)
    return reply({'status': 'ok', 'api_version': 'v1', 'server_time': timezone.now().isoformat()})


@endpoint('POST')
def login(request):
    data = body(request)
    if data is None:
        return error('invalid_json', 400)
    username, password = data.get('username'), data.get('password')
    device = data.get('device_name', '')
    if not all(isinstance(v, str) for v in (username, password, device)) or not username.strip() or not password or len(username) > 255 or len(password) > 1024 or len(device) > 120:
        return error('invalid_credentials_format', 400)
    ip = request.META.get('REMOTE_ADDR', 'unknown')
    if limited('login-ip:' + ip, 60) or limited('login-user:' + username.strip().casefold(), 12):
        return error('too_many_attempts', 429)
    user = authenticate(request, username=username.strip(), password=password)
    if user is None or not user.is_active:
        return error('invalid_credentials', 401)
    session = MobileSession(user=user, credential_hash=credential_digest(user), device_name=device,
                            refresh_expires_at=timezone.now() + timedelta(days=30))
    tokens = issue_tokens(session)
    return reply({**tokens, 'user': profile_data(user)})


@endpoint('POST')
def refresh(request):
    data = body(request)
    token = data.get('refresh_token') if data else None
    if not isinstance(token, str) or not token or len(token) > 128:
        return error('invalid_refresh_token', 400)
    if limited('refresh-ip:' + request.META.get('REMOTE_ADDR', 'unknown'), 120):
        return error('too_many_attempts', 429)
    with transaction.atomic():
        session = MobileSession.objects.select_for_update().filter(refresh_hash=digest(token)).first()
        if not valid_session(session):
            return error('invalid_or_expired_token', 401)
        return reply({**issue_tokens(session), 'user': profile_data(session.user)})


@endpoint('POST', authenticated=True)
def logout(request):
    MobileSession.objects.filter(pk=request.mobile_session.pk).update(revoked_at=timezone.now())
    return reply({'status': 'revoked'})


@endpoint('GET', authenticated=True)
def profile(request):
    return reply({'user': profile_data(request.mobile_user)})


def assignment_keys(value):
    """Read the existing comma-separated or JSON-array assignment format."""
    if not value:
        return set()
    text = value.strip()
    if text.startswith('['):
        try:
            values = json.loads(text)
        except ValueError:
            return set()
        if not isinstance(values, list):
            return set()
    else:
        values = text.split(',')
    return {normalize_assignment(item) for item in values
            if isinstance(item, str) and normalize_assignment(item)}


def normalize_assignment(value):
    return ' '.join((value or '').split()).casefold()


def report_scope(user):
    if user.role == 'admin':
        return Report.objects.all()
    if user.role not in ('tecnicos', 'tecnico', 'soporte_tecnico', 'admin_ventas', 'proyectistas', 'proyectista', 'cotizadores', 'cliente'):
        return Report.objects.none()
    if user.role in ('proyectistas','proyectista','cotizadores'):
        from .modules import surveys_for, unique_keys
        keys = unique_keys(user)
        field = 'cotizado_por' if user.role == 'cotizadores' else 'proyectista'
        assigned = [pk for pk, value in Report.objects.values_list('pk', field).iterator() if normalize_assignment(value) in keys]
        return Report.objects.filter(Q(site_survey__in=surveys_for(user)) | Q(pk__in=assigned) | Q(created_by=user))
    if user.role == 'admin_ventas':
        return Report.objects.all()
    if user.role == 'cliente':
        return Report.objects.filter(created_by=user)

    # Legacy assignments are text, not user foreign keys. Match complete
    # identifiers and reject ambiguous identifiers (including inactive users).
    keys = {normalize_assignment(v) for v in (user.name, user.username, user.email)} - {''}
    for name, username, email in get_user_model().objects.exclude(pk=user.pk).values_list('name', 'username', 'email').iterator():
        keys.difference_update(normalize_assignment(v) for v in (name, username, email))
    if not keys:
        return Report.objects.filter(created_by=user)
    assigned = set()
    for pk, value in Report.objects.exclude(tecnicos__isnull=True).values_list('pk', 'tecnicos').iterator():
        if keys & assignment_keys(value):
            assigned.add(pk)
    for pk, value in ReporteVisita.objects.exclude(personal__isnull=True).values_list('reporte_id', 'personal').iterator():
        if keys & assignment_keys(value):
            assigned.add(pk)
    return Report.objects.filter(Q(created_by=user) | Q(pk__in=assigned))


REPORT_FIELDS = ('id', 'status', 'fecha', 'cliente', 'direccion', 'ciudad',
                 'cliente_telefono', 'cliente_contacto', 'inst_descripcion',
                 'lat', 'lng', 'tipo_servicio', 'notas', 'fecha_limite_entrega', 'updated_at')


@endpoint('GET', authenticated=True)
def reports(request):
    try:
        after = int(request.GET.get('after_id', '0'))
        limit = int(request.GET.get('limit', '50'))
        if not 0 <= after <= 9223372036854775807 or not 1 <= limit <= 100:
            raise ValueError
    except ValueError:
        return error('invalid_pagination', 400)
    rows = list(report_scope(request.mobile_user).filter(pk__gt=after).order_by('pk').values(*REPORT_FIELDS)[:limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    for row in rows:
        row['updated_at'] = row['updated_at'].isoformat()
    return reply({'results': rows, 'next_after_id': rows[-1]['id'] if more else None})


@endpoint('GET', authenticated=True)
def report_detail(request, pk):
    row = report_scope(request.mobile_user).filter(pk=pk).values(*REPORT_FIELDS).first()
    return reply({'report': row}) if row else error('not_found', 404)

