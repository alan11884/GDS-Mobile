"""
GDS — Settings de PRODUCCION
Uso: DJANGO_SETTINGS_MODULE=mysite.settings_prod gunicorn mysite.wsgi

Variables de entorno REQUERIDAS:
  SECRET_KEY         Clave secreta larga y aleatoria (>= 50 chars)
  DB_NAME            Nombre de la base de datos MySQL
  DB_USER            Usuario MySQL
  DB_PASSWORD        Contrasena MySQL
  ALLOWED_HOSTS      Hosts separados por coma. Ej: gds.tudominio.com
  CSRF_ORIGINS       Origenes HTTPS. Ej: https://gds.tudominio.com

Variables de entorno OPCIONALES:
  DB_HOST            (default: 127.0.0.1)
  DB_PORT            (default: 3306)
  GDS_EXTERNAL_API_TOKEN
  GDS_NAS_BACKUP_PROTOCOL / GDS_NAS_WEBDAV_URL / GDS_NAS_WEBDAV_USER / GDS_NAS_WEBDAV_PASSWORD
  GDS_NAS_BACKUP_ROOT / GDS_NAS_BACKUP_TIMEOUT (default: 12)
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ['SECRET_KEY']
DEBUG = False

ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS','').split(',') if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get('CSRF_ORIGINS','').split(',') if o.strip()]

SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE    = True
SECURE_SSL_REDIRECT   = True
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_HSTS_SECONDS           = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD           = True
X_FRAME_OPTIONS = 'SAMEORIGIN'

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'accounts','dashboard','reportes','site_survey',
    'cotizaciones','usuarios','ai_assistant','external_api',
]

GDS_PARQUE_SERVICES_TOKEN = os.environ.get('GDS_PARQUE_SERVICES_TOKEN', '').strip()
GDS_EXTERNAL_API_TOKEN = os.environ.get('GDS_EXTERNAL_API_TOKEN', '')

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'accounts.middleware.DisableClientCacheMiddleware',
]

ROOT_URLCONF = 'mysite.urls'
WSGI_APPLICATION = 'mysite.wsgi.application'

TEMPLATES = [{
    'BACKEND': 'django.template.backends.django.DjangoTemplates',
    'DIRS': [BASE_DIR / 'templates'],
    'APP_DIRS': True,
    'OPTIONS': {'context_processors': [
        'django.template.context_processors.request',
        'django.contrib.auth.context_processors.auth',
        'django.contrib.messages.context_processors.messages',
        'dashboard.context_processors.notifications',
    ]},
}]

DATABASES = {'default': {
    'ENGINE':   'django.db.backends.mysql',
    'NAME':     os.environ['DB_NAME'],
    'USER':     os.environ['DB_USER'],
    'PASSWORD': os.environ.get('DB_PASSWORD', ''),
    'HOST':     os.environ.get('DB_HOST', '127.0.0.1'),
    'PORT':     os.environ.get('DB_PORT', '3306'),
    'OPTIONS':  {'charset': 'utf8mb4'},
    'CONN_MAX_AGE': 60,
}}

AUTH_USER_MODEL = 'accounts.CustomUser'
AUTHENTICATION_BACKENDS = ['accounts.backends.EmailOrUsernameBackend']
LOGIN_URL = '/login/'
LOGIN_REDIRECT_URL = '/'

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'es-mx'
TIME_ZONE = 'America/Mexico_City'
USE_I18N = True
USE_TZ = True

STATIC_URL = '/static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

GDS_NAS_BACKUP_ROOT     = os.environ.get('GDS_NAS_BACKUP_ROOT','').strip()
GDS_NAS_BACKUP_PROTOCOL = os.environ.get('GDS_NAS_BACKUP_PROTOCOL','').strip()
GDS_NAS_WEBDAV_URL      = os.environ.get('GDS_NAS_WEBDAV_URL','').strip()
GDS_NAS_WEBDAV_USER     = os.environ.get('GDS_NAS_WEBDAV_USER','').strip()
GDS_NAS_WEBDAV_PASSWORD = os.environ.get('GDS_NAS_WEBDAV_PASSWORD','')
GDS_NAS_BACKUP_TIMEOUT  = int(os.environ.get('GDS_NAS_BACKUP_TIMEOUT','12'))

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# W019: X_FRAME_OPTIONS=SAMEORIGIN es intencional — necesario para la
# vista previa de PDFs de cotizaciones embebidos en iframe del mismo dominio.
SILENCED_SYSTEM_CHECKS = ['security.W019']

# Gemini AI Assistant
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '').strip()
GEMINI_MODEL   = os.environ.get('GEMINI_MODEL', 'gemini-2.0-flash').strip()

