"""Settings exclusively for the TLS-terminating Compose deployment."""
import ipaddress
import re
from django.core.exceptions import ImproperlyConfigured
from .settings import *  # noqa: F403

DEBUG = False
MOBILE_API_ALLOW_INSECURE_DEV = False
ROOT_URLCONF = 'mysite.production_urls'
host = os.environ['GDS_HOST'].strip().lower()
if not re.fullmatch(r'[a-z0-9][a-z0-9.-]*[a-z0-9]', host) or '..' in host:
    raise ImproperlyConfigured('GDS_HOST debe ser una IP o nombre sin esquema ni puerto.')
addr = ipaddress.IPv4Address(os.environ['GDS_BIND_IP'])
if not addr.is_private or addr.is_unspecified or addr.is_multicast:
    raise ImproperlyConfigured('Usa la IPv4 privada de la interfaz del servidor.')
ALLOWED_HOSTS = [host, 'gds-mobile-prod-web-1']
CSRF_TRUSTED_ORIGINS = []  # Same origin only, including the external port.
SECRET_KEY = os.environ['SECRET_KEY']
if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 10 or SECRET_KEY.startswith('django-insecure-'):
    raise ImproperlyConfigured('Configura una SECRET_KEY de producción.')
if not GDS_EXTERNAL_API_TOKEN or GDS_EXTERNAL_API_TOKEN == 'gds-dev-api-token-change-me':
    raise ImproperlyConfigured('Configura el token real de la API externa.')
db = DATABASES['default']
if db['HOST'] != 'db' or db['USER'].lower() == 'root' or len(db['PASSWORD']) < 16:
    raise ImproperlyConfigured('Revisa la configuración de MariaDB de producción.')
db['OPTIONS']['init_command'] = "SET sql_mode='STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'"
db.update(CONN_MAX_AGE=60, CONN_HEALTH_CHECKS=True)
STATIC_URL = '/static/'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_SSL_REDIRECT = True
SECURE_HSTS_SECONDS = 3600
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
SESSION_COOKIE_NAME = 'gds_mobile_sessionid'
CSRF_COOKIE_NAME = 'gds_mobile_csrftoken'
SECURE_CONTENT_TYPE_NOSNIFF = True
