#!/bin/bash
# Ejecutar manualmente durante la preparación aprobada en Linux. Nunca hace up.
set -Eeuo pipefail
cd "$(dirname "$0")"
sha256sum -c SHA256SUMS
python3 -B preflight.py
image=gds-mobile-prod-web:app05-9fc4ec1
if docker image inspect "$image" >/dev/null 2>&1; then
    echo "La etiqueta candidata ya existe. Revisar antes de repetir."
    exit 1
fi
context=$(mktemp -d)
trap 'rm -rf -- "$context"' EXIT
tar -xzf app05-9fc4ec1.tar.gz --no-same-owner -C "$context"
docker build --pull=false --network none -f Dockerfile -t "$image" "$context"
docker run --rm -i --network none --read-only --user 10001:10001 \
    --memory 512m --memory-swap 512m --cpus 0.5 --tmpfs /tmp:rw,size=128m \
    --entrypoint python "$image" -B - <<'PYTHON'
import os, secrets, sys
os.environ.update(SECRET_KEY=secrets.token_urlsafe(48), DJANGO_SETTINGS_MODULE='mysite.settings',
                  DEBUG='False', HOME='/tmp', MPLCONFIGDIR='/tmp/matplotlib')
from django.conf import settings
settings.DATABASES = {'default': {'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}}
settings.MEDIA_ROOT = '/tmp/media'
settings.ALLOWED_HOSTS = ['testserver','localhost','127.0.0.1']
settings.EMAIL_BACKEND = 'django.core.mail.backends.locmem.EmailBackend'
import django
django.setup()
from django.test.runner import DiscoverRunner
sys.exit(bool(DiscoverRunner(interactive=False).run_tests(['mobile_api.test_admin11', 'mobile_api.test_operations09'])))
PYTHON
echo "Pruebas aisladas completadas. Producción sigue con INT-05."
