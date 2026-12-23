# GDS-Mobile

Backend Django, sistema web y API para Android. Mantener este repositorio privado.

## Desarrollo local

Instala las dependencias de requirements.txt en un entorno virtual. Copia .env.example a .env y genera una SECRET_KEY propia. Completa la conexión a una base de pruebas. Para habilitar la API externa configura GDS_EXTERNAL_API_TOKEN en ambos sistemas. La integración queda desactivada si está vacío.

Antes de ejecutar migraciones, comprueba la base seleccionada. Usa `python manage.py check` para validar la configuración.

## Archivos privados que Git omite

- La exportación Word de Site Surveys necesita `templates/site_survey_template.docx`. Instala una copia corporativa revisada en esa ruta antes de construir la imagen.
- La memoria técnica usa `templates/reportes/memoria_tecnica_template.docx` si existe. Sin ella, se genera un documento base. Emplea una plantilla limpia, sin datos de clientes, claves, imágenes sobrantes ni metadatos internos.
- Las fotos de personal en `static/assets/img/personal/` y el script local de Synology se administran aparte.
- La base de datos, media, private_materials y private_apks requieren sus propios respaldos y restauración. Git no los conserva.

## Linux

Sigue [la guía de Docker Compose](deploy/PRODUCCION.md). Genera en el servidor su propio .env.production y configura el certificado. No incluyas el archivo .env local en el despliegue ni compartas las imágenes Docker que incorporen plantillas internas.

## Antes de publicar

Revisa `git status --short`, `git diff --cached --stat` y los archivos nuevos. Comprueba las rutas locales con `git check-ignore -v .env media/ejemplo.jpg deploy/tls/privkey.pem`. No fuerces la inclusión de archivos omitidos. Para cambiar secretos usa la configuración del servidor.
