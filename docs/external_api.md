# API externa GDS

Base local:

```text
http://127.0.0.1:8000/api/v1/
```

Base HTTPS de ejemplo:

```text
https://gds.example.com/api/v1/
```

## Autenticacion

Todas las rutas requieren un token en alguno de estos headers:

```http
Authorization: Bearer TU_TOKEN
```

o:

```http
X-API-Key: TU_TOKEN
```

El token se configura con la variable de entorno `GDS_EXTERNAL_API_TOKEN`.
Si el token no está configurado, la API externa queda deshabilitada.

## Endpoints

```http
GET /api/v1/health/
GET /api/v1/site-surveys/
GET /api/v1/site-surveys/{id}/
GET /api/v1/quote-site-surveys/
GET /api/v1/quote-site-surveys/{id}/
GET /api/v1/quote-site-surveys-entrada/
GET /api/v1/quote-site-surveys-entrada/{id}/
GET /api/v1/reportes/
GET /api/v1/reportes/{id}/
GET /api/v1/servicios-pendientes/
GET /api/v1/search/?q=cliente
GET /api/v1/external/locations/
```

## Filtros

Site surveys:

```text
?cliente=acme
?ciudad=monterrey
?status=validado,apto
?updated_after=2026-07-16
?page=1&limit=25
```

Site surveys para cotizadores externos:

```text
?cotizador=Ramiro
?cliente=acme
?ciudad=monterrey
?pending_only=1
?updated_after=2026-07-16
?page=1&limit=25
```

Este endpoint solo entrega levantamientos con estado `apto`, es decir, liberados para cotizar. Incluye datos de cliente, proyecto, ubicacion, fecha, cotizador asignado, tecnico, materiales sugeridos, servicios propuestos, observaciones de campo y semaforo de dias sin cotizacion. No expone fotografias ni archivos internos.

Formato compatible con el modelo externo `SiteSurveyEntrada`:

```text
GET /api/v1/quote-site-surveys-entrada/
GET /api/v1/quote-site-surveys-entrada/{id}/
```

Usa los mismos filtros que `quote-site-surveys`, pero devuelve campos planos como `origen`, `sistema_origen`, `folio_externo`, `titulo_proyecto`, `cliente_nombre`, `cliente_direccion`, `lat`, `lng`, `materiales_sugeridos`, `servicios_propuestos`, `fotos_json`, `propuestas_json` y `datos_originales_json`, para que el otro sistema pueda mapearlos directamente al modelo `SiteSurveyEntrada`.

Reportes:

```text
?cliente=acme
?tipo_servicio=videovigilancia
?updated_after=2026-07-16
?page=1&limit=25
```

### INT-04 · Servicios pendientes para Parque Vehicular

Parque Vehicular consulta GDS por HTTPS con GET en
`/api/v1/servicios-pendientes/`. GDS no envía datos automáticamente.
La credencial opcional `GDS_PARQUE_SERVICES_TOKEN` permite consultar únicamente
esta ruta, con o sin barra final. Usar un valor exclusivo y distinto del token
general y del de gastos. Enviar en la cabecera Authorization con esquema Bearer.
Vacío deja desactivada la credencial específica. El token general conserva su
acceso por compatibilidad. No registrar credenciales en Git ni en las URL.

Combinar los filtros según sea necesario. Los identificadores son de GDS.
Una consulta sin coincidencias devuelve una lista vacía. Usar visit_id como
clave de cada visita, incluso si hay varias para el mismo reporte.
El filtro updated_after es inclusivo y contempla cambios en visita o reporte.
Para detectar visitas finalizadas o retiradas, reconciliar periódicamente el
listado completo recorriendo las páginas hasta has_next=false. No interpretar
una respuesta parcial o un error como cancelación.


```text
?service_id=25&visit_id=41
?driver_id=17
?status=pendiente,en_progreso
?scheduled_from=2026-12-01
?scheduled_to=2026-12-31
?updated_after=2026-12-14T10:30:00-06:00
?page=1&limit=25
```

Cada elemento representa una visita pendiente o en curso. El endpoint no entrega
telefonos, contactos, notas, firmas, evidencias ni archivos. Para que `driver.id`
tenga valor, el administrador debe seleccionar el conductor en la visita.

Ejemplo sin datos personales:

```json
{
  "success": true,
  "pagination": {
    "page": 1,
    "limit": 25,
    "total_pages": 1,
    "total_items": 1,
    "has_next": false,
    "has_previous": false
  },
  "data": [
    {
      "service_id": 25,
      "service_folio": "GDS-RT-00025",
      "visit_id": 41,
      "status": "pendiente",
      "service_status": "asignado",
      "service_type": "Servicio de ejemplo",
      "driver": {"id": 17},
      "schedule": {
        "date": "2026-12-16",
        "start_time": "08:00:00",
        "end_time": "12:00:00"
      },
      "destination": {
        "name": "Cliente de ejemplo",
        "address": "Zona industrial, edificio 2",
        "city": "Ciudad de ejemplo",
        "lat": 19.432608,
        "lng": -99.133209
      },
      "vehicle": {
        "id": 4,
        "name": "Unidad 04",
        "plates": "ABC-000"
      },
      "updated_at": "2026-12-14T10:30:00-06:00"
    }
  ]
}
```

La dirección HTTPS y la autoridad certificadora deben corresponder al proxy
del entorno. Verificar el certificado y evitar redirecciones a otros destinos.

Ubicaciones para mapa externo:

```text
GET /api/v1/external/locations/
```

Este endpoint resume reportes y site surveys con coordenadas para que otro sistema pueda pintarlos en un mapa sin consultar archivos ni evidencias.

## Ejemplos curl

```bash
curl -H "Authorization: Bearer ${GDS_EXTERNAL_API_TOKEN:?}" \
  "https://gds.example.com/api/v1/site-surveys/?status=validado,apto"
```

```bash
curl -H "Authorization: Bearer ${GDS_EXTERNAL_API_TOKEN:?}" \
  "https://gds.example.com/api/v1/reportes/?limit=10"
```

Ejemplo para el sistema externo de cotizadores:

```bash
curl -H "Authorization: Bearer ${GDS_EXTERNAL_API_TOKEN:?}" \
  "https://gds.example.com/api/v1/quote-site-surveys/?cotizador=Ramiro&pending_only=1"
```

Ejemplo directo para crear registros `SiteSurveyEntrada` en el otro sistema:

```bash
curl -H "Authorization: Bearer ${GDS_EXTERNAL_API_TOKEN:?}" \
  "https://gds.example.com/api/v1/quote-site-surveys-entrada/?cotizador=Ramiro&pending_only=1"
```

La API solo entrega datos generales: cliente, proyecto/servicio, ubicacion, fechas, responsables y timestamps. No expone fotografias, archivos ni notas administrativas.

## INT-05 · Validación local bidireccional

Ejecutar en un entorno de pruebas con base aislada y OpenSSL 1.1.1 o posterior
en PATH. Si falta el ejecutable, Django omite las tres pruebas. Verificar que
las tres se ejecuten sin omisiones.

```sh
python manage.py test external_api.test_bidirectional
```

El cliente de Django simula a Parque Vehicular al consultar las visitas.
La lectura de gastos usa un servidor HTTPS temporal en 127.0.0.1, con certificado
de prueba y puerto aleatorio. El administrador elige la comprobación de forma
manual. La API de gastos no incluye una referencia al reporte de GDS.

Se comprueban paginación, importación con CSRF, reintento sin duplicados,
total del reporte, cierre de visita, credenciales intercambiadas, rechazo de
un certificado no confiable y recuperación tras una indisponibilidad.
La prueba no valida la VPN, el proxy, los certificados desplegados ni el
cliente real de Parque Vehicular.
