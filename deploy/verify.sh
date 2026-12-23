#!/bin/sh
# Preflight only. Does not migrate, replace containers or start the public listener.
set -eu
cd "$(dirname "$0")/.."
dc() { sh deploy/compose.sh "$@"; }
dc config --quiet
test -s deploy/tls/fullchain.pem && test -s deploy/tls/privkey.pem || {
    echo "Faltan fullchain.pem y privkey.pem en deploy/tls" >&2
    exit 1
}
dc config --format json | python3 -c '
import json, ipaddress, sys, subprocess
cfg=json.load(sys.stdin)["services"]
web=cfg["web"]["environment"]
binding=cfg["nginx"]["ports"][0]
address=ipaddress.IPv4Address(binding["host_ip"])
if not address.is_private or address.is_unspecified or address.is_multicast:
    sys.exit("Se requiere una IPv4 privada específica")
host=web["GDS_HOST"]
try:
    ipaddress.ip_address(host)
    option="-checkip"
except ValueError:
    option="-checkhost"
result=subprocess.check_output(["openssl","x509","-noout","-in","deploy/tls/fullchain.pem",option,host],text=True)
if "does match certificate" not in result:
    sys.exit("El certificado no corresponde al host")
if web["DB_NAME"] == "gds_movil_pruebas" or web["DB_USER"] == "root":
    sys.exit("No uses datos de desarrollo ni root")
print("Destino HTTPS",host,binding["published"])
'
openssl x509 -in deploy/tls/fullchain.pem -noout -checkend 86400
dc build --pull web
dc run --rm --no-deps nginx nginx -t
dc run --rm --no-deps web python manage.py check --deploy
echo "Validación inicial correcta. Verifica la cadena de confianza y el acceso real tras el arranque."
