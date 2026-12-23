import hashlib
import secrets
from datetime import timedelta
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac
from .models import MobileSession


def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def credential_digest(user):
    return salted_hmac('gds.mobile.credentials', user.password, algorithm='sha256').hexdigest()


def valid_session(session):
    return (session is not None and session.revoked_at is None and session.user.is_active
            and constant_time_compare(session.credential_hash, credential_digest(session.user))
            and session.refresh_expires_at > timezone.now())


def issue_tokens(session):
    access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    session.access_hash = digest(access)
    session.refresh_hash = digest(refresh)
    session.access_expires_at = min(timezone.now() + timedelta(minutes=30), session.refresh_expires_at)
    session.save()
    return {'token_type': 'Bearer', 'access_token': access, 'refresh_token': refresh,
            'access_expires_at': session.access_expires_at.isoformat(),
            'refresh_expires_at': session.refresh_expires_at.isoformat()}


def authenticate_bearer(request):
    parts = request.headers.get('Authorization', '').split()
    if len(parts) != 2 or parts[0].lower() != 'bearer' or len(parts[1]) > 128:
        return None
    session = MobileSession.objects.select_related('user').filter(access_hash=digest(parts[1])).first()
    if valid_session(session) and session.access_expires_at > timezone.now():
        return session
    return None
