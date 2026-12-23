# GDS — API móvil v1 / etapa 1

Esta entrega añade una API independiente en Django sin dependencias nuevas. No instala una app Android ni implementa todavía escritura/sincronización de reportes. El navegador y `/api/v1/` conservan sus rutas originales.

## Instalar sobre una copia de pruebas del sistema existente

1. Respalda el código, la base MySQL, `.env` y `media/` originales. No reemplaces ni borres esos archivos. El ZIP completo es una copia de código sin datos privados, no un respaldo de producción.
2. Preferentemente aplica `GDS_Mobile_API_Parche.zip` encima de la misma versión del código, desde la carpeta que contiene `manage.py`. Contiene solo `mobile_api/`, `mysite/settings.py`, `mysite/urls.py`, `.env.example` y este manual. Si tus settings/urls cambiaron desde el ZIP original, fusiona las dos adiciones en lugar de sobrescribirlos. La adición de settings es la app `mobile_api.apps.MobileApiConfig` y la variable `MOBILE_API_ALLOW_INSECURE_DEV`; la de urls es `path('api/mobile/v1/', include('mobile_api.urls'))`.
3. Activa el entorno virtual existente. Si necesitas instalar dependencias, usa `python -m pip install -r requirements.txt` con tu entorno compatible con Django 4.2 y mysqlclient. No se añadieron dependencias.
4. Verifica que `.env` apunta a la base de pruebas y contiene el SECRET_KEY, DB_* y ALLOWED_HOSTS correctos. Mantén `MOBILE_API_ALLOW_INSECURE_DEV=False` en producción.
5. Ejecuta:

```shell
python manage.py check
python manage.py showmigrations mobile_api
python manage.py migrate --plan
python manage.py migrate mobile_api
python manage.py test mobile_api
```

La migración añade únicamente `mobile_api_mobilesession`; si hay dependencias pendientes, Django puede aplicar también las migraciones requeridas de cuentas. Revisa el plan antes de ejecutar. Las pruebas requieren una base de pruebas separada y permisos de creación de base de datos; nunca uses una base real como base de pruebas. Reinicia el proceso Django/Gunicorn con el procedimiento habitual del servidor. Si se usa Docker, reconstruye y migra según su despliegue.

## Conectividad y HTTPS

No se ha cambiado VPN, SSH ni puertos. Android necesita alcanzar la URL HTTPS privada (por VPN, túnel o pasarela autorizada). `127.0.0.1` en Android es el propio teléfono; solo sirve si existe un túnel local que escucha allí. No uses `0.0.0.0` como URL de cliente. Configura un nombre/IP autorizado en ALLOWED_HOSTS y un certificado confiable. Si hay proxy inverso, debe reenviar Authorization y establecer X-Forwarded-Proto únicamente desde el proxy confiable; nunca confíes en cabeceras suministradas por clientes. No publiques MySQL ni el servidor Django directamente. En producción configura límites de peticiones en el proxy y HTTPS; el límite de aplicación usa la caché Django, que por defecto es local a cada proceso y no es una defensa distribuida. Para despliegues multiproceso utiliza caché compartida y limita el tráfico en el proxy. No registres cuerpos de login/refresh ni tokens.

Para desarrollo aislado exclusivamente, `DEBUG=True` y `MOBILE_API_ALLOW_INSECURE_DEV=True` permiten HTTP; usa credenciales de prueba. La app Android futura deberá mantener HTTPS por defecto. Esta opción no es una solución para producción.

## Contrato HTTP

Base: `https://<host-autorizado>/api/mobile/v1/` (barra final requerida). JSON UTF-8. No cookies ni CSRF para estas rutas: se usan tokens explícitos. Los demás endpoints web conservan CSRF.

| Método | Ruta relativa | Autenticación |
|---|---|---|
| GET | health/ | No; comprueba DB mediante SELECT 1 |
| POST | auth/login/ | JSON username, password, device_name opcional |
| POST | auth/refresh/ | JSON refresh_token |
| POST | auth/logout/ | Bearer access válido; cuerpo {} opcional |
| GET | auth/profile/ | Bearer access |
| GET | reportes/?after_id=0&limit=50 | Bearer access; paginación por ID |
| GET | reportes/123/ | Bearer access |

Login acepta correo o usuario mediante el backend existente. Respuesta: token_type, access_token, refresh_token, access_expires_at, refresh_expires_at, user (id, username, name, email, role). Tokens aleatorios opacos, guardados como SHA-256 en MySQL; no son JWT. Access dura 30 minutos; refresh tiene vencimiento absoluto de 30 días desde el login, rota ambos tokens de forma transaccional. El cliente debe serializar renovaciones y guardar ambos tokens juntos. Si una respuesta de renovación se pierde, podrá ser necesario autenticarse de nuevo; no se debe borrar la cola offline por ello. Un cambio de contraseña, desactivación o logout invalida la sesión. Logout requiere access válido (renovar primero si venció). La sesión web no se modifica. Guarda tokens cifrados con claves de Android Keystore; no almacenes la contraseña.

Reportes: admin ve todos; técnicos y soporte solo los creados por su ID. Otros roles reciben lista vacía. Es una decisión conservadora inicial: la consulta web `Report.for_user` utiliza coincidencias parciales de nombres, que pueden confundir personas. Antes de habilitar servicios asignados a otros técnicos debemos normalizar asignaciones o validar identificadores inequívocos. No se incluyen firmas, fotos, ubicación ni otros datos fuera de la proyección inicial. El listado no es un protocolo de sincronización incremental: ID sirve para paginar, no para detectar ediciones o borrados. Android debe tratar los datos como una instantánea autorizada.

Errores: 400 formato incorrecto, 401 autenticación, 403 HTTPS, 404 reporte no accesible, 405 método, 429 límite de peticiones, 503 base no disponible (health).

## Prueba rápida (PowerShell)

```powershell
$base = 'https://HOST-AUTORIZADO/api/mobile/v1'
Invoke-RestMethod "$base/health/"
$cred = Get-Credential
$body = @{username=$cred.UserName; password=$cred.GetNetworkCredential().Password; device_name='Prueba Android'} | ConvertTo-Json
$s = Invoke-RestMethod "$base/auth/login/" -Method Post -ContentType 'application/json' -Body $body
$h = @{Authorization="Bearer $($s.access_token)"}
Invoke-RestMethod "$base/auth/profile/" -Headers $h
Invoke-RestMethod "$base/reportes/" -Headers $h
Invoke-RestMethod "$base/auth/logout/" -Method Post -Headers $h -ContentType 'application/json' -Body '{}'
Remove-Variable cred,body,s,h
```

No desactives la validación TLS. Una respuesta health correcta no sustituye la prueba de login y permisos.

## Validación y pendientes

Se verificó sintaxis Python y empaquetado; las pruebas de Django se entregan pero no pudieron ejecutarse en el entorno de preparación por falta de Django y acceso a dependencias. No se probó MySQL, FortiClient, el túnel ni producción. Antes de desplegar, revisar soporte y actualizaciones de Django, configuración TLS, rate limit compartido, secretos del sistema existente y permisos de reportes. Los tokens de esta API son independientes del token externo existente; no se cambió ese token ni el SECRET_KEY original. Revoca o rota credenciales originales si el ZIP se compartió fuera de un entorno autorizado.

Etapa 2: proyecto Android, Room, almacenamiento seguro, cola persistente, sincronización idempotente, control de versiones y conflictos; después escrituras de reportes, evidencias, firmas y GPS respetando reglas de bloqueo. Nada de esto se anuncia como implementado en esta etapa.
