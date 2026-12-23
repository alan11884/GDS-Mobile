#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
test -s .env.production || { echo 'Ejecuta python3 deploy/prepare.py primero.' >&2; exit 1; }
exec docker compose --project-name gds-mobile-prod --env-file .env.production -f docker-compose.yml "$@"
