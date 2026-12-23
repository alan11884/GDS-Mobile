"""Create the Linux production environment once. Never overwrite deployed credentials."""
import getpass
import ipaddress
import os
from pathlib import Path
import re
import secrets

root = Path(__file__).resolve().parents[1]
target = root / '.env.production'
if target.exists():
    raise SystemExit('Ya existe .env.production. Se conserva sin cambios.')
ip = ipaddress.IPv4Address(input('IPv4 privada del servidor Linux accesible desde VPN: ').strip())
if not ip.is_private or ip.is_unspecified or ip.is_multicast:
    raise SystemExit('Se necesita una IPv4 privada específica.')
host = input(f'Nombre o IP del certificado [{ip}]: ').strip().lower() or str(ip)
if not re.fullmatch(r'[a-z0-9][a-z0-9.-]*[a-z0-9]', host) or '..' in host:
    raise SystemExit('Nombre de servidor inválido.')
port = int(input('Puerto HTTPS [8443]: ').strip() or '8443')
if not 1 <= port <= 65535:
    raise SystemExit('Puerto inválido.')
token = getpass.getpass('Token actual de la integración externa (no se muestra): ').strip()
if not token or token == 'gds-dev-api-token-change-me' or any(c in token for c in "'\\\r\n"):
    raise SystemExit('Se necesita el token real de la integración, sin comillas simples ni barras invertidas.')
os.umask(0o077)
(root / 'deploy/tls').mkdir(exist_ok=True)
values = dict(GDS_BIND_IP=str(ip), GDS_HOST=host, GDS_PORT=str(port), DB_NAME='gds_mobile_prod',
              DB_USER='gds_mobile', DB_PASSWORD=secrets.token_urlsafe(36),
              MARIADB_ROOT_PASSWORD=secrets.token_urlsafe(40), SECRET_KEY=secrets.token_urlsafe(64),
              GDS_EXTERNAL_API_TOKEN=token)
with target.open('x', encoding='utf-8', newline='\n') as out:
    for key, value in values.items():
        out.write(f"{key}='{value}'\n")
    out.write((root / 'deploy/integrations.example').read_text(encoding='utf-8'))
print(f'Configuración creada para https://{host}:{port}. Revisa las integraciones y el certificado.')
