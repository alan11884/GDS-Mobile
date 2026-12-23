#!/bin/sh
set -eu
if [ "$(id -u)" = 0 ]; then
    for path in /app/staticfiles /app/media /app/private_apks /app/private_materials; do
        mkdir -p "$path"
        chown gds:gds "$path"
    done
    chmod 700 /app/private_apks /app/private_materials
    exec gosu gds "$0" "$@"
fi
if [ "${1:-}" = serve ]; then
    python manage.py migrate --check
    python manage.py collectstatic --noinput --verbosity 0
    exec gunicorn mysite.wsgi:application --bind 0.0.0.0:8000 --workers 3 \
        --timeout 210 --graceful-timeout 45 --error-logfile -
fi
exec "$@"
