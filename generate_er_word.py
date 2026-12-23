import os
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

def set_cell_background(cell, hex_color):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}><w:top w:w="{top}" w:type="dxa"/><w:bottom w:w="{bottom}" w:type="dxa"/><w:left w:w="{left}" w:type="dxa"/><w:right w:w="{right}" w:type="dxa"/></w:tcMar>')
    tcPr.append(tcMar)

def set_table_borders(table, color="D1D5DB", sz="4", val="single"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="none"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)

def add_callout(doc, text, title="NOTA TÉCNICA", border_color="0284C7", bg_color="F0F9FF"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    cell = tbl.rows[0].cells[0]
    cell.width = Inches(6.5)
    set_cell_background(cell, bg_color)
    set_cell_margins(cell, top=120, bottom=120, left=200, right=200)
    
    # Left border only
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_color}"/>'
        f'<w:top w:val="none"/>'
        f'<w:bottom w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(borders)
    
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    run_t = p.add_run(f"[{title}] ")
    run_t.bold = True
    run_t.font.name = 'Calibri'
    run_t.font.size = Pt(10)
    run_t.font.color.rgb = RGBColor(2, 132, 199)
    
    run_m = p.add_run(text)
    run_m.font.name = 'Calibri'
    run_m.font.size = Pt(9.5)
    run_m.font.color.rgb = RGBColor(30, 41, 59)
    doc.add_paragraph() # Spacing

def format_row(row, col_widths, bg_color=None, bold=False, font_size=9, align=WD_ALIGN_PARAGRAPH.LEFT, text_color=RGBColor(30,41,59)):
    for idx, cell in enumerate(row.cells):
        cell.width = col_widths[idx]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        if bg_color:
            set_cell_background(cell, bg_color)
        set_cell_margins(cell, top=80, bottom=80, left=120, right=120)
        for p in cell.paragraphs:
            p.alignment = align
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            for r in p.runs:
                r.bold = bold
                r.font.name = 'Calibri'
                r.font.size = Pt(font_size)
                r.font.color.rgb = text_color

def create_er_word_document():
    doc = Document()

    # Page Margins (Normal 1 inch)
    sections = doc.sections
    for section in sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1)
        section.right_margin = Inches(1)

    # Styles Setup
    normal_style = doc.styles['Normal']
    normal_style.font.name = 'Calibri'
    normal_style.font.size = Pt(11)
    normal_style.font.color.rgb = RGBColor(30, 41, 59)

    # ------------------ PORTADA ELEGANTE ------------------
    cover_p_space = doc.add_paragraph()
    cover_p_space.paragraph_format.space_before = Pt(60)

    p_badge = doc.add_paragraph()
    r_badge = p_badge.add_run("DOCUMENTO TÉCNICO DE ARQUITECTURA DE DATOS")
    r_badge.font.name = 'Calibri'
    r_badge.font.size = Pt(11)
    r_badge.font.bold = True
    r_badge.font.color.rgb = RGBColor(2, 132, 199)

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(10)
    p_title.paragraph_format.space_after = Pt(10)
    r_title = p_title.add_run("DIAGRAMA ENTIDAD - RELACIÓN\nY DICCIONARIO DE DATOS")
    r_title.font.name = 'Calibri'
    r_title.font.size = Pt(28)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(15, 23, 42)

    p_sub = doc.add_paragraph()
    r_sub = p_sub.add_run("Sistema GDS (Gestión de Levantamientos, Cotizaciones, Reportes de Servicio y Memorias Técnicas)")
    r_sub.font.name = 'Calibri'
    r_sub.font.size = Pt(14)
    r_sub.font.color.rgb = RGBColor(100, 116, 139)
    p_sub.paragraph_format.space_after = Pt(40)

    # Line separator
    p_line = doc.add_paragraph()
    p_line_run = p_line.add_run("―" * 45)
    p_line_run.font.color.rgb = RGBColor(2, 132, 199)
    p_line_run.bold = True
    p_line.paragraph_format.space_after = Pt(40)

    # Metadata Table
    meta_tbl = doc.add_table(rows=6, cols=2)
    meta_tbl.autofit = False
    meta_col_w = [Inches(2.2), Inches(4.3)]
    meta_data = [
        ("Sistema:", "GDS - Plataforma Web Integral"),
        ("Motor de Base de Datos:", "MySQL 8.x / MariaDB (Django ORM 4.2+)"),
        ("Módulos Cubiertos:", "Usuarios/Auth, Clientes, Vehículos, Site Surveys, Cotizaciones, Reportes de Servicio, Memorias Técnicas, Notificaciones"),
        ("Total de Entidades:", "15 Tablas de Base de Datos"),
        ("Versión del Documento:", "1.0 - Producción"),
        ("Fecha de Emisión:", "Octubre 2026"),
    ]
    for idx, (label, val) in enumerate(meta_data):
        row = meta_tbl.rows[idx]
        row.cells[0].paragraphs[0].add_run(label).bold = True
        row.cells[1].paragraphs[0].add_run(val)
        format_row(row, meta_col_w, font_size=10, bg_color="F8FAFC" if idx % 2 == 0 else "FFFFFF")
    set_table_borders(meta_tbl, color="E2E8F0")

    doc.add_page_break()

    # ------------------ SECCIÓN 1: INTRODUCCIÓN ------------------
    h1 = doc.add_heading("1. Introducción y Alcance del Sistema", level=1)
    h1.style.font.color.rgb = RGBColor(15, 23, 42)
    h1.paragraph_format.space_before = Pt(15)
    h1.paragraph_format.space_after = Pt(10)

    doc.add_paragraph(
        "El presente documento técnico especifica el Modelo Entidad - Relación (MER), la arquitectura relacional "
        "y el Diccionario de Datos completo del Sistema GDS. Esta plataforma gestiona el ciclo operativo integral "
        "de la empresa: desde la solicitud y captura en campo de levantamientos técnicos (Site Surveys), la asignación de personal, "
        "la validación técnica de materiales, el costeo y aprobación jerárquica de cotizaciones comerciales, hasta la ejecución, "
        "documentación de reportes de servicio y generación automatizada de memorias técnicas corporativas."
    )

    doc.add_paragraph(
        "La base de datos se encuentra normalizada en Tercera Forma Normal (3NF), garantizando la integridad referencial, "
        "eliminación de redundancias y consistencia en transacciones críticas mediante claves foráneas con restricciones "
        "CASCADE y SET_NULL según las reglas de negocio."
    )

    add_callout(
        doc,
        "Todas las tablas físicas utilizan llaves primarias auto-incrementales (BIGINT UNSIGNED) compatibles con "
        "el estándar de Django ORM y MySQL InnoDB, garantizando rendimiento óptimo en índices B-Tree y consultas analíticas.",
        title="ARQUITECTURA DE MOTOR INNODB"
    )

    # ------------------ SECCIÓN 2: DIAGRAMA ENTIDAD - RELACIÓN (MODELO DE PETER CHEN) ------------------
    h2 = doc.add_heading("2. Diagrama Entidad - Relación (Modelo Conceptual de Peter Chen)", level=1)
    h2.style.font.color.rgb = RGBColor(15, 23, 42)
    h2.paragraph_format.space_before = Pt(20)
    h2.paragraph_format.space_after = Pt(10)

    doc.add_paragraph(
        "El Diagrama Entidad - Relación (DER / ERD) del Sistema GDS sigue estrictamente el estándar formal propuesto por "
        "Peter Chen (1976), ampliamente utilizado en la ingeniería de bases de datos para el modelado conceptual de sistemas. "
        "En esta notación formal, las entidades se representan mediante rectángulos, las relaciones mediante rombos, "
        "los atributos mediante elipses y las claves primarias mediante texto subrayado."
    )

    # Embed Chen diagram image
    img_chen_path = r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion_chen.png"
    if os.path.exists(img_chen_path):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(10)
        p_img.paragraph_format.space_after = Pt(5)
        run_img = p_img.add_run()
        run_img.add_picture(img_chen_path, width=Inches(6.5))
        
        p_caption = doc.add_paragraph()
        p_caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_cap = p_caption.add_run("Figura 1: Diagrama Entidad - Relación Formal del Sistema GDS (Notación de Peter Chen).")
        r_cap.font.italic = True
        r_cap.font.size = Pt(9)
        r_cap.font.color.rgb = RGBColor(100, 116, 139)

    add_callout(
        doc,
        "Simbología de Peter Chen implementada en el diagrama:\n"
        "• Rectángulo simple: Entidades fuertes con existencia independiente (USUARIO, CLIENTE, SITE_SURVEY, COTIZACION, REPORTE, MEMORIA_TECNICA, VEHICULO, GUIA_TECNICA, NOTIFICACION).\n"
        "• Doble rectángulo: Entidades débiles dependientes de existencia e identificación (FOTO_SURVEY, DIAGRAMA_SURVEY, ACTIVIDAD_SURVEY, FOTO_REPORTE, MATERIAL_REPORTE, VISITA_REPORTE).\n"
        "• Rombo simple: Relaciones estándar entre entidades (SOLICITA, VALIDA, ORIGINA, ELABORA, DERIVA_EN, DOCUMENTA, ASIGNA, CREA, NOTIFICA).\n"
        "• Doble rombo: Relaciones identificadoras que vinculan entidades débiles a su entidad propietaria.\n"
        "• Elipse simple: Atributos descriptivos de la entidad.\n"
        "• Elipse con texto subrayado: Atributos clave primaria / discriminador.\n"
        "• Elipse discontinua: Atributos derivados o calculados dinámicamente (ej. dias_activo).\n"
        "• Línea doble: Participación total (la entidad débil o subordinada requiere forzosamente la existencia de la entidad padre).\n"
        "• Cardinalidad (1 : N / 1 : 1): Grado de correspondencia binaria entre entidades.",
        title="CONVENCIONES FORMALES DE PETER CHEN"
    )

    doc.add_page_break()

    # ------------------ SECCIÓN 3: DICCIONARIO DE DATOS ------------------
    h3 = doc.add_heading("3. Diccionario de Datos Exhaustivo", level=1)
    h3.style.font.color.rgb = RGBColor(15, 23, 42)
    h3.paragraph_format.space_before = Pt(15)
    h3.paragraph_format.space_after = Pt(10)

    doc.add_paragraph(
        "A continuación se presenta el desglose técnico y funcional de cada una de las 15 tablas de la base de datos, "
        "indicando el nombre físico de la columna, tipo de dato en MySQL, claves (PK, FK, Únicas), si acepta valores nulos "
        "y la regla o descripción de negocio asociada."
    )

    # Detailed Dictionary Data for all 15 tables
    tables_dict = [
        {
            "name": "users (accounts.CustomUser)",
            "table": "users",
            "desc": "Tabla central de usuarios del sistema con autenticación por correo electrónico y control de roles.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único secuencial del usuario."),
                ("name", "VARCHAR(255)", "-", "No", "Nombre completo del usuario."),
                ("username", "VARCHAR(255)", "UQ", "No", "Nombre de usuario para inicio de sesión alternativo."),
                ("email", "VARCHAR(254)", "UQ", "No", "Correo electrónico institucional y credencial principal."),
                ("password", "VARCHAR(128)", "-", "No", "Hash seguro de contraseña (PBKDF2 SHA256)."),
                ("role", "VARCHAR(50)", "-", "No", "Rol: admin, proyectistas, cotizadores, tecnicos, soporte_tecnico, cliente."),
                ("photo", "VARCHAR(255)", "-", "Sí", "Ruta de la fotografía de perfil del usuario."),
                ("is_active", "BOOLEAN", "-", "No", "Estado activo para permitir acceso a la plataforma (default True)."),
                ("is_staff", "BOOLEAN", "-", "No", "Bandera de acceso al panel administrativo de Django."),
                ("is_superuser", "BOOLEAN", "-", "No", "Bandera de superusuario con todos los permisos."),
                ("last_login", "DATETIME", "-", "Sí", "Fecha y hora del último inicio de sesión exitoso."),
                ("created_at", "DATETIME", "-", "No", "Marca de tiempo de registro del usuario."),
                ("updated_at", "DATETIME", "-", "No", "Marca de tiempo de última actualización del perfil."),
            ]
        },
        {
            "name": "clientes (dashboard.Cliente)",
            "table": "clientes",
            "desc": "Catálogo general de clientes comerciales e industriales que reciben servicios o levantamientos.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único del cliente."),
                ("nombre", "VARCHAR(255)", "IX", "No", "Razón social o nombre comercial del cliente (indexado)."),
                ("direccion", "TEXT", "-", "Sí", "Dirección física de las instalaciones o sucursal."),
                ("telefono", "VARCHAR(255)", "-", "Sí", "Teléfono de contacto de la empresa."),
                ("contacto", "VARCHAR(255)", "-", "Sí", "Nombre del contacto o representante de la empresa."),
                ("ciudad", "VARCHAR(255)", "-", "Sí", "Ciudad o municipio donde se ubica."),
                ("created_at", "DATETIME", "-", "No", "Fecha de creación del registro."),
                ("updated_at", "DATETIME", "-", "No", "Fecha de última modificación."),
            ]
        },
        {
            "name": "vehicles (dashboard.Vehicle)",
            "table": "vehicles",
            "desc": "Parque vehicular de la empresa utilizado por los técnicos para traslados y ejecución de reportes.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la unidad vehicular."),
                ("nombre", "VARCHAR(255)", "-", "No", "Identificador o modelo de la unidad (ej. Camioneta NP300 01)."),
                ("placas", "VARCHAR(255)", "-", "Sí", "Número de placas oficiales del vehículo."),
                ("created_at", "DATETIME", "-", "No", "Fecha de alta del vehículo."),
                ("updated_at", "DATETIME", "-", "No", "Fecha de última modificación."),
            ]
        },
        {
            "name": "guias_tecnicas (dashboard.GuiaTecnica)",
            "table": "guias_tecnicas",
            "desc": "Catálogo de guías, procedimientos y checklists técnicos de apoyo al personal en campo.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la guía."),
                ("key", "VARCHAR(90)", "UQ", "No", "Slug clave identificadora única en URLs y templates."),
                ("nombre", "VARCHAR(255)", "UQ", "No", "Título o nombre descriptivo del procedimiento técnico."),
                ("icon", "VARCHAR(50)", "-", "No", "Clase de icono representativo (FontAwesome / Feather)."),
                ("keywords", "TEXT", "-", "Sí", "Palabras clave separadas por comas para búsqueda rápida."),
                ("is_active", "BOOLEAN", "-", "No", "Indica si la guía está disponible para consulta."),
                ("created_by_id", "BIGINT", "FK", "Sí", "Usuario creador de la guía (users.id)."),
                ("created_at", "DATETIME", "-", "No", "Fecha de creación."),
                ("updated_at", "DATETIME", "-", "No", "Fecha de actualización."),
            ]
        },
        {
            "name": "site_surveys (dashboard.SiteSurvey)",
            "table": "site_surveys",
            "desc": "Entidad principal de levantamientos en campo con especificaciones, requerimientos y flujo de aprobación.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único del levantamiento técnico."),
                ("titulo_proyecto", "VARCHAR(255)", "-", "Sí", "Nombre del proyecto o levantamiento."),
                ("fecha", "DATE", "-", "Sí", "Fecha programada o realizada del levantamiento."),
                ("hora_inicio / fin", "TIME", "-", "Sí", "Horario de inicio y conclusión en sitio."),
                ("cliente_nombre", "VARCHAR(255)", "-", "Sí", "Nombre textual del cliente ingresado en campo."),
                ("cliente_ref_id", "BIGINT", "FK", "Sí", "Referencia al cliente registrado en catálogo (clientes.id)."),
                ("proyectista", "VARCHAR(255)", "-", "Sí", "Nombre del proyectista asignado o responsable."),
                ("tecnico_nombre", "VARCHAR(255)", "-", "Sí", "Nombre del técnico líder del levantamiento."),
                ("cotizador_nombre", "VARCHAR(255)", "-", "Sí", "Nombre del cotizador asignado para costeo."),
                ("asistentes_levantamiento", "TEXT", "-", "Sí", "Personal de apoyo participante en el levantamiento."),
                ("descripcion", "TEXT", "-", "Sí", "Descripción detallada del alcance y necesidades detectadas."),
                ("materiales_sugeridos", "TEXT", "-", "Sí", "Lista preliminar de materiales levantada por técnicos."),
                ("materiales_hoja_path", "VARCHAR(255)", "-", "Sí", "Ruta de archivo digitalizado de la hoja de campo."),
                ("soporte_materiales_status", "VARCHAR(50)", "-", "No", "Status: pendiente, revision, cambios, validado."),
                ("soporte_mat_changed_by_id", "BIGINT", "FK", "Sí", "Usuario de soporte técnico que validó materiales."),
                ("status", "VARCHAR(50)", "-", "No", "Status: borrador, revision, rechazado, validado, apto."),
                ("status_changed_by_id", "BIGINT", "FK", "Sí", "Usuario que autorizó o cambió el estado principal."),
                ("lat / lng", "DECIMAL(10,7)", "-", "Sí", "Geolocalización GPS capturada en sitio."),
                ("nas_sync_status", "VARCHAR(50)", "-", "No", "Sincronización con NAS: disabled, pending, synced, error."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Marcas de tiempo de auditoría."),
            ]
        },
        {
            "name": "site_survey_photos (dashboard.SiteSurveyPhoto)",
            "table": "site_survey_photos",
            "desc": "Evidencia fotográfica capturada durante el levantamiento técnico, con categorización y filtros.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la fotografía."),
                ("site_survey_id", "BIGINT", "FK", "No", "Levantamiento al que pertenece (site_surveys.id - CASCADE)."),
                ("path", "VARCHAR(255)", "-", "No", "Ruta física o URL del archivo de imagen."),
                ("categoria", "VARCHAR(255)", "-", "Sí", "Categoría: fachada, cuarto_comunicaciones, trayectoria, etc."),
                ("descripcion", "TEXT", "-", "Sí", "Nota explicativa técnica de la imagen."),
                ("incluir_documento", "BOOLEAN", "-", "No", "Indica si se incluye en el reporte PDF oficial."),
                ("descartada", "BOOLEAN", "-", "No", "Marca de descarte visual sin eliminar el archivo."),
                ("user_id", "BIGINT", "FK", "Sí", "Usuario que subió la fotografía (users.id)."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Fechas de auditoría."),
            ]
        },
        {
            "name": "site_survey_diagrams (dashboard.SiteSurveyDiagram)",
            "table": "site_survey_diagrams",
            "desc": "Planos arquitectónicos, diagramas unifilares o croquis de red asociados al levantamiento.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único del plano/diagrama."),
                ("site_survey_id", "BIGINT", "FK", "No", "Levantamiento asociado (site_surveys.id - CASCADE)."),
                ("origen", "VARCHAR(20)", "-", "No", "Origen del diagrama: 'gds' (interno) o 'cliente'."),
                ("path", "VARCHAR(255)", "-", "No", "Ruta en disco del archivo del plano/diagrama."),
                ("original_name", "VARCHAR(255)", "-", "Sí", "Nombre original del archivo cargado."),
                ("descripcion", "TEXT", "-", "Sí", "Notas del plano o especificaciones de trayectorias."),
                ("user_id", "BIGINT", "FK", "Sí", "Usuario que subió el plano (users.id)."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Fechas de creación y actualización."),
            ]
        },
        {
            "name": "site_survey_activities (dashboard.SiteSurveyActivity)",
            "table": "site_survey_activities",
            "desc": "Bitácora cronológica inmutable de cambios y actividades realizadas sobre el levantamiento.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único del evento."),
                ("site_survey_id", "BIGINT", "FK", "No", "Levantamiento auditado (site_surveys.id - CASCADE)."),
                ("user_id", "BIGINT", "FK", "Sí", "Usuario autor de la acción (users.id - SET_NULL)."),
                ("event", "VARCHAR(50)", "-", "No", "Tipo de evento: 'created', 'updated', 'status_change', etc."),
                ("field", "VARCHAR(100)", "-", "Sí", "Campo específico modificado."),
                ("created_at", "DATETIME", "-", "No", "Marca temporal exacta del evento auditado."),
            ]
        },
        {
            "name": "cotizaciones (dashboard.Cotizacion)",
            "table": "cotizaciones",
            "desc": "Propuestas económicas de proyectos basados en Site Surveys con flujo de aprobación en dos niveles.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la cotización."),
                ("site_survey_id", "BIGINT", "FK", "No", "Levantamiento que sustenta la cotización (site_surveys.id)."),
                ("user_id", "BIGINT", "FK", "No", "Cotizador que elaboró y subió la propuesta (users.id)."),
                ("monto", "DECIMAL(15,2)", "-", "Sí", "Importe total monetario de la cotización antes/después de IVA."),
                ("comentarios", "TEXT", "-", "Sí", "Condiciones comerciales, vigencia y observaciones."),
                ("archivo_path / nombre", "VARCHAR(255)", "-", "No", "Ruta y nombre original del documento cotización (PDF/Excel)."),
                ("status", "VARCHAR(50)", "-", "No", "Status: pendiente, rechazada_proy, validada_proy, rechazada_admin, validada_admin."),
                ("obs_proyectista / admin", "TEXT", "-", "Sí", "Notas de revisión técnica del proyectista y del administrador."),
                ("status_changed_by_id", "BIGINT", "FK", "Sí", "Último usuario que alteró el estatus de la cotización."),
                ("proyectista_reviewed_by_id", "BIGINT", "FK", "Sí", "Proyectista que revisó la cotización técnica."),
                ("admin_reviewed_by_id", "BIGINT", "FK", "Sí", "Administrador que aprobó definitivamente la cotización."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Marcas de tiempo de control."),
            ]
        },
        {
            "name": "reports (dashboard.Report)",
            "table": "reports",
            "desc": "Reporte de servicio en campo que documenta la ejecución técnica, diagnósticos y soluciones.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único del reporte de servicio."),
                ("fecha / horarios", "DATE / TIME", "-", "Sí", "Fecha y tiempos de ejecución del servicio."),
                ("cliente / direccion / tel", "VARCHAR / TEXT", "-", "Sí", "Datos del cliente y ubicación donde se ejecutó."),
                ("ciudad", "VARCHAR(255)", "-", "Sí", "Ciudad donde se ejecutó la orden de trabajo."),
                ("tecnicos", "TEXT", "-", "Sí", "Nombres de los técnicos asignados a la cuadrilla."),
                ("proyectista / cotizado_por", "TEXT", "-", "Sí", "Referencias a personal técnico/comercial involucrado."),
                ("tipo_servicio", "VARCHAR(255)", "-", "Sí", "Tipo de trabajo: correctivo, preventivo, instalación, etc."),
                ("cotizacion_numero", "VARCHAR(255)", "-", "Sí", "Número de cotización u orden de compra asociada."),
                ("falla_comun / solucion", "VARCHAR / TEXT", "-", "Sí", "Diagnóstico del problema y descripción de la solución aplicada."),
                ("materiales_extras", "TEXT", "-", "Sí", "Materiales imprevistos consumidos en sitio."),
                ("site_survey_id", "BIGINT", "FK", "Sí", "Levantamiento de origen si el servicio nació de un survey."),
                ("vehicle_id", "BIGINT", "FK", "Sí", "Vehículo asignado para el traslado (vehicles.id)."),
                ("created_by_id", "BIGINT", "FK", "Sí", "Usuario creador del reporte (users.id)."),
                ("lat / lng / forma_pago", "DECIMAL / VARCHAR", "-", "Sí", "Coordenadas GPS y condiciones de pago."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Marcas de tiempo de creación y modificación."),
            ]
        },
        {
            "name": "report_photos (dashboard.ReportPhoto)",
            "table": "report_photos",
            "desc": "Evidencia fotográfica del servicio ejecutado (antes, durante y después del trabajo).",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la fotografía del reporte."),
                ("report_id", "BIGINT", "FK", "No", "Reporte de servicio padre (reports.id - CASCADE)."),
                ("user_id", "BIGINT", "FK", "Sí", "Usuario que tomó o subió la fotografía."),
                ("path", "VARCHAR(255)", "-", "No", "Ruta de almacenamiento de la imagen."),
                ("descripcion", "TEXT", "-", "Sí", "Pie de foto o aclaración del trabajo realizado."),
                ("incluir_documento", "BOOLEAN", "-", "No", "Bandera de inclusión en el PDF del reporte."),
                ("descartada", "BOOLEAN", "-", "No", "Bandera de descarte."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Fechas de auditoría."),
            ]
        },
        {
            "name": "report_materials (dashboard.ReportMaterial)",
            "table": "report_materials",
            "desc": "Insumos y materiales instalados o utilizados efectivamente durante el servicio en sitio.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único del ítem de material."),
                ("report_id", "BIGINT", "FK", "No", "Reporte de servicio asociado (reports.id - CASCADE)."),
                ("user_id", "BIGINT", "FK", "Sí", "Técnico o usuario que registró el insumo."),
                ("nombre", "VARCHAR(255)", "-", "No", "Nombre o descripción del material consumido."),
                ("cantidad", "INTEGER", "-", "No", "Cantidad de unidades utilizadas."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Fechas de registro."),
            ]
        },
        {
            "name": "reporte_visitas (dashboard.ReporteVisita)",
            "table": "reporte_visitas",
            "desc": "Bitácora de visitas para trabajos que requieren múltiples jornadas o turnos de trabajo.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la jornada/visita."),
                ("reporte_id", "BIGINT", "FK", "No", "Reporte de servicio correspondiente (reports.id - CASCADE)."),
                ("fecha", "DATE", "-", "No", "Fecha específica en que se realizó la visita."),
                ("hora_inicio / fin", "TIME", "-", "No", "Horas de inicio y término de la jornada."),
                ("personal", "TEXT", "-", "Sí", "Técnicos que acudieron en esa jornada específica."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Marcas temporales de registro."),
            ]
        },
        {
            "name": "report_technical_memories (dashboard.ReportTechnicalMemory)",
            "table": "report_technical_memories",
            "desc": "Memoria Técnica de ingeniería detallada asociada en relación 1 a 1 exclusiva con el reporte.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la memoria técnica."),
                ("report_id", "BIGINT", "FK/UQ", "No", "Reporte de servicio padre en relación OneToOne (reports.id - CASCADE)."),
                ("service_categories", "JSON", "-", "No", "Array JSON con las categorías de ingeniería cubiertas."),
                ("project_name / client_context", "VARCHAR / TEXT", "-", "Sí", "Nombre del proyecto y antecedentes técnicos del cliente."),
                ("objective / audience / limit", "TEXT", "-", "Sí", "Objetivo de ingeniería, audiencia destinataria y alcances."),
                ("solution_overview / arch", "TEXT", "-", "Sí", "Resumen de solución, topología y arquitectura implementada."),
                ("physical_conn / technologies", "TEXT", "-", "Sí", "Diagrama de cableado físico, protocolos y tecnologías."),
                ("network_services / security", "TEXT", "-", "Sí", "Servicios de red (DHCP, VLANs) y notas de ciberseguridad."),
                ("equipment_inventory / creds", "TEXT", "-", "Sí", "Inventario de equipos instalados y notas seguras de credenciales."),
                ("technical_tables", "JSON", "-", "No", "Estructura JSON con matrices técnicas y tablas tabulares."),
                ("image_placements", "JSON", "-", "No", "Configuración JSON de mapeo de fotografías en secciones."),
                ("content_blocks", "JSON", "-", "No", "Bloques dinámicos estructurados del documento técnico."),
                ("annexes", "TEXT", "-", "Sí", "Anexos y documentación complementaria."),
                ("prepared_by / reviewed_by", "VARCHAR(255)", "-", "Sí", "Ingeniero responsable de elaboración y de revisión."),
                ("created_at / updated_at", "DATETIME", "-", "No", "Fechas de creación y última edición."),
            ]
        },
        {
            "name": "notifications (dashboard.Notification)",
            "table": "notifications",
            "desc": "Sistema de notificaciones y alertas push/web dirigidas a usuarios según su rol e hitos de proyecto.",
            "cols": [
                ("id", "BIGINT AUTO", "PK", "No", "Identificador único de la notificación."),
                ("recipient_id", "BIGINT", "FK", "No", "Usuario destinatario de la alerta (users.id - CASCADE)."),
                ("actor_id", "BIGINT", "FK", "Sí", "Usuario que originó la acción/alerta (users.id - SET_NULL)."),
                ("title", "VARCHAR(180)", "-", "No", "Título conciso de la notificación."),
                ("body", "TEXT", "-", "No", "Cuerpo informativo de la notificación."),
                ("link_url", "VARCHAR(255)", "-", "No", "URL relativa de redirección al dar clic en la alerta."),
                ("level", "VARCHAR(20)", "-", "No", "Nivel de severidad: info, success, warning, danger."),
                ("category", "VARCHAR(80)", "-", "No", "Categoría funcional (ej. survey, quote, system)."),
                ("target_type / target_id", "VARCHAR(80) / INT", "-", "Sí", "Tipo y ID de la entidad relacionada polimórfica."),
                ("read_at", "DATETIME", "-", "Sí", "Fecha y hora en que el usuario marcó la alerta como leída."),
                ("created_at", "DATETIME", "-", "No", "Fecha y hora de emisión de la notificación."),
            ]
        },
    ]

    col_widths = [Inches(1.8), Inches(1.2), Inches(0.6), Inches(0.5), Inches(2.4)]
    header_titles = ["Campo", "Tipo SQL", "Clave", "Nulo", "Descripción / Regla de Negocio"]

    for t_idx, t in enumerate(tables_dict, 1):
        doc.add_heading(f"3.{t_idx} Tabla: {t['name']}", level=2)
        doc.add_paragraph(f"Nombre físico en BD: {t['table']} • {t['desc']}")

        tbl = doc.add_table(rows=len(t['cols']) + 1, cols=5)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False

        # Header Row
        header_row = tbl.rows[0]
        for c_idx, title in enumerate(header_titles):
            header_row.cells[c_idx].paragraphs[0].add_run(title)
        format_row(header_row, col_widths, bg_color="0F172A", bold=True, font_size=8.5, text_color=RGBColor(255,255,255))

        # Data Rows
        for r_idx, col_data in enumerate(t['cols'], 1):
            row = tbl.rows[r_idx]
            for c_idx, val in enumerate(col_data):
                p = row.cells[c_idx].paragraphs[0]
                run = p.add_run(val)
                if c_idx == 0:
                    run.bold = True
                if c_idx == 2 and val in ('PK', 'FK', 'UQ', 'IX'):
                    run.bold = True
            format_row(row, col_widths, bg_color="F8FAFC" if r_idx % 2 == 1 else "FFFFFF", font_size=8.5)

        set_table_borders(tbl, color="CBD5E1")
        doc.add_paragraph() # Spacing

    doc.add_page_break()

    # ------------------ SECCIÓN 4: MATRIZ DE RELACIONES ------------------
    h4 = doc.add_heading("4. Matriz de Relaciones, Cardinalidades e Integridad", level=1)
    h4.style.font.color.rgb = RGBColor(15, 23, 42)
    h4.paragraph_format.space_before = Pt(15)
    h4.paragraph_format.space_after = Pt(10)

    doc.add_paragraph(
        "La siguiente matriz resume la totalidad de las relaciones foráneas, su cardinalidad, la clave externa "
        "asociada, la política de integridad referencial (ON DELETE) y su implicación en la operación del sistema:"
    )

    rel_matrix_data = [
        ("clientes", "site_surveys", "1 : N", "cliente_ref_id", "SET_NULL", "Un cliente puede registrar múltiples levantamientos; si el cliente se da de baja, el survey permanece como histórico."),
        ("site_surveys", "site_survey_photos", "1 : N", "site_survey_id", "CASCADE", "Las fotos pertenecen de forma estricta a un levantamiento; si este se elimina, se borran sus fotos asociadas."),
        ("site_surveys", "site_survey_diagrams", "1 : N", "site_survey_id", "CASCADE", "Planos arquitectónicos vinculados en cascada al levantamiento."),
        ("site_surveys", "site_survey_activities", "1 : N", "site_survey_id", "CASCADE", "Bitácora cronológica de eventos de auditoría vinculada en cascada."),
        ("site_surveys", "cotizaciones", "1 : N", "site_survey_id", "CASCADE", "Un levantamiento puede tener varias versiones o propuestas de cotización comercial."),
        ("site_surveys", "reports", "1 : N", "site_survey_id", "SET_NULL", "Un reporte de servicio puede nacer de un Site Survey previo validado."),
        ("reports", "report_photos", "1 : N", "report_id", "CASCADE", "Fotografías de evidencia técnica eliminadas en cascada con el reporte."),
        ("reports", "report_materials", "1 : N", "report_id", "CASCADE", "Detalle de insumos consumidos en cascada con el reporte."),
        ("reports", "reporte_visitas", "1 : N", "reporte_id", "CASCADE", "Control de jornadas y visitas técnicas eliminadas en cascada."),
        ("reports", "report_technical_memories", "1 : 1", "report_id", "CASCADE (UQ)", "Relación uno a uno estricta: cada reporte puede tener exactamente una memoria técnica de ingeniería."),
        ("vehicles", "reports", "1 : N", "vehicle_id", "SET_NULL", "Un vehículo de la flota puede asignarse a múltiples reportes de servicio."),
        ("users", "site_surveys", "1 : N", "status_changed_by_id", "SET_NULL", "Auditoría del usuario responsable del cambio de estado del levantamiento."),
        ("users", "site_surveys", "1 : N", "soporte_mat_changed_by_id", "SET_NULL", "Auditoría del técnico de soporte que validó la lista de materiales."),
        ("users", "cotizaciones", "1 : N", "user_id", "CASCADE", "Usuario cotizador creador de la propuesta comercial."),
        ("users", "cotizaciones", "1 : N", "proyectista_reviewed_by_id", "SET_NULL", "Proyectista que revisó y aprobó/rechazó la propuesta."),
        ("users", "cotizaciones", "1 : N", "admin_reviewed_by_id", "SET_NULL", "Administrador general que aprobó en fase final la cotización."),
        ("users", "reports", "1 : N", "created_by_id", "SET_NULL", "Técnico o supervisor creador del reporte de servicio."),
        ("users", "guias_tecnicas", "1 : N", "created_by_id", "SET_NULL", "Usuario autor de la guía técnica procedimental."),
        ("users", "notifications", "1 : N", "recipient_id", "CASCADE", "Notificaciones dirigidas al usuario eliminadas si la cuenta es suprimida."),
        ("users", "notifications", "1 : N", "actor_id", "SET_NULL", "Usuario autor o generador de la notificación."),
    ]

    rel_widths = [Inches(1.2), Inches(1.3), Inches(0.6), Inches(1.3), Inches(0.9), Inches(1.2)]
    rel_tbl = doc.add_table(rows=len(rel_matrix_data) + 1, cols=6)
    rel_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    rel_tbl.autofit = False

    r_hdr = rel_tbl.rows[0]
    r_hdr_titles = ["Tabla Origen", "Tabla Destino", "Card.", "Llave Foránea", "On Delete", "Propósito en el Negocio"]
    for c_idx, title in enumerate(r_hdr_titles):
        r_hdr.cells[c_idx].paragraphs[0].add_run(title)
    format_row(r_hdr, rel_widths, bg_color="0F172A", bold=True, font_size=8, text_color=RGBColor(255,255,255))

    for r_idx, row_data in enumerate(rel_matrix_data, 1):
        row = rel_tbl.rows[r_idx]
        for c_idx, val in enumerate(row_data):
            p = row.cells[c_idx].paragraphs[0]
            run = p.add_run(val)
            if c_idx in (0, 1):
                run.bold = True
            if c_idx == 2:
                run.bold = True
        format_row(row, rel_widths, bg_color="F8FAFC" if r_idx % 2 == 1 else "FFFFFF", font_size=8)
    set_table_borders(rel_tbl, color="CBD5E1")

    doc.add_page_break()

    # ------------------ SECCIÓN 5: FLUJO DE ESTADOS ------------------
    h5 = doc.add_heading("5. Reglas de Negocio y Ciclo de Vida de Entidades Clave", level=1)
    h5.style.font.color.rgb = RGBColor(15, 23, 42)
    h5.paragraph_format.space_before = Pt(15)
    h5.paragraph_format.space_after = Pt(10)

    doc.add_heading("5.1 Ciclo de Vida del Levantamiento Técnico (SiteSurvey)", level=2)
    doc.add_paragraph(
        "El modelo SiteSurvey cuenta con una máquina de estados estricta que regula la transición de permisos y visibilidad:"
    )
    survey_states = [
        ("Borrador (borrador):", "Fase inicial de captura en campo por el técnico. Es editable en su totalidad."),
        ("En Revisión (revision):", "El levantamiento es enviado al proyectista para validación técnica de dimensiones y requerimientos."),
        ("Cambios Solicitados (rechazado):", "El proyectista o soporte solicita correcciones en la información o materiales. Vuelve a ser editable."),
        ("Validado (validado):", "El proyecto cumple con los criterios técnicos y cuenta con el aval de ingeniería."),
        ("Apto para Cotizar (apto):", "Hito comercial que habilita automáticamente al departamento de Cotizaciones para costear el proyecto. Se activan las métricas SLA de días pendientes con semáforo verde, amarillo y rojo."),
    ]
    for st_title, st_desc in survey_states:
        p_s = doc.add_paragraph(style='List Bullet')
        p_s.add_run(st_title + " ").bold = True
        p_s.add_run(st_desc)

    doc.add_heading("5.2 Validación Técnica de Materiales por Soporte", level=2)
    doc.add_paragraph(
        "Paralelamente al estado principal, si el levantamiento incluye materiales sugeridos, se ejecuta el subflujo "
        "soporte_materiales_status: 'pendiente' -> 'revision' -> 'cambios' -> 'validado'. Esto previene que se coticen "
        "materiales inviables o descatalogados."
    )

    doc.add_heading("5.3 Flujo Jerárquico de Cotizaciones", level=2)
    doc.add_paragraph(
        "Toda propuesta económica registrada en el modelo Cotizacion debe superar dos filtros obligatorios:"
    )
    quote_states = [
        ("1. Fase de Proyectista:", "El proyectista revisa que la cotización respete las especificaciones técnicas del levantamiento. Puede pasar a 'Aceptada por Proyectista' (validada_proyectista) o 'Rechazada por Proyectista' (rechazada_proyectista)."),
        ("2. Fase de Dirección / Admin:", "Una vez aprobada por el proyectista, la cotización pasa a revisión financiera de la administración. Solo el Administrador puede emitir la 'Aprobada Final' (validada_admin), lo que autoriza el inicio del servicio."),
    ]
    for q_title, q_desc in quote_states:
        p_q = doc.add_paragraph(style='List Bullet')
        p_q.add_run(q_title + " ").bold = True
        p_q.add_run(q_desc)

    doc.add_heading("5.4 Ejecución de Reportes y Generación de Memorias Técnicas", level=2)
    doc.add_paragraph(
        "Cuando el servicio es ejecutado en campo, se registra el modelo Report, capturando la evidencia gráfica en "
        "ReportPhoto y los materiales en ReportMaterial. Finalmente, para clientes corporativos se genera la "
        "ReportTechnicalMemory (1:1), la cual compila diagramas de red, tablas de direccionamiento IP, "
        "inventario de activos y topologías en un formato ejecutivo de entrega final."
    )

    # ------------------ SECCIÓN 6: CONCLUSIONES ------------------
    h6 = doc.add_heading("6. Conclusiones y Consideraciones Técnicas", level=1)
    h6.style.font.color.rgb = RGBColor(15, 23, 42)
    h6.paragraph_format.space_before = Pt(15)
    h6.paragraph_format.space_after = Pt(10)

    doc.add_paragraph(
        "El diseño relacional implementado en el sistema GDS combina robustez técnica con flexibilidad operativa. "
        "El desacoplamiento entre levantamientos, cotizaciones y reportes de servicio permite trazabilidad total "
        "sin bloquear el trabajo de las distintas cuadrillas técnicas ni del área comercial."
    )

    add_callout(
        doc,
        "Recomendación para Producción: Mantener índices activos sobre los campos 'role', 'status', 'created_at', "
        "'cliente_ref_id' y 'site_survey_id' para garantizar tiempos de respuesta sub-segundo en tableros de control con miles de registros.",
        title="BUENAS PRÁCTICAS DE MANTENIMIENTO"
    )

    output_word = r"c:\xampp\htdocs\GDS.py\Diagrama_Entidad_Relacion_GDS.docx"
    doc.save(output_word)
    print(f"Word document saved to {output_word}")

    # Also save a copy as diagrama_entidad_relacion.docx if not locked
    output_word_alt = r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion.docx"
    try:
        doc.save(output_word_alt)
        print(f"Word copy saved to {output_word_alt}")
    except PermissionError:
        print(f"Nota: {output_word_alt} está abierto en Word por el usuario. El archivo principal Diagrama_Entidad_Relacion_GDS.docx se actualizó correctamente.")

if __name__ == '__main__':
    create_er_word_document()
