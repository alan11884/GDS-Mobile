# APP-05 · Preparación para Linux

Candidato de Django 9fc4ec1 sobre INT-05 c0956cc. Solo cambian cuatro archivos de mobile_api. Sin migraciones ni cambios de red. Ningún script aplica el despliegue.

## Antes de la ventana

1. Comprobar la huella SHA-256 del ZIP por separado. Extraer en una carpeta privada nueva fuera de producción. Desde GitHub, usar la carpeta deploy/app05 de una copia independiente de develop fijada al commit verificado. El paquete incluye el tar de cuatro archivos del commit 9fc4ec1. No ejecutar desde la carpeta de producción.

2. En la carpeta del paquete, revisar los scripts y ejecutar primero solo lectura.

    sha256sum -c SHA256SUMS
    sudo python3 -B preflight.py

3. Confirmar espacio y RAM, verificar respaldo reciente restaurable de MariaDB, volúmenes, código, secretos y configuración activa, incluida la superposición INT-05. Conservar la imagen activa. Revisar en /actualizaciones/ que el código 15 esté libre, sea superior a los publicados y no haya una política obligatoria previa incompatible.
4. Con autorización para usar recursos del servidor, ejecutar sudo bash validate.sh. Construye una imagen local a partir de la versión activa verificada. Usa una base temporal sin puertos ni volúmenes de producción. Si falla, detener aquí. Evitar reconstruir desde el directorio de producción que conserva cambios locales.
5. Identificar la invocación de Compose que mantiene INT-05. Comparar la imagen, los archivos activos y el entorno sin imprimir credenciales. Si el comando base no reproduce el contenedor real, detener. Si deploy/gds.sh ya incorpora compose.int05.yaml, omitir la segunda referencia a ese archivo. Sustituir PAQUETE por la ruta absoluta del paquete verificado. Simular ambos sentidos desde gds-mobile.

    sudo sh deploy/gds.sh -f /etc/gds-integraciones/gds-mobile/compose.int05.yaml -f PAQUETE/candidate.yaml --dry-run up -d --no-deps --no-build --pull never web
    sudo sh deploy/gds.sh -f /etc/gds-integraciones/gds-mobile/compose.int05.yaml -f PAQUETE/rollback.yaml --dry-run up -d --no-deps --no-build --pull never web

## Ventana autorizada por separado

Aplicar únicamente tras revisar que las simulaciones recrean solo web y que las variables, certificados, redes y volúmenes se conservan. Prever una interrupción breve. Ejecutar el primer comando sin --dry-run. Comprobar en dos minutos la imagen y salud, HTTPS por VPN en https://10.255.100.34:8400/api/mobile/v1/health/, inicio de sesión, consulta de versiones y vista previa con administrador. Comprobar acceso de la versión anterior. No importar gastos reales como prueba. Mantener el archivo candidato en el comando permanente de arranque para evitar volver por accidente a la imagen anterior.

Si falla una verificación, detener la publicación y aplicar el segundo comando sin --dry-run, restaurando también la invocación anterior de arranque. Verificar nuevamente salud, HTTPS y acceso. No restaurar la base por un cambio de imagen. No usar down, prune ni borrar volúmenes. Si ya se distribuyó Android, despublicarlo evita nuevas descargas pero no revierte instalaciones. La versión anterior de Django carece de las rutas nuevas.

## Android

Después de validar Django, publicar primero como opcional solo tras comprobar firma, código, tamaño, SHA-256 y prueba de instalación. La publicación de Django es global para los usuarios autenticados. Hacer el piloto antes de marcar Publicada. No activar Obligatoria durante la prueba.
