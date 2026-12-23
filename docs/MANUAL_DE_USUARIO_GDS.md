# Manual de Usuario Integral · Plataforma GDS
### Sistema de Gestión Digital de Servicios, Levantamientos y Reportes Técnicos

---

## 1. Introducción y Propósito del Sistema

**GDS (Gestión Digital de Servicios)** es una plataforma web y móvil diseñada para coordinar, registrar, supervisar y documentar todo el ciclo de vida de los servicios técnicos de ingeniería y telecomunicaciones.

La plataforma conecta a todas las áreas de la empresa en un solo flujo continuo:
1. **El Proyectista** levanta los requerimientos técnicos y materiales en el sitio (*Site Survey*).
2. **Soporte Técnico** valida y autoriza la lista de equipos y materiales sugeridos.
3. **El Cotizador** elabora la propuesta económica con base en los insumos validados.
4. **La Administración** programa y asigna la ejecución del servicio a una cuadrilla técnica, fijando un plazo de entrega (*SLA*).
5. **Los Técnicos en Campo** ejecutan el servicio con monitoreo GPS, capturan fotografías, registran visitas y firmas de conformidad, incluso **sin conexión a internet (Modo Offline)**.
6. **La Dirección** supervisa en vivo el avance, los tiempos de traslado, los gastos de viáticos y exporta memorias técnicas oficiales en formato Word y PDF.

---

## 2. Roles del Sistema y Matriz de Acceso

La plataforma cuenta con 7 perfiles de usuario especializados:

| Rol Técnico | Nombre en Pantalla | Responsabilidad Principal |
|---|---|---|
| `admin` | **Administrador General** | Control total del sistema, usuarios, vehículos, desbloqueo de prórrogas, eliminación y auditoría. |
| `admin_ventas` | **Administrador de Ventas** | Supervisión comercial, gestión de cotizaciones, levantamientos y asignación de prioridades de venta. |
| `proyectistas` | **Proyectista** | Creación y documentación técnica de levantamientos en sitio (*Site Surveys*), dibujo de diagramas y memorias. |
| `soporte_tecnico` | **Soporte Técnico** | Revisión y validación de factibilidad técnica de los materiales propuestos en levantamientos antes de cotizar. |
| `cotizadores` | **Cotizador** | Costeo de materiales, cálculo de mano de obra, generación y seguimiento de cotizaciones formales. |
| `tecnicos` | **Técnico de Campo** | Ejecución de servicios, registro de traslados, toma de fotografías con geolocalización, llenado y firma de reportes. |
| `cliente` | **Cliente** | Visualización restringida del estatus de sus servicios, memorias técnicas y registro de firma de conformidad. |

---

## 3. Acceso a la Plataforma y Navegación General

### 3.1 Inicio de Sesión
1. Ingresa a la URL del sistema desde tu computadora o celular.
2. Escribe tu **correo electrónico** institucional y tu **contraseña**.
3. Haz clic en **Iniciar Sesión**.
4. El sistema te redirigirá automáticamente al **Panel de Control (Dashboard)** personalizado para tu rol.

### 3.2 Barra Superior y Navegación
* **Campana de Notificaciones:** Te avisa en tiempo real cuando se te asigna un reporte, un levantamiento, o cuando un admin aprueba/desbloquea un servicio.
* **Menú Lateral / Inferior (Móvil):** Acceso rápido a tus módulos activos:
  * 📊 **Dashboard:** Resumen de métricas y tareas urgentes.
  * 📋 **Site Surveys:** Levantamientos en sitio.
  * 📄 **Reportes Técnicos:** Órdenes de servicio y ejecución de campo.
  * 💰 **Cotizaciones:** Propuestas económicas.
  * 🗺️ **Mapa:** Ubicación geográfica de clientes y cuadrillas.
  * 👤 **Perfil / Cerrar Sesión:** Gestión de credenciales personales.

---

## 4. Guía Detallada por Rol de Usuario

---

### 4.1 Rol: Administrador General (`admin`)

El Administrador tiene el control total de la operación y el cumplimiento de tiempos.

#### Tareas Principales:
1. **Creación y Asignación de Reportes Técnicos:**
   - Entra a **Reportes > Nuevo Reporte**.
   - Asigna el cliente, dirección y tipo de servicio (o selecciónalo desde un *Site Survey* aprobado).
   - En la sección **Visitas**, programa los días de servicio y asigna a los **Técnicos Responsables**.
   - En la sección **SLA / Tiempo Límite**, define la **Fecha y Hora Límite de Entrega** (puedes usar los botones rápidos `+12h`, `+24h`, `+48h`, `+72h`).
   - Guarda el reporte. Los técnicos asignados recibirán una notificación inmediata en sus dispositivos.

2. **Monitoreo en Tiempo Real (Live Dashboard):**
   - Entra a **Reportes > Monitoreo en Vivo**.
   - Observa qué técnicos están en traslado (salida de oficina), quiénes llegaron a sitio, el último ping de GPS y las fotografías que se van subiendo al momento.

3. **Gestión de Reportes Bloqueados por Retraso y Prórrogas:**
   - Si un técnico no concluye su reporte dentro del tiempo fijado, el sistema **bloquea automáticamente la edición** para el técnico.
   - En tu panel verás el aviso 🔴 **Vencido**.
   - Entra al reporte en cuestión. Verás el recuadro rojo de advertencia.
   - Haz clic en **"Desbloquear y dar prórroga"**.
   - Selecciona el tiempo adicional (ej. `+24 horas`) e ingresa una justificación o motivo del retraso.
   - Al confirmar, el sistema rehabilita la edición al técnico, envía una notificación y registra permanentemente que el servicio se entregó con retraso para efectos de auditoría.

4. **Gestión de Gastos Administrativos (Viáticos):**
   - Dentro de cualquier reporte, entra a **Gastos Administrativos**.
   - Registra gastos de casetas, gasolina, alimentos, hospedaje o materiales de emergencia adjuntando el comprobante fotográfico o ticket.
   - Consulta el total acumulado de viáticos por servicio.

5. **Administración de Usuarios y Vehículos:**
   - En **Usuarios**, crea cuentas nuevas, restablece contraseñas y define roles.
   - En **Vehículos**, da de alta la flotilla para asignarla a los servicios.

---

### 4.2 Rol: Administrador de Ventas (`admin_ventas`)

Responsable del pipeline comercial desde el primer contacto hasta el cierre de la cotización.

#### Tareas Principales:
1. **Revisión de Levantamientos:** Supervisa el inventario de *Site Surveys* creados por los proyectistas.
2. **Priorización de Cotizaciones:** Asigna los levantamientos aprobados a los cotizadores correspondientes.
3. **Seguimiento a Clientes:** Consulta el estatus de las órdenes y verifica qué proyectos ya cuentan con cotización enviada y aceptada para autorizar el reporte técnico de ejecución.

---

### 4.3 Rol: Proyectista (`proyectistas`)

Responsable de visitar las instalaciones del cliente previo a la instalación para levantar requerimientos de ingeniería.

#### Tareas Principales:
1. **Crear un Site Survey (Levantamiento):**
   - Entra a **Site Survey > Nuevo Levantamiento**.
   - Captura: Cliente, contacto, teléfono, ciudad y dirección.
   - Captura las **coordenadas GPS** (puedes presionar el botón de geolocalización automática del celular).
   - Describe las condiciones del sitio: canalizaciones existentes, alturas, tipo de suelo, acometidas eléctricas y trayectoria de cableado.
2. **Sugerencia de Materiales y Equipos:**
   - En la sección de materiales, lista los insumos tentativos necesarios (ej. Metros de cable UTP Cat6, conectores, bobinas, taquetes, mástil, fuentes de poder).
3. **Envío a Revisión:**
   - Al guardar, el levantamiento pasa al estado **Pendiente de Validación Técnica** por parte del área de Soporte Técnico.
4. **Memorias Técnicas Previas:**
   - Puedes adjuntar croquis, diagramas de red y memorias descriptivas iniciales.

---

### 4.4 Rol: Soporte Técnico (`soporte_tecnico`)

Filtro técnico de calidad que garantiza que lo proyectado sea viable antes de ponerle precio.

#### Tareas Principales:
1. **Bandeja de Validación:**
   - En tu Dashboard verás la sección **Validaciones Técnicas Pendientes**.
2. **Revisión de Materiales:**
   - Abre el Site Survey asignado.
   - Revisa la lista de materiales sugerida por el Proyectista.
   - Determina si las cantidades y especificaciones son correctas para el estándar de la empresa.
3. **Dictamen:**
   - **Validar:** Aprueba la lista. El levantamiento cambia de estatus a **Apto para Cotizar**.
   - **Solicitar Cambios:** Escribe las observaciones técnicas necesarias (ej. "Aumentar metraje de fibra por curvas de radio amplio"). El proyectista es notificado para ajustar.

---

### 4.5 Rol: Cotizador (`cotizadores`)

Transforma los requerimientos técnicos aprobados en una cotización comercial formal.

#### Tareas Principales:
1. **Atender Levantamientos Aptos:**
   - En tu panel verás los Site Surveys marcados como **Aptos**.
2. **Generar Cotización:**
   - Haz clic en **Cotizar Materiales**.
   - Los materiales aprobados por Soporte Técnico se importan automáticamente a la cotización.
   - Ingresa precios unitarios, costos de mano de obra, viáticos proyectados y márgenes de utilidad.
3. **Emisión:**
   - Guarda y genera el documento formal de cotización para presentar al cliente.
   - Una vez ganada la cotización, se vincula al alta del Reporte Técnico de servicio.

---

### 4.6 Rol: Técnico de Campo (`tecnicos`)

Ejecutor directo del servicio en las instalaciones del cliente. Este rol cuenta con optimizaciones especiales para uso en teléfonos móviles y trabajo sin internet.

#### Flujo Operativo Paso a Paso:

```
[1. Dashboard] ──► [2. Salida Oficina] ──► [3. Llegada a Sitio]
                                                    │
                                                    ▼
[6. Cierre y Firma] ◄── [5. Captura Evidencias] ◄── [4. Salida de Sitio]
```

#### Paso 1: Ver tus servicios asignados
- Al entrar a tu cuenta verás tus **Reportes Pendientes**.
- Cada reporte te muestra: Cliente, Dirección, Tipo de Servicio y un indicador de **Plazo de Entrega** (ej. "Quedan 18 horas" o "Vence pronto").

#### Paso 2: Registrar Salida de Oficina
- Al subirte al vehículo para iniciar el viaje, abre el reporte y presiona el botón:
  `[ Registrar Salida de Oficina ]`
- Esto activa el monitoreo en vivo para que administración sepa que vas en camino y registra la hora oficial de inicio del servicio.

#### Paso 3: Llegada a Sitio (Visitas)
- Al llegar a las instalaciones del cliente, presiona:
  `[ Registrar Llegada a Sitio ]` (o marca la hora de inicio de la visita).
- El sistema toma automáticamente la fecha, hora exacta y tu posición GPS.

#### Paso 4: Captura de Evidencias y Trabajo Técnico
- Durante el servicio:
  - Toma fotografías de las diferentes etapas: **Antes (falla o estado inicial)**, **Durante (trabajos y canalización)** y **Después (resultado final terminado y etiquetado)**.
  - Describe brevemente qué se muestra en cada foto.
  - Registra las fallas encontradas y la solución técnica aplicada.
  - Registra los materiales efectivamente instalados o consumidos.

#### Paso 5: Salida de Sitio y Firma del Cliente
- Al terminar los trabajos en el lugar:
  - Presiona `[ Registrar Salida de Sitio ]`.
  - En la sección **Firma del Cliente**, presiona `[ Firmar Cliente ]`.
  - Pide al encargado o cliente que dibuje su firma digital en la pantalla del celular y escribe su nombre/cargo.
  - Presiona `[ Usar esta firma ]`.

#### Paso 6: Regreso a Oficina y Cierre
- Al volver a la base, presiona `[ Registrar Regreso a Oficina ]` y guarda el reporte.
- Si todas las visitas concluyeron, el reporte pasa a estatus **Completado**.

---

### 4.7 Rol: Cliente (`cliente`)

Diseñado para transparencia y auditoría del cliente final.

#### Capacidades:
- Consulta del historial de servicios atendidos en sus sucursales o plantas.
- Descarga de la **Memoria Técnica** y reporte fotográfico de las órdenes concluidas.
- Verificación de firmas y personal que asistió a sus instalaciones.

---

## 5. Módulos Operativos en Detalle

---

### 5.1 Control de Tiempos de Entrega (SLA) y Bloqueo por Retraso

Para asegurar que los reportes no queden abiertos indefinidamente, GDS cuenta con un motor de cumplimiento de plazos:

1. **Fijación del Plazo:**
   - Al crear o programar el servicio, el administrador fija una fecha y hora límite de entrega.
2. **Semáforo Visual:**
   - 🟢 **En tiempo:** Faltan más de 3 horas para el límite. El técnico trabaja normalmente.
   - 🟡 **Próximo a vencer:** Faltan menos de 3 horas. Aparece un banner de advertencia en el reporte y en el dashboard.
   - 🔴 **Vencido / Bloqueado:** Se superó la fecha/hora límite sin haberse completado el reporte.
3. **Efecto del Bloqueo:**
   - El técnico entra al reporte y todo el formulario queda en **Modo Solo Lectura**.
   - No puede modificar campos, ni subir fotos, ni alterar datos.
   - Aparece un mensaje indicando que el tiempo expiró y debe contactar a Administración.
4. **Desbloqueo:**
   - Únicamente el Administrador puede ingresar al reporte y presionar **Desbloquear y dar prórroga**.
   - El sistema almacena quién lo autorizó, en qué fecha y el reporte conserva permanentemente la marca **"Entregado con retraso"** para métricas de desempeño.

---

### 5.2 Operación Offline (Sin Internet en Campo)

El sistema cuenta con tecnología **PWA (Progressive Web App)** y sincronización en segundo plano:

#### ¿Cómo funciona cuando estás en un sótano o zona sin señal?
1. **Carga Previa:** Abre el reporte antes de perder señal (por ejemplo en la mañana o al salir de oficina). El sistema guarda en la memoria interna de tu teléfono el formulario y sus catálogos.
2. **Trabajo Desconectado:**
   - Puedes seguir llenando observaciones, notas, materiales y capturando fotos.
   - Los datos se guardan de forma segura en la base de datos local de tu navegador (*IndexedDB*).
   - Verás un indicador: 📡 **"Modo sin conexión - Cambios pendientes de sincronizar"**.
3. **Sincronización Automática:**
   - En cuanto tu celular detecte señal celular (4G/5G) o te conectes a un Wi-Fi, el sistema envía automáticamente todas las fotos y cambios acumulados al servidor central.
   - Cada evento tiene un identificador único que evita duplicaciones de datos o pérdida de información.

> [!IMPORTANT]
> **Recomendación para técnicos:** No cierres la pestaña del navegador en modo incógnito mientras tengas cambios pendientes de sincronizar. Mantén la aplicación abierta hasta ver el mensaje de confirmación "Sincronizado correctamente".

---

### 5.3 Memorias Técnicas y Reportes Fotográficos

El módulo de memorias permite generar carpetas de entrega técnica ejecutivas:

* **Reportes Fotográficos:** Organiza hasta decenas de fotografías con fecha, hora, coordenadas y descripción técnica maquetadas automáticamente en cuadrículas de 2 o 4 fotos por página en PDF.
* **Anotaciones sobre Fotos:** En la memoria técnica puedes trazar flechas, círculos o textos directamente sobre una fotografía para resaltar detalles críticos (ej. "Fibra óptica dañada", "Conector sulfatado").
* **Descarga:** Se puede descargar el documento editable en Word (`.docx`) o en documento cerrado (`.pdf`) listo para remitir al cliente.

---

### 5.4 Mapa de Servicios

Accesible desde el menú lateral:
- Muestra pines interactivos con la ubicación exacta de cada servicio.
- **Verde:** Servicios completados.
- **Rojo parpadeante:** Servicios actualmente en curso (*En Vivo*).
- **Azul:** Servicios programados / asignados.
- Al hacer clic en un pin, muestra la ficha del cliente, técnicos asignados y un botón directo para navegar mediante Google Maps o Waze.

---

## 6. Resumen de Flujo de Trabajo (Workflow General)

```mermaid
flowchart TD
    A["Proyectista crea Site Survey"] --> B["Soporte Técnico revisa materiales"]
    B -- "Requiere ajustes" --> A
    B -- "Aprobado (Apto)" --> C["Cotizador elabora propuesta económica"]
    C --> D["Cliente aprueba cotización"]
    D --> E["Admin crea Reporte Técnico y fija SLA"]
    E --> F["Técnico registra salida de oficina"]
    F --> G["Técnico llega a sitio y ejecuta servicio"]
    G --> H["Técnico captura fotos, datos y firma"]
    H --> I{"¿Dentro del plazo límite?"}
    I -- "Sí" --> J["Reporte completado a tiempo"]
    I -- "No (Vencido)" --> K["Bloqueo automático de edición"]
    K --> L["Admin evalúa y otorga prórroga"]
    L --> M["Reporte completado con retraso"]
    J --> N["Generación de Memoria Técnica"]
    M --> N
```

---

## 7. Preguntas Frecuentes y Solución de Problemas

### P1: Me sale un error 404 al abrir el enlace de un reporte asignado.
* **Causa:** El reporte fue creado sin asignarte explícitamente en el personal de la visita o en el campo de técnicos.
* **Solución:** Pide al Administrador que ingrese al reporte, agregue tu nombre en la tabla de Visitas o Personal y guarde los cambios.

### P2: Mi reporte aparece bloqueado y no puedo guardar cambios.
* **Causa:** Excediste la fecha y hora límite de entrega que administración asignó al servicio.
* **Solución:** Comunícate con el Administrador para solicitar una prórroga. El Administrador presionará el botón "Desbloquear" en su pantalla y te otorgará horas adicionales.

### P3: ¿Por qué en mi panel de técnico dice "1 servicio asignado" pero no tengo reportes pendientes?
* **Causa:** La tarjeta "Servicios asignados" cuenta los **Site Surveys (levantamientos)** que tienes encomendados para inspección. La tarjeta de **Reportes pendientes** cuenta las órdenes de servicio en ejecución.

### P4: Las fotografías tomadas en campo no suben.
* **Causa:** Conexión a internet inestable o sin cobertura celular.
* **Solución:** No te preocupes; el sistema activará el almacenamiento local offline. En cuanto recuperes señal, las fotos se subirán solas en segundo plano.

---

*Manual generado para la plataforma GDS v2.0.*
