from pathlib import Path
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn


ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'Documentacion_Scripts_Base_Datos_GDS.docx'
MIGRATION_DIRS = [ROOT / 'accounts' / 'migrations', ROOT / 'dashboard' / 'migrations']

DESCRIPTIONS = {
    'accounts/0001_initial.py': 'Creación inicial del usuario personalizado y sus campos de autenticación.',
    'accounts/0002_alter_customuser_role.py': 'Ajuste de las opciones de roles de usuario.',
    'accounts/0003_alter_customuser_role.py': 'Actualización posterior del catálogo de roles.',
    'dashboard/0001_initial.py': 'Creación inicial de Site Surveys, reportes, cotizaciones, evidencias y catálogos operativos.',
    'dashboard/0002_sitesurveyactivity.py': 'Registro de actividad e historial de cambios en Site Surveys.',
    'dashboard/0003_notification.py': 'Sistema de notificaciones para usuarios y flujo operativo.',
    'dashboard/0004_reporttechnicalmemory.py': 'Memoria técnica asociada a reportes de servicio.',
    'dashboard/0005_reporttechnicalmemory_image_placements.py': 'Posiciones y configuración de imágenes en la memoria técnica.',
    'dashboard/0006_reporttechnicalmemory_content_blocks.py': 'Bloques de contenido editables para la memoria técnica.',
    'dashboard/0007_sitesurvey_cotizador_nombre.py': 'Asignación del cotizador responsable de un Site Survey.',
    'dashboard/0008_sitesurvey_soporte_materiales_changed_by_and_more.py': 'Estado, observaciones y responsable de validación técnica de materiales.',
    'dashboard/0009_report_direccion_validation.py': 'Estados y responsable de validación de la dirección en reportes de servicio.',
    'dashboard/0010_sitesurvey_nas_backup.py': 'Campos de seguimiento para el respaldo de carpetas de Site Surveys en NAS.',
    'dashboard/0011_report_site_survey.py': 'Relación entre reportes técnicos y Site Surveys.',
    'dashboard/0012_sitesurvey_asistentes_levantamiento.py': 'Registro de colaboradores o personal que participa en el levantamiento.',
    'dashboard/0013_sitesurvey_materiales_hoja.py': 'Almacenamiento de la hoja de materiales proporcionada por el técnico.',
    'dashboard/0014_cliente_sitesurvey_cliente_ref.py': 'Cartera de clientes y relación del cliente con cada Site Survey.',
    'dashboard/0015_guiatecnica.py': 'Catálogo de guías técnicas para el asistente de levantamiento.',
    'dashboard/0016_guiatecnica_labels.py': 'Etiquetas, nombres y metadatos adicionales de guías técnicas.',
    'dashboard/0017_sitesurvey_personal_ejecucion.py': 'Personal asignado a la ejecución del servicio.',
    'dashboard/0018_sitesurveyphoto_document_status.py': 'Clasificación de fotografías para documento, respaldo o descarte.',
    'dashboard/0019_sitesurveydiagram.py': 'Planos y diagramas de GDS o del cliente.',
    'dashboard/0020_cotizacion_validation_audit.py': 'Auditoría de validaciones de cotizaciones, incluyendo quién validó y cuándo.',
    'dashboard/0021_report_created_by.py': 'Usuario que creó cada reporte técnico.',
    'dashboard/0022_reportevisita_personal.py': 'Personal seleccionado por cada visita del servicio.',
    'dashboard/0023_report_client_contact_fields.py': 'Campos de teléfono, contacto y ciudad para homologar datos del cliente.',
    'dashboard/0024_reportphoto_document_status.py': 'Clasificación documental de fotografías en reportes técnicos.',
    'dashboard/0025_remove_report_direccion_notas_and_more.py': 'Ajustes posteriores al modelo de validación de direcciones.',
    'dashboard/0026_sitesurvey_opcion_sitesurvey_parent_survey.py': 'Opciones adicionales de Site Survey y relación con un levantamiento principal.',
    'dashboard/0027_cotizacion_is_authorized.py': 'Control de autorización para cotizaciones dentro del flujo operativo.',
}


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn('w:shd'))
    if shd is None:
        shd = OxmlElement('w:shd')
        tc_pr.append(shd)
    shd.set(qn('w:fill'), fill)


def set_cell_margins(cell, top=100, start=120, bottom=100, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in('w:tcMar')
    if tc_mar is None:
        tc_mar = OxmlElement('w:tcMar')
        tc_pr.append(tc_mar)
    for m, v in [('top', top), ('start', start), ('bottom', bottom), ('end', end)]:
        node = tc_mar.find(qn(f'w:{m}'))
        if node is None:
            node = OxmlElement(f'w:{m}')
            tc_mar.append(node)
        node.set(qn('w:w'), str(v))
        node.set(qn('w:type'), 'dxa')


def set_cell_borders(table, color='D9D9D9', size='6'):
    tbl = table._tbl
    tbl_pr = tbl.tblPr
    borders = tbl_pr.first_child_found_in('w:tblBorders')
    if borders is None:
        borders = OxmlElement('w:tblBorders')
        tbl_pr.append(borders)
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        tag = f'w:{edge}'
        element = borders.find(qn(tag))
        if element is None:
            element = OxmlElement(tag)
            borders.append(element)
        element.set(qn('w:val'), 'single')
        element.set(qn('w:sz'), size)
        element.set(qn('w:space'), '0')
        element.set(qn('w:color'), color)


def set_run_font(run, name='Aptos', size=None, color='000000', bold=None):
    run.font.name = name
    run._element.get_or_add_rPr().rFonts.set(qn('w:ascii'), name)
    run._element.get_or_add_rPr().rFonts.set(qn('w:hAnsi'), name)
    if size:
        run.font.size = Pt(size)
    run.font.color.rgb = RGBColor.from_string(color)
    if bold is not None:
        run.bold = bold


def add_code_block(doc, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.left_indent = Inches(0.18)
    p.paragraph_format.right_indent = Inches(0.18)
    p.paragraph_format.keep_together = True
    for index, line in enumerate(text.splitlines()):
        if index:
            p.add_run().add_break()
        r = p.add_run(line)
        set_run_font(r, name='Consolas', size=7.2, color='202020')
    pPr = p._p.get_or_add_pPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:fill'), 'F3F5F7')
    pPr.append(shd)
    return p


def add_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run('GDS Sistema Integral | Documentación de base de datos')
    set_run_font(r, size=8, color='666666')


def main():
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.7)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.75)
    section.right_margin = Inches(0.75)
    add_footer(section)

    styles = doc.styles
    styles['Normal'].font.name = 'Aptos'
    styles['Normal']._element.rPr.rFonts.set(qn('w:ascii'), 'Aptos')
    styles['Normal']._element.rPr.rFonts.set(qn('w:hAnsi'), 'Aptos')
    styles['Normal'].font.size = Pt(10)
    for style_name in ['Title', 'Heading 1', 'Heading 2', 'Heading 3']:
        styles[style_name].font.name = 'Aptos Display'
        styles[style_name]._element.rPr.rFonts.set(qn('w:ascii'), 'Aptos Display')
        styles[style_name]._element.rPr.rFonts.set(qn('w:hAnsi'), 'Aptos Display')
        styles[style_name].font.color.rgb = RGBColor(0, 0, 0)
    styles['Title'].font.size = Pt(25)
    styles['Heading 1'].font.size = Pt(17)
    styles['Heading 2'].font.size = Pt(13)

    title = doc.add_paragraph(style='Title')
    title.alignment = WD_ALIGN_PARAGRAPH.LEFT
    title.add_run('Scripts de Base de Datos GDS')
    p = doc.add_paragraph()
    r = p.add_run('Migraciones Django documentadas de los cambios funcionales del sistema')
    set_run_font(r, size=13, color='40566F', bold=True)
    p.paragraph_format.space_after = Pt(16)

    doc.add_paragraph(
        'Este documento reúne las migraciones de base de datos disponibles en el proyecto GDS. '
        'Incluye los cambios relacionados con Site Surveys, cartera de clientes, reportes técnicos, '
        'cotizaciones, evidencias, visitas, guías técnicas, validaciones y respaldo NAS. '
        'Los scripts están en formato de migración Django; no son consultas SQL aisladas.'
    )
    doc.add_paragraph(
        'Para aplicar los cambios en una instalación, se recomienda usar el sistema de migraciones de Django. '
        'Antes de ejecutarlos en producción, realizar respaldo de la base de datos y revisar el estado actual '
        'con los comandos indicados en la sección de operación.'
    )

    doc.add_heading('Cómo utilizar estos scripts', level=1)
    for text in [
        'Verificar las migraciones aplicadas: python manage.py showmigrations',
        'Aplicar las migraciones pendientes: python manage.py migrate',
        'Ver el SQL que Django generaría para una migración: python manage.py sqlmigrate dashboard 0014',
        'Comprobar el proyecto antes de migrar: python manage.py check',
        'No ejecutar manualmente una migración ya marcada como aplicada, salvo que se esté haciendo una recuperación controlada.',
    ]:
        doc.add_paragraph(text, style='List Bullet')

    doc.add_heading('Resumen de cambios', level=1)
    table = doc.add_table(rows=1, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = [Inches(1.25), Inches(2.15), Inches(3.55)]
    headers = ['Orden', 'Migración', 'Cambio documentado']
    for i, cell in enumerate(table.rows[0].cells):
        cell.width = widths[i]
        set_cell_shading(cell, '1F4E78')
        set_cell_margins(cell)
        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        rr = cell.paragraphs[0].add_run(headers[i])
        set_run_font(rr, size=9, color='FFFFFF', bold=True)
    set_cell_borders(table)

    all_files = []
    for folder in MIGRATION_DIRS:
        for path in sorted(folder.glob('[0-9][0-9][0-9][0-9]_*.py')):
            rel = path.relative_to(ROOT).as_posix()
            all_files.append((rel, path))
    for idx, (rel, path) in enumerate(all_files, start=1):
        row = table.add_row()
        values = [str(idx), rel, DESCRIPTIONS.get(rel, 'Migración del modelo de datos del sistema.')]
        for i, value in enumerate(values):
            cell = row.cells[i]
            cell.width = widths[i]
            set_cell_margins(cell)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if idx % 2 == 0:
                set_cell_shading(cell, 'F3F7FB')
            rr = cell.paragraphs[0].add_run(value)
            set_run_font(rr, size=8.5, color='202020')
    set_cell_borders(table)

    doc.add_page_break()
    doc.add_heading('Detalle de los scripts', level=1)
    doc.add_paragraph(
        'La siguiente sección conserva el contenido de cada archivo de migración para consulta, respaldo '
        'y trazabilidad. El orden corresponde al orden numérico de aplicación de Django.'
    )

    for index, (rel, path) in enumerate(all_files, start=1):
        doc.add_heading(f'{index}. {rel}', level=2)
        doc.add_paragraph(DESCRIPTIONS.get(rel, 'Migración del modelo de datos del sistema.'))
        source = path.read_text(encoding='utf-8')
        add_code_block(doc, source)
        if index != len(all_files):
            doc.add_page_break()

    doc.add_heading('Relación con los cambios funcionales', level=1)
    doc.add_paragraph('Los principales grupos de cambios quedan respaldados de la siguiente manera:')
    relation_table = doc.add_table(rows=1, cols=2)
    relation_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    relation_table.autofit = False
    relation_headers = ['Funcionalidad', 'Migraciones relacionadas']
    relation_widths = [Inches(2.55), Inches(4.4)]
    for i, cell in enumerate(relation_table.rows[0].cells):
        cell.width = relation_widths[i]
        set_cell_shading(cell, '1F4E78')
        set_cell_margins(cell)
        rr = cell.paragraphs[0].add_run(relation_headers[i])
        set_run_font(rr, size=9, color='FFFFFF', bold=True)
    relations = [
        ('Cartera de clientes', 'dashboard 0014'),
        ('Guías técnicas y servicios ampliables', 'dashboard 0015 y 0016'),
        ('Colaboradores y personal de ejecución', 'dashboard 0012 y 0017'),
        ('Evidencia fotográfica y documentos', 'dashboard 0018 y 0024'),
        ('Planos y diagramas', 'dashboard 0019'),
        ('Validación de cotizaciones', 'dashboard 0020 y 0027'),
        ('Reportes vinculados a Site Surveys', 'dashboard 0011, 0021, 0022 y 0023'),
        ('Validación de direcciones', 'dashboard 0009 y 0025'),
        ('Respaldo NAS', 'dashboard 0010'),
        ('Memorias técnicas', 'dashboard 0004, 0005 y 0006'),
    ]
    for idx, (feature, migrations) in enumerate(relations, start=1):
        row = relation_table.add_row()
        for i, value in enumerate([feature, migrations]):
            cell = row.cells[i]
            cell.width = relation_widths[i]
            set_cell_margins(cell)
            if idx % 2 == 0:
                set_cell_shading(cell, 'F3F7FB')
            rr = cell.paragraphs[0].add_run(value)
            set_run_font(rr, size=9, color='202020')
    set_cell_borders(relation_table)

    doc.add_heading('Notas de control', level=1)
    doc.add_paragraph(
        'La fuente de verdad es el directorio dashboard/migrations y accounts/migrations del proyecto. '
        'Si el entorno destino ya contiene datos, no se deben eliminar migraciones aplicadas ni modificar '
        'sus nombres. Las nuevas modificaciones deben generarse con python manage.py makemigrations y '
        'revisarse antes de ejecutar migrate.'
    )
    doc.add_paragraph(
        'Este documento contiene los scripts existentes en el proyecto al momento de su generación. '
        'Si se agregan nuevas funciones o campos, deberá actualizarse la documentación junto con la nueva migración.'
    )

    doc.save(OUT)
    print(OUT)


if __name__ == '__main__':
    main()
