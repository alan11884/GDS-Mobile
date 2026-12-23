# GDS-Mobile para Linux con Docker Compose

Usa este procedimiento en una carpeta nueva, por ejemplo `/opt/gds-mobile-prod`. Mantén el sistema anterior, su base y su URL disponibles hasta validar la integración. El proyecto Compose se llama `gds-mobile-prod`. No combines este método con la guía de systemd del mismo directorio. No copies el .env de Windows.

Si clonaste el repositorio, instala las plantillas privadas revisadas según [README.md](../README.md) antes de construir la imagen.

## 1. Preparar el acceso

Necesitas Docker Engine y Compose v2 con soporte de --wait y config --format json (validado el formato con Compose 2.40.3), Python 3.10+, OpenSSL, curl y permisos para administrar Docker. Usa una IP privada del servidor que sea alcanzable por FortiClient y un puerto TCP libre (8443 por defecto). Comprueba que TI permita el tráfico de la VPN a esa IP y puerto y limite otras redes. Vincular una IP privada por sí solo no limita el acceso a usuarios VPN.

Desde la raíz del proyecto ejecuta

```sh
docker compose version
ip -br addr
ss -ltn
python3 deploy/prepare.py
```

El asistente pide el token que ya utiliza el otro sistema para /api/v1/. Genera una clave de Django y contraseñas nuevas para la base aislada en .env.production. Conserva este archivo con permisos 600 fuera del control de versiones y respáldalo de forma segura. No se sobrescribe al actualizar. Las variables exportadas en el shell prevalecen sobre el archivo, usa una sesión limpia. Evita compartir la salida de docker compose config sin --quiet porque revela credenciales.

Revisa las variables de gastos externos, IA y NAS en .env.production. Si usas WebDAV configura URL y credenciales. Un destino NAS por ruta local requiere montarlo expresamente en web antes de activarlo. El contenedor no ve las rutas de Windows ni los directorios del host sin montaje. No uses localhost para otros servicios del servidor.

Coloca la cadena del certificado TLS en deploy/tls/fullchain.pem y su clave privada en deploy/tls/privkey.pem (permiso 600, legible por el administrador del contenedor). El certificado debe incluir en SAN la IP o el nombre de GDS_HOST. No hace falta un dominio público si TI proporciona un certificado interno válido. Verifica que los dispositivos Android y la aplicación confíen en su emisor. Una CA instalada por el usuario podría requerir configuración adicional en la app. Nunca desactives la validación TLS. Renueva antes del vencimiento y recarga Nginx tras comprobar nginx -t.

```sh
sh deploy/verify.sh
gds() { sh deploy/compose.sh "$@"; }
gds up -d --wait db
```

La comprobación valida el nombre, vencimiento, configuración Nginx, construcción y ajustes Django. La confianza completa se comprueba al conectar. Solo Nginx publica un puerto. El servidor Django y MariaDB permanecen en redes de Docker.

## 2. Elegir los datos antes de migrar

**Instalación vacía**. Continúa directamente al paso 3 y crea el administrador después de migrar.

**Conservar datos**. Trabaja sobre una copia verificada de la base elegida y sus archivos, nunca sobre el único original. El paquete de despliegue no incluye datos. Comprueba que el volcado SQL de una sola base tenga las migraciones correspondientes, no contenga CREATE DATABASE ni USE de otra base y sea compatible con MariaDB 10.11. Importa solo en el volumen nuevo y vacío antes de migrar. No cargues automáticamente gds_movil_pruebas. Revisa también los datos de prueba, sesiones y las cuentas habilitadas antes de dar acceso.

```sh
gds exec -T db sh -ec 'MYSQL_PWD="$MARIADB_PASSWORD" exec mariadb -u "$MARIADB_USER" "$MARIADB_DATABASE"' < /ruta/copia.sql
```

Restaura los directorios que existan en la copia. Ejemplo desde la raíz del despliegue con una copia Linux de confianza.

```sh
set -o pipefail  # usar Bash
for dir in media private_materials private_apks; do
    if [ -d "/ruta/copia/$dir" ]; then
        tar -C "/ruta/copia/$dir" -cf - . | gds run --rm -T --no-deps web tar --no-same-owner -C "/app/$dir" -xf - || exit 1
    fi
done
```

Los permisos de los archivos bajo media deben permitir lectura a Nginx. Las listas y los APK se sirven únicamente por la API autenticada. Las fotos y documentos de /media/ requieren una sesión web. Este control valida la sesión, no el permiso individual sobre cada archivo. Revisa enlaces directos y consumidores externos que accedían a archivos sin sesión.

## 3. Arranque

```sh
gds run --rm web python manage.py migrate --plan
# Revisa el plan y confirma que tienes respaldo antes del siguiente comando.
gds run --rm web python manage.py migrate --noinput
# Solo si no existe un administrador
gds run --rm web python manage.py createsuperuser
gds up -d --wait --wait-timeout 240
gds ps
```

Gunicorn ejecuta como usuario gds y rechaza el arranque si hay migraciones pendientes. No migra con cada reinicio. Los volúmenes conservan MariaDB, media, APK y materiales. Los estáticos se regeneran. Los secretos del entorno están disponibles para administradores de Docker. Mantén restringido el acceso al servidor.

## 4. Validar antes de cambiar la URL

Desde una máquina en VPN, cambia el ejemplo por el host real y puerto configurados.

```sh
BASE=https://10.0.0.20:8443
curl -fsS "$BASE/api/mobile/v1/health/"
curl -fsS -o /dev/null "$BASE/login/"
read -rsp 'Token del sistema externo: ' TOKEN
printf 'Authorization: Bearer %s\n' "$TOKEN" | curl -fsS -H @- "$BASE/api/v1/health/"
unset TOKEN
```

Usa Bash para la lectura oculta. Si hay una autoridad interna, instala su cadena de confianza o usa --cacert con su certificado. Prueba la consulta real del otro sistema y compara los datos, además de la salud. Prueba acceso web, subida y vista previa de PDF, reportes con evidencias, descargas de Almacén y acceso móvil. Usa la URL base HTTPS sin /api en Android. Cambiar de servidor puede afectar datos locales, sincroniza todo lo pendiente primero. No cambies el destino del otro sistema hasta validar la compatibilidad. Si ya escribió datos en el nuevo entorno, concilia esos cambios antes de volver al anterior.

Django check --deploy puede avisar sobre HSTS para subdominios y precarga (W005 y W021). La configuración aplica HSTS por una hora al host, sin extenderlo a otras aplicaciones. W019 corresponde a SAMEORIGIN para las vistas previas de documentos de GDS. No uses el mismo nombre DNS de un servicio que siga necesitando HTTP, porque HSTS también afecta otros puertos de ese nombre.

## 5. Operación

Para actualizar conserva .env.production, deploy/tls y el nombre del proyecto. Haz una copia consistente de MariaDB y de los tres directorios de contenido antes de cambiar versiones. Prueba la restauración. Actualiza los archivos, repite la validación, revisa el plan, ejecuta las migraciones con las escrituras detenidas y usa gds up -d --wait --force-recreate web nginx. No vuelvas a importar la base en una actualización normal. Cambiar las contraseñas del archivo no cambia las de una base ya inicializada.

Para investigar fallos usa gds logs --tail=100 web db nginx y protege los registros. Para detener este despliegue sin eliminar sus volúmenes usa gds stop. Nunca uses down -v para actualizar. Ante una migración incompatible restaura la copia junto con su versión de código. El sistema previo debe conservarse mientras se completa la transición.
