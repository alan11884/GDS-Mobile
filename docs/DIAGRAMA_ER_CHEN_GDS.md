# Diagrama Entidad - Relación (Modelo de Chen)
### Base de Datos del Sistema GDS (Gestión Digital de Servicios)

Este documento presenta el **Diagrama Entidad-Relación (E-R) formal bajo la notación clásica de Peter Chen**, siguiendo exactamente la estructura y simbología solicitada:
* **Rectángulos:** Entidades principales y fuertes de la base de datos.
* **Rombos:** Relaciones y verbos de acción entre entidades.
* **Elipses / Óvalos:** Atributos de cada entidad (claves primarias $\underline{subrayadas}$).
* **Triángulo invertido (`Es_un`):** Especialización / Generalización de roles a partir de la entidad base `USUARIO`.
* **Etiquetas numéricas:** Cardinalidades de mapeo ($1:1$, $1:N$, $M:N$).

---

## 1. Archivos del Diagrama E-R en Alta Resolución

* 🖼️ **Versión Imagen PNG (300 DPI - 5700x4500):** [diagrama_er_chen_gds.png](diagrama_er_chen_gds.png)
* 📐 **Versión Vectorial SVG (Sin pérdida de calidad al zoom):** [diagrama_er_chen_gds.svg](diagrama_er_chen_gds.svg)

---

## 2. Representación Estructurada del Diagrama (Modelo Chen)

```mermaid
flowchart TD
    %% Entidades principales
    subgraph USR_ZONE["Jerarquía de Usuarios"]
        USR["USUARIO"]
        ISA{"Es_un"}
        ADM["ADMIN"]
        TEC["TÉCNICO"]
        PROY["PROYECTISTA"]
        COT["COTIZADOR"]
        
        USR --> ISA
        ISA --> ADM
        ISA --> TEC
        ISA --> PROY
        ISA --> COT
    end

    CLI["CLIENTE"]
    SURV["SITE_SURVEY"]
    COTZ["COTIZACIÓN"]
    REP["REPORTE_TÉCNICO"]
    VEH["VEHÍCULO"]
    VIS["VISITA"]
    FOT["FOTOGRAFÍA"]
    MAT["MATERIAL"]
    GAS["GASTO_VIÁTICO"]
    MEM["MEMORIA_TÉCNICA"]
    NOTIF["NOTIFICACIÓN"]

    %% Relaciones (Rombos)
    R_SOL{"Solicita"}
    R_LEV{"Levanta"}
    R_ORIG{"Origina"}
    R_ELAB{"Elabora"}
    R_DER{"Deriva_en"}
    R_ASIG{"Asigna"}
    R_EJEC{"Ejecuta"}
    R_VEH{"Asignado_a"}
    R_VIS{"Registra"}
    R_FOT{"Evidencia"}
    R_MAT{"Consume"}
    R_GAS{"Genera"}
    R_MEM{"Documenta"}
    R_NOT{"Recibe"}

    %% Conexiones con cardinalidades
    CLI -- "1" --> R_SOL -- "N" --> SURV
    PROY -- "1" --> R_LEV -- "N" --> SURV
    SURV -- "1" --> R_ORIG -- "N" --> COTZ
    COT -- "1" --> R_ELAB -- "N" --> COTZ
    SURV -- "1" --> R_DER -- "N" --> REP
    ADM -- "1" --> R_ASIG -- "N" --> REP
    TEC -- "M" --> R_EJEC -- "N" --> REP
    VEH -- "1" --> R_VEH -- "N" --> REP
    REP -- "1" --> R_VIS -- "N" --> VIS
    REP -- "1" --> R_FOT -- "N" --> FOT
    REP -- "1" --> R_MAT -- "N" --> MAT
    REP -- "1" --> R_GAS -- "N" --> GAS
    REP -- "1" --> R_MEM -- "1" --> MEM
    USR -- "1" --> R_NOT -- "N" --> NOTIF
```

---

## 3. Diccionario del Modelo Chen

### 3.1 Entidades y sus Atributos (Elipses)

| Entidad (Rectángulo) | Atributos Clave (Elipses) | Clave Primaria ($\underline{PK}$) | Descripción en el Sistema |
|---|---|---|---|
| **`USUARIO`** | `nombre`, `correo`, `rol`, `activo`, `password` | $\underline{id\_usuario}$ | Tabla `users` (`CustomUser`). Personal de la empresa. |
| **`CLIENTE`** | `nombre`, `dirección`, `teléfono`, `ciudad`, `contacto` | $\underline{id\_cliente}$ | Tabla `clientes`. Empresas o clientes que solicitan obras. |
| **`SITE_SURVEY`** | `descripción`, `materiales_sugeridos`, `estatus`, `lat_lng` | $\underline{id\_survey}$ | Tabla `site_surveys`. Levantamiento técnico preliminar. |
| **`COTIZACIÓN`** | `monto`, `estatus`, `autorizada`, `comentarios` | $\underline{id\_cotiz}$ | Tabla `cotizaciones`. Propuesta comercial presupuestada. |
| **`REPORTE_TÉCNICO`** | `tipo_servicio`, `estatus`, `fecha_límite_sla`, `fue_retrasado`, `firma_cliente`, `lat_lng` | $\underline{id\_reporte}$ | Tabla `reports`. Orden de ejecución de servicio en campo. |
| **`VEHÍCULO`** | `nombre`, `placas` | $\underline{id\_vehic}$ | Tabla `vehicles`. Flotilla vehicular asignada a servicios. |
| **`VISITA`** | `fecha`, `hora_inicio`, `hora_fin`, `salida_oficina`, `regreso_oficina` | $\underline{id\_visita}$ | Tabla `reporte_visitas`. Jornadas y traslados de técnicos. |
| **`FOTOGRAFÍA`** | `ruta`, `descripción`, `etapa` (antes, durante, después), `lat_lng` | $\underline{id\_foto}$ | Tabla `report_photos`. Evidencias visuales de auditoría. |
| **`MATERIAL`** | `nombre`, `cantidad` | $\underline{id\_material}$ | Tabla `report_materials`. Insumos efectivamente instalados. |
| **`GASTO_VIÁTICO`** | `categoría` (gasolina, casetas, alimentos), `importe`, `comprobante` | $\underline{id\_gasto}$ | Tabla `report_expenses`. Gastos de viáticos y compras en sitio. |
| **`MEMORIA_TÉCNICA`** | `nombre_proy`, `objetivo`, `solución_arq`, `secciones_json` | $\underline{id\_memoria}$ | Tabla `report_technical_memories`. Documentación ejecutiva final. |
| **`NOTIFICACIÓN`** | `título`, `mensaje`, `link_url`, `leído_en` | $\underline{id\_notif}$ | Tabla `notifications`. Alertas internas y push en tiempo real. |

---

### 3.2 Especialización / Generalización (`Es_un`)

A partir de la entidad genérica **`USUARIO`**, mediante el triángulo invertido de herencia **`Es_un`**, se derivan los 4 roles operativos principales:
1. **`ADMIN` (`admin` / `admin_ventas`):** Administradores que programan reportes, gestionan vehículos y autorizan prórrogas de SLA.
2. **`TÉCNICO` (`tecnicos`):** Cuadrillas de campo que ejecutan las órdenes, registran visitas y suben firmas/fotos.
3. **`PROYECTISTA` (`proyectistas`):** Ingenieros de levantamiento que crean los Site Surveys.
4. **`COTIZADOR` (`cotizadores`):** Responsables comerciales que elaboran y costean las cotizaciones.

---

### 3.3 Relaciones (Rombos) y Cardinalidades

| Relación (Rombo) | Entidad Origen | Cardinalidad | Entidad Destino | Atributos Propios de la Relación | Significado de Negocio |
|---|---|---|---|---|---|
| **`Solicita`** | `CLIENTE` | $1 : N$ | `SITE_SURVEY` | — | Un cliente solicita uno o varios levantamientos en sus inmuebles. |
| **`Levanta`** | `PROYECTISTA` | $1 : N$ | `SITE_SURVEY` | — | Un proyectista acude al sitio y levanta uno o más Site Surveys. |
| **`Origina`** | `SITE_SURVEY` | $1 : N$ | `COTIZACIÓN` | — | Un levantamiento da origen a una o varias versiones de cotización. |
| **`Elabora`** | `COTIZADOR` | $1 : N$ | `COTIZACIÓN` | — | Un cotizador elabora y da seguimiento a múltiples cotizaciones. |
| **`Deriva_en`** | `SITE_SURVEY` | $1 : N$ | `REPORTE_TÉCNICO` | — | Un levantamiento aprobado deriva en una orden de servicio técnico. |
| **`Asigna`** | `ADMIN` | $1 : N$ | `REPORTE_TÉCNICO` | `fecha_asign` | Administración programa la orden y fija la cuadrilla y el SLA. |
| **`Ejecuta`** | `TÉCNICO` | $M : N$ | `REPORTE_TÉCNICO` | — | Varios técnicos participan en un reporte; un técnico atiende varios reportes. |
| **`Asignado_a`** | `VEHÍCULO` | $1 : N$ | `REPORTE_TÉCNICO` | — | Un vehículo de flotilla es asignado a la cuadrilla de un reporte. |
| **`Registra`** | `REPORTE_TÉCNICO` | $1 : N$ | `VISITA` | — | Un reporte puede componerse de 1 o varios días de visita en sitio. |
| **`Evidencia`** | `REPORTE_TÉCNICO` | $1 : N$ | `FOTOGRAFÍA` | — | Un reporte documenta múltiples fotografías por etapas (Antes/Durante/Después). |
| **`Consume`** | `REPORTE_TÉCNICO` | $1 : N$ | `MATERIAL` | — | Un reporte registra el inventario de materiales consumidos. |
| **`Genera`** | `REPORTE_TÉCNICO` | $1 : N$ | `GASTO_VIÁTICO` | — | Un servicio genera gastos administrativos con tickets adjuntos. |
| **`Documenta`** | `REPORTE_TÉCNICO` | $1 : 1$ | `MEMORIA_TÉCNICA` | — | Cada reporte concluido cuenta con su memoria técnica ejecutiva. |
| **`Recibe`** | `USUARIO` | $1 : N$ | `NOTIFICACIÓN` | — | Cada usuario recibe un feed de notificaciones del sistema. |
