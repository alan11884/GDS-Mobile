import os
import sys
import subprocess
from PIL import Image, ImageDraw, ImageFont
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

if sys.stdout:
    sys.stdout.reconfigure(encoding='utf-8')

# ==============================================================================
# 1. GENERACIÓN DEL DIAGRAMA DE FLUJO EN IMAGEN PNG (1800 x 3100 PX)
# ==============================================================================

def create_flowchart_image(output_path="diagrama_flujo_sistema_GDS.png"):
    W = 1800
    H = 3120
    img = Image.new("RGB", (W, H), "#F8FAFC")
    draw = ImageDraw.Draw(img)

    # Cargar tipografías Segoe UI de Windows
    try:
        font_title = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 34)
        font_subtitle = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 16)
        font_sec_title = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 19)
        font_card_title = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 16)
        font_card_sub = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 12)
        font_badge = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 11)
        font_arrow = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 11)
    except Exception:
        font_title = ImageFont.load_default()
        font_subtitle = font_sec_title = font_card_title = font_card_sub = font_badge = font_arrow = font_title

    # Helpers de dibujo
    def draw_badge(x, y, text, bg, fg="#FFFFFF"):
        bbox = font_badge.getbbox(text)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pad_x = 8
        pad_y = 3
        bw = tw + pad_x * 2
        bh = th + pad_y * 2
        draw.rounded_rectangle([x, y, x + bw, y + bh], radius=4, fill=bg)
        draw.text((x + pad_x - bbox[0], y + pad_y - bbox[1]), text, font=font_badge, fill=fg)
        return bw, bh

    def draw_card(x, y, w, h, badge_txt, badge_bg, title, lines, border_col, bg_col="#FFFFFF", badge_fg="#FFFFFF"):
        # Sombra suave
        draw.rounded_rectangle([x + 2, y + 2, x + w + 2, y + h + 2], radius=8, fill="#E2E8F0")
        # Tarjeta
        draw.rounded_rectangle([x, y, x + w, y + h], radius=8, fill=bg_col, outline=border_col, width=2)
        cur_y = y + 8
        if badge_txt:
            _, bh = draw_badge(x + 10, cur_y, badge_txt, badge_bg, fg=badge_fg)
            cur_y += bh + 6
        else:
            cur_y += 4

        draw.text((x + 10, cur_y), title, font=font_card_title, fill="#0F172A")
        cur_y += 22

        for line in lines:
            draw.text((x + 10, cur_y), line, font=font_card_sub, fill="#475569")
            cur_y += 16

    def draw_arrow_down(x, y1, y2, color="#64748B", label=None, label_bg="#FFFFFF"):
        draw.line([(x, y1), (x, y2)], fill=color, width=2)
        draw.polygon([(x, y2 + 8), (x - 6, y2), (x + 6, y2)], fill=color)
        if label:
            bbox = font_arrow.getbbox(label)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            mid_y = (y1 + y2) // 2
            lx = x - tw // 2 - 4
            ly = mid_y - th // 2 - 2
            draw.rounded_rectangle([lx, ly, lx + tw + 8, ly + th + 4], radius=3, fill=label_bg, outline=color, width=1)
            draw.text((lx + 4 - bbox[0], ly + 2 - bbox[1]), label, font=font_arrow, fill=color)

    def draw_arrow_right(x1, x2, y, color="#64748B", label=None, label_bg="#FFFFFF"):
        draw.line([(x1, y), (x2, y)], fill=color, width=2)
        draw.polygon([(x2 + 8, y), (x2, y - 6), (x2, y + 6)], fill=color)
        if label:
            bbox = font_arrow.getbbox(label)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            mid_x = (x1 + x2) // 2
            lx = mid_x - tw // 2 - 4
            ly = y - th // 2 - 2
            draw.rounded_rectangle([lx, ly, lx + tw + 8, ly + th + 4], radius=3, fill=label_bg, outline=color, width=1)
            draw.text((lx + 4 - bbox[0], ly + 2 - bbox[1]), label, font=font_arrow, fill=color)

    def draw_arrow_left(x1, x2, y, color="#64748B", label=None, label_bg="#FFFFFF"):
        draw.line([(x1, y), (x2, y)], fill=color, width=2)
        draw.polygon([(x2 - 8, y), (x2, y - 6), (x2, y + 6)], fill=color)
        if label:
            bbox = font_arrow.getbbox(label)
            tw = bbox[2] - bbox[0]
            th = bbox[3] - bbox[1]
            mid_x = (x1 + x2) // 2
            lx = mid_x - tw // 2 - 4
            ly = y - th // 2 - 2
            draw.rounded_rectangle([lx, ly, lx + tw + 8, ly + th + 4], radius=3, fill=label_bg, outline=color, width=1)
            draw.text((lx + 4 - bbox[0], ly + 2 - bbox[1]), label, font=font_arrow, fill=color)

    # ------------------ ENCABEZADO PRINCIPAL ------------------
    draw.rectangle([0, 0, W, 120], fill="#0F172A")
    draw.text((60, 22), "SISTEMA GDS — DIAGRAMA DE FLUJO GENERAL DE PROCESOS", font=font_title, fill="#FFFFFF")
    draw.text((60, 72), "Ciclo Operativo Integral de Inicio a Fin: Matriz de Roles  →  Site Survey (IA)  →  Cotización (Dual-Gate)  →  Despacho  →  Reportes  →  Entregables & GPS", font=font_subtitle, fill="#94A3B8")

    left_m = 50
    right_m = W - 50
    content_w = right_m - left_m

    # ------------------ SECCIÓN 0: ROLES Y PERMISOS OPERATIVOS ------------------
    s0_top = 140
    s0_h = 220
    draw.rounded_rectangle([left_m, s0_top, right_m, s0_top + s0_h], radius=10, fill="#F8FAFC", outline="#CBD5E1", width=2)
    # Banner título
    draw.rounded_rectangle([left_m, s0_top, right_m, s0_top + 38], radius=10, fill="#1E293B")
    draw.rectangle([left_m, s0_top + 20, right_m, s0_top + 38], fill="#1E293B")
    draw.text((left_m + 20, s0_top + 8), "0. MATRIZ DE ROLES OPERATIVOS Y CONTROL DE PRIVILEGIOS DE INICIO A FIN", font=font_sec_title, fill="#FFFFFF")

    # 6 Roles Operativos
    roles = [
        ("ADMINISTRADOR", "#0F172A", "Control Total", ["CRUD de Usuarios (/usuarios/)", "Aprobación Financiera Gate 2", "Borrado exclusivo reportes", "Acceso irrestricto al sistema"]),
        ("ADMIN VENTAS", "#0284C7", "Gestión Comercial", ["Asignación de surveys a cotizador", "Seguimiento pipeline comercial", "Monitoreo cotizaciones en curso", "Sin permisos de borrado"]),
        ("PROYECTISTA", "#2563EB", "Ingeniería y Diseño", ["Creación/edición Site Surveys", "Validación técnica de factibilidad", "V.B. Técnico Cotización Gate 1", "Elaboración Memoria de Red"]),
        ("COTIZADOR", "#D97706", "Presupuestación", ["Carga de partidas y costos", "Adjuntos PDF cotización formal", "Corrección según feedback", "Restringido para editar surveys"]),
        ("TÉCNICO", "#059669", "Operación en Sitio", ["Levantamiento con IA y audios", "Vista Técnica confidencial (0% $)", "Reportes diarios, visitas y HH", "Materiales y fotos HD 'contain'"]),
        ("SOPORTE TÉCNICO", "#7C3AED", "Control de Calidad", ["Validación lista de materiales", "Compatibilidad de equipos", "Adjunto diagramas de red", "Supervisión técnica en mapa"]),
    ]
    r_w = (content_w - 20 - 5 * 12) // 6
    r_x = left_m + 10
    for r_title, r_color, r_sub, r_lines in roles:
        draw_card(r_x, s0_top + 48, r_w, 155, r_title, r_color, r_sub, r_lines, "#CBD5E1", bg_col="#FFFFFF")
        r_x += r_w + 12

    # Flecha hacia Sección 1
    draw_arrow_down(W // 2, s0_top + s0_h, s0_top + s0_h + 30, color="#2563EB")

    # ------------------ SECCIÓN 1: SITE SURVEY CON IA ------------------
    s1_top = s0_top + s0_h + 35
    s1_h = 510
    draw.rounded_rectangle([left_m, s1_top, right_m, s1_top + s1_h], radius=10, fill="#EFF6FF", outline="#93C5FD", width=2)
    draw.rounded_rectangle([left_m, s1_top, right_m, s1_top + 38], radius=10, fill="#2563EB")
    draw.rectangle([left_m, s1_top + 20, right_m, s1_top + 38], fill="#2563EB")
    draw.text((left_m + 20, s1_top + 8), "1. FASE DE LEVANTAMIENTO TÉCNICO (SITE SURVEY) Y VALIDACIÓN DE ALCANCE", font=font_sec_title, fill="#FFFFFF")

    # Fila 1: Borrador -> Asistencia IA -> En Revisión
    c1_y = s1_top + 50
    cw1 = 510
    gap1 = (content_w - 40 - 3 * cw1) // 2

    # Card 1: Creación
    c1_x = left_m + 20
    draw_card(c1_x, c1_y, cw1, 130, "ESTADO: BORRADOR", "#2563EB", "Creación de Levantamiento",
              ["Rol: Técnico o Proyectista en sitio.", "Captura cliente, dirección GPS, tipo de servicio,", "especificaciones de infraestructura y fotos preliminares."], "#93C5FD")

    # Card 2: IA
    c2_x = c1_x + cw1 + gap1
    draw_card(c2_x, c1_y, cw1, 130, "ASISTENTE IA (GEMINI / WHISPER)", "#6366F1", "Procesamiento Inteligente",
              ["Rol: Soporte automático del sistema.", "Transcripción de notas de voz en campo (audio/*).", "Refinación técnica y deducción de lista de materiales."], "#818CF8", bg_col="#EEF2FF")

    # Card 3: En Revisión
    c3_x = c2_x + cw1 + gap1
    draw_card(c3_x, c1_y, cw1, 130, "ESTADO: EN REVISIÓN", "#0284C7", "Envío a Revisión y Bloqueo",
              ["Rol: Proyectista envía formalmente a revisión.", "Bloqueo estricto is_editable() para no administradores.", "Pasa a la bandeja de validación técnica."], "#38BDF8")

    # Flechas fila 1
    draw_arrow_right(c1_x + cw1, c2_x - 10, c1_y + 65, color="#2563EB")
    draw_arrow_right(c2_x + cw1, c3_x - 10, c1_y + 65, color="#0284C7")

    # Decisión Técnica y Validación Paralela
    dec_y = c1_y + 170
    draw_arrow_down(c3_x + cw1 // 2, c1_y + 130, dec_y - 10, color="#0284C7")

    # Decisión Técnica (Auditoría de Ingeniería)
    draw_card(c3_x, dec_y, cw1, 120, "AUDITORÍA TÉCNICA", "#7C3AED", "¿Cumple Especificaciones Técnicas?",
              ["Rol: Proyectista asignado / Administrador.", "Auditoría de viabilidad, trayectorias de cable,", "equipos propuestos y fotografías del sitio."], "#C4B5FD", bg_col="#FAF5FF")

    # Rama Rechazado a la izquierda
    rech_x = c1_x + 60
    rech_w = cw1 + 100
    draw_card(rech_x, dec_y, rech_w, 120, "ESTADO: RECHAZADO", "#DC2626", "Corrección Técnica en Campo",
              ["Rol: Notificación inmediata al Técnico / Proyectista.", "Devuelto a Borrador con observaciones obligatorias.", "El personal en sitio solventa la información faltante."], "#FCA5A5", bg_col="#FEF2F2")

    draw_arrow_left(c3_x, rech_x + rech_w + 10, dec_y + 60, color="#DC2626", label="NO (Incompleto)", label_bg="#FEE2E2")
    # Retorno de Rechazado a Borrador
    draw.line([(rech_x + rech_w // 2, dec_y), (rech_x + rech_w // 2, c1_y + 150), (c1_x + cw1 // 2, c1_y + 150), (c1_x + cw1 // 2, c1_y + 135)], fill="#DC2626", width=2)
    draw.polygon([(c1_x + cw1 // 2, c1_y + 130), (c1_x + cw1 // 2 - 5, c1_y + 138), (c1_x + cw1 // 2 + 5, c1_y + 138)], fill="#DC2626")

    # Rama SÍ: Validado
    val_y = dec_y + 155
    val_w = 480
    val_x = c3_x + (cw1 - val_w) // 2
    draw_card(val_x, val_y, val_w, 95, "ESTADO: VALIDADO", "#059669", "Levantamiento Validado Técnicamente",
              ["Rol: Proyectista aprueba viabilidad de ingeniería.", "Levantamiento sellado técnicamente."], "#6EE7B7", bg_col="#ECFDF5")
    draw_arrow_down(c3_x + cw1 // 2, dec_y + 120, val_y - 10, color="#059669", label="SÍ (Aprobado)", label_bg="#D1FAE5")

    # Apto para Cotizar
    apto_x = c2_x - 50
    apto_w = 490
    draw_card(apto_x, val_y, apto_w, 95, "ESTADO: APTO PARA COTIZAR", "#16A34A", "Promoción y Liberación Comercial",
              ["Rol: Proyectista / Admin promueve a 'Apto'.", "Desbloquea el proyecto para el área de cotizaciones."], "#86EFAC", bg_col="#F0FDF4")
    draw_arrow_left(val_x, apto_x + apto_w + 10, val_y + 47, color="#16A34A", label="Promover a Apto", label_bg="#DCFCE7")

    # Soporte Técnico en Paralelo
    sop_x = c1_x
    sop_w = 460
    draw_card(sop_x, val_y, sop_w, 95, "REVISIÓN EN PARALELO", "#7C3AED", "Validación Soporte Técnico",
              ["Rol: Soporte Técnico valida lista de materiales,", "equipos sugeridos y compatibilidad de inventario."], "#DDD6FE", bg_col="#FAF5FF")
    draw_arrow_left(apto_x, sop_x + sop_w + 10, val_y + 47, color="#7C3AED", label="Validar Materiales", label_bg="#F3E8FF")

    # ------------------ SECCIÓN 2: COTIZACIÓN (DUAL-GATE) ------------------
    s2_top = s1_top + s1_h + 35
    s2_h = 515
    draw.rounded_rectangle([left_m, s2_top, right_m, s2_top + s2_h], radius=10, fill="#FFFBEB", outline="#FDE68A", width=2)
    draw.rounded_rectangle([left_m, s2_top, right_m, s2_top + 38], radius=10, fill="#D97706")
    draw.rectangle([left_m, s2_top + 20, right_m, s2_top + 38], fill="#D97706")
    draw.text((left_m + 20, s2_top + 8), "2. FASE DE ASIGNACIÓN COMERCIAL Y VALIDACIÓN FINANCIERA (DUAL-GATE)", font=font_sec_title, fill="#FFFFFF")

    c2_card_y = s2_top + 50
    cw2 = 510
    gap2 = (content_w - 40 - 3 * cw2) // 2

    # Card 1: Asignación y Carga
    q1_x = left_m + 20
    draw_card(q1_x, c2_card_y, cw2, 135, "ESTADO: PENDIENTE", "#D97706", "Asignación y Carga de Cotización",
              ["Rol: Admin / Admin Ventas asigna al Cotizador.", "Rol: Cotizador carga partidas, marcas, modelos,", "precios unitarios, margen y archivo formal de cotización."], "#FDE68A")

    # Flecha bajando desde Apto para Cotizar hacia Carga
    draw.line([(apto_x + apto_w // 2, val_y + 95), (apto_x + apto_w // 2, s1_top + s1_h + 15), (q1_x + cw2 // 2, s1_top + s1_h + 15), (q1_x + cw2 // 2, c2_card_y - 10)], fill="#D97706", width=2)
    draw.polygon([(q1_x + cw2 // 2, c2_card_y - 2), (q1_x + cw2 // 2 - 6, c2_card_y - 10), (q1_x + cw2 // 2 + 6, c2_card_y - 10)], fill="#D97706")

    # Gate 1: Proyectista
    q2_x = q1_x + cw2 + gap2
    draw_card(q2_x, c2_card_y, cw2, 135, "GATE 1: REVISIÓN DE INGENIERÍA", "#7C3AED", "Visto Bueno Proyectista",
              ["Rol: Proyectista propietario del survey / Admin.", "¿Partidas, marcas y especificaciones cumplen con levantamiento?", "Validación de compatibilidad técnica de hardware y licencias."], "#DDD6FE", bg_col="#FAF5FF")

    # Gate 2: Admin
    q3_x = q2_x + cw2 + gap2
    draw_card(q3_x, c2_card_y, cw2, 135, "GATE 2: APROBACIÓN COMERCIAL", "#0F172A", "Aprobación Ejecutiva Admin",
              ["Rol: Exclusivo Administrador.", "¿Margen comercial, costos de proveedor y condiciones son viables?", "Autorización ejecutiva definitiva para compra y ejecución."], "#CBD5E1")

    # Flechas Gate 1 y Gate 2
    draw_arrow_right(q1_x + cw2, q2_x - 10, c2_card_y + 67, color="#D97706")
    draw_arrow_right(q2_x + cw2, q3_x - 10, c2_card_y + 67, color="#059669", label="V.B. Técnico", label_bg="#D1FAE5")

    # Rechazos Fila 2
    rech_gate_y = c2_card_y + 175
    rech_w2 = cw2

    # Rechazo Técnico
    draw_card(q2_x, rech_gate_y, rech_w2, 110, "RECHAZO TÉCNICO", "#DC2626", "Ajuste de Ingeniería Solicitado",
              ["Rol: Proyectista rechaza con notas técnicas.", "Devuelto a Cotizador para reemplazo de partidas o marcas."], "#FCA5A5", bg_col="#FEF2F2")
    draw_arrow_down(q2_x + cw2 // 2, c2_card_y + 135, rech_gate_y - 10, color="#DC2626", label="No cumple", label_bg="#FEE2E2")
    # Retorno a Carga
    draw.line([(q2_x, rech_gate_y + 55), (q1_x + cw2 // 2, rech_gate_y + 55), (q1_x + cw2 // 2, c2_card_y + 140)], fill="#DC2626", width=2)
    draw.polygon([(q1_x + cw2 // 2, c2_card_y + 135), (q1_x + cw2 // 2 - 5, c2_card_y + 143), (q1_x + cw2 // 2 + 5, c2_card_y + 143)], fill="#DC2626")

    # Rechazo Administrativo
    draw_card(q3_x, rech_gate_y, rech_w2, 110, "RECHAZO COMERCIAL", "#DC2626", "Ajuste Financiero Solicitado",
              ["Rol: Administrador solicita renegociación de margen o costo.", "Devuelto a Cotizador para ajuste de precios o descuentos."], "#FCA5A5", bg_col="#FEF2F2")
    draw_arrow_down(q3_x + cw2 // 2, c2_card_y + 135, rech_gate_y - 10, color="#DC2626", label="No rentable", label_bg="#FEE2E2")

    # Aprobación Final y Blindaje Confidencial
    aprob_y = rech_gate_y + 145
    aprob_w = 510
    aprob_x = q3_x
    draw_card(aprob_x, aprob_y, aprob_w, 105, "ESTADO: VALIDADA ADMIN", "#059669", "Cotización Aprobada Definitiva",
              ["Rol: Administrador sella la cotización.", "Proyecto liberado para compras de almacén y despacho."], "#6EE7B7", bg_col="#ECFDF5")
    # Flecha bajando desde Gate 2 a Aprobada Final
    draw.line([(q3_x + cw2 - 40, c2_card_y + 135), (q3_x + cw2 - 40, aprob_y - 10)], fill="#059669", width=2)
    draw.polygon([(q3_x + cw2 - 40, aprob_y - 2), (q3_x + cw2 - 46, aprob_y - 10), (q3_x + cw2 - 34, aprob_y - 10)], fill="#059669")

    # Blindaje de Seguridad Financiera
    blind_x = q1_x + 50
    blind_w = 900
    draw_card(blind_x, aprob_y, blind_w, 105, "BLINDAJE DE SEGURIDAD FINANCIERA", "#2563EB", "Generación de Vista Técnica para Cuadrilla en Campo",
              ["El sistema purga automáticamente el 100% de precios unitarios, costos de compra y márgenes.", "El Técnico solo visualiza partidas técnicas, marcas, modelos y cantidades a instalar en sitio."], "#93C5FD", bg_col="#EFF6FF")
    draw_arrow_left(aprob_x, blind_x + blind_w + 10, aprob_y + 52, color="#2563EB", label="Filtro confidencial", label_bg="#DBEAFE")

    # ------------------ SECCIÓN 3: OPERACIÓN EN CAMPO ------------------
    s3_top = s2_top + s2_h + 35
    s3_h = 245
    draw.rounded_rectangle([left_m, s3_top, right_m, s3_top + s3_h], radius=10, fill="#F0FDF4", outline="#86EFAC", width=2)
    draw.rounded_rectangle([left_m, s3_top, right_m, s3_top + 38], radius=10, fill="#059669")
    draw.rectangle([left_m, s3_top + 20, right_m, s3_top + 38], fill="#059669")
    draw.text((left_m + 20, s3_top + 8), "3. FASE DE DESPACHO LOGÍSTICO Y OPERACIÓN EN CAMPO", font=font_sec_title, fill="#FFFFFF")

    card_y3 = s3_top + 50
    cw3 = (content_w - 40 - 20) // 2

    # Card Despacho
    d1_x = left_m + 20
    draw_card(d1_x, card_y3, cw3, 130, "LOGÍSTICA Y FLOTA", "#047857", "Despacho y Asignación de Cuadrilla",
              ["Rol: Administrador / Soporte Técnico.", "Asignación de vehículo utilitario, placas y kilometraje inicial.", "Designación de técnicos responsables de la orden."], "#A7F3D0")

    draw_arrow_down(d1_x + cw3 // 2, aprob_y + 105, card_y3 - 10, color="#059669")

    # Card Operación
    d2_x = d1_x + cw3 + 20
    draw_card(d2_x, card_y3, cw3, 130, "OPERACIÓN TÉCNICA", "#065F46", "Ejecución de Trabajos en Sitio",
              ["Rol: Técnicos de campo.", "Instalación física guiada por la Vista Técnica autorizada.", "Tendido de fibra, cableado estructurado, canalización, CCTV y enlaces."], "#A7F3D0")

    draw_arrow_right(d1_x + cw3, d2_x - 10, card_y3 + 65, color="#059669")
    draw_arrow_down(W // 2, s3_top + s3_h, s3_top + s3_h + 30, color="#7C3AED")

    # ------------------ SECCIÓN 4: REPORTES Y MEMORIA TÉCNICA ------------------
    s4_top = s3_top + s3_h + 35
    s4_h = 390
    draw.rounded_rectangle([left_m, s4_top, right_m, s4_top + s4_h], radius=10, fill="#FAF5FF", outline="#DDD6FE", width=2)
    draw.rounded_rectangle([left_m, s4_top, right_m, s4_top + 38], radius=10, fill="#7C3AED")
    draw.rectangle([left_m, s4_top + 20, right_m, s4_top + 38], fill="#7C3AED")
    draw.text((left_m + 20, s4_top + 8), "4. FASE DE DOCUMENTACIÓN, REPORTE TÉCNICO Y MEMORIA DE RED", font=font_sec_title, fill="#FFFFFF")

    # Reporte Central
    rep_w = 800
    rep_x = (W - rep_w) // 2
    rep_y = s4_top + 50
    draw_card(rep_x, rep_y, rep_w, 105, "DOCUMENTACIÓN DIARIA", "#7C3AED", "Creación del Reporte Técnico de Servicio",
              ["Rol: Técnico documenta avance diario vinculado directamente a la orden y survey.", "Captura de actividades realizadas, estado del proyecto y notas técnicas."], "#DDD6FE")

    # 3 Cajas en paralelo
    rep_sub_y = rep_y + 140
    cw4 = (content_w - 40 - 2 * 20) // 3

    # Visitas
    v1_x = left_m + 20
    draw_card(v1_x, rep_sub_y, cw4, 120, "CONTROL DE TIEMPOS", "#6366F1", "Registro de Visitas",
              ["Rol: Técnico en sitio.", "Horas exactas de entrada y salida.", "Cálculo automático de HH invertidas.", "Firmas digitales del cliente."], "#C7D2FE")

    # Materiales
    v2_x = v1_x + cw4 + 20
    draw_card(v2_x, rep_sub_y, cw4, 120, "CONSUMIBLES", "#8B5CF6", "Consumo de Materiales",
              ["Rol: Técnico en sitio.", "Metros de cable, conectores y parches.", "Descargo contra almacén operativo.", "Control riguroso de mermas."], "#DDD6FE")

    # Fotos
    v3_x = v2_x + cw4 + 20
    draw_card(v3_x, rep_sub_y, cw4, 120, "EVIDENCIA HD", "#A855F7", "Fotos en Modo 'Contain'",
              ["Rol: Técnico / Soporte.", "Fotos de antes, durante y después.", "Sin recortes involuntarios (contain).", "Preservación nativa de alta resolución."], "#E9D5FF")

    rep_mid_x = W // 2
    trunk_y = rep_y + 120
    draw.line([(rep_mid_x, rep_y + 105), (rep_mid_x, trunk_y)], fill="#7C3AED", width=2)
    draw.line([(v1_x + cw4 // 2, trunk_y), (v3_x + cw4 // 2, trunk_y)], fill="#7C3AED", width=2)

    draw_arrow_down(v1_x + cw4 // 2, trunk_y, rep_sub_y - 10, color="#6366F1")
    draw_arrow_down(v2_x + cw4 // 2, trunk_y, rep_sub_y - 10, color="#8B5CF6")
    draw_arrow_down(v3_x + cw4 // 2, trunk_y, rep_sub_y - 10, color="#A855F7")

    draw_arrow_down(W // 2, s4_top + s4_h, s4_top + s4_h + 30, color="#E11D48")

    # ------------------ SECCIÓN 5: ENTREGABLES Y CIERRE ------------------
    s5_top = s4_top + s4_h + 35
    s5_h = 395
    draw.rounded_rectangle([left_m, s5_top, right_m, s5_top + s5_h], radius=10, fill="#FFF1F2", outline="#FECDD3", width=2)
    draw.rounded_rectangle([left_m, s5_top, right_m, s5_top + 38], radius=10, fill="#E11D48")
    draw.rectangle([left_m, s5_top + 20, right_m, s5_top + 38], fill="#E11D48")
    draw.text((left_m + 20, s5_top + 8), "5. FASE DE ENTREGABLES FORMALES, MONITOREO Y CIERRE OPERATIVO", font=font_sec_title, fill="#FFFFFF")

    card_y5 = s5_top + 50
    cw5 = (content_w - 40 - 3 * 15) // 4

    # Entregable 1: PDF Oficial
    e1_x = left_m + 20
    draw_card(e1_x, card_y5, cw5, 140, "DOCUMENTO PDF", "#BE123C", "Reporte Oficial PDF",
              ["Expediente formal para el cliente.", "Galería fotográfica completa contain.", "Firmas digitales y datos corporativos."], "#FECDD3")

    # Entregable 2: Memoria Word
    e2_x = e1_x + cw5 + 15
    draw_card(e2_x, card_y5, cw5, 140, "ENTREGABLE DOCX", "#2563EB", "Memoria Técnica Word",
              ["Rol: Proyectista / Admin.", "Direccionamiento IP, gateways y VLANs.", "Topología y fotos anotadas de red."], "#BFDBFE")

    # Entregable 3: Mapa GPS
    e3_x = e2_x + cw5 + 15
    draw_card(e3_x, card_y5, cw5, 140, "MONITOREO GPS", "#059669", "Mapa de Servicios y KPIs",
              ["Rol: Admin / Ventas / Soporte.", "Georreferenciación en mapa interactivo.", "Métricas de avance y vehículos."], "#A7F3D0")

    # Entregable 4: API Externa
    e4_x = e3_x + cw5 + 15
    draw_card(e4_x, card_y5, cw5, 140, "INTEGRACIÓN REST", "#475569", "API Externa (v1)",
              ["Sincronización vía Bearer token.", "Exportación segura a ERP / CRM.", "Copias de seguridad y auditoría."], "#CBD5E1")

    # NODO FINAL: EXPEDIENTE CERRADO
    fin_y = card_y5 + 180
    fin_w = 980
    fin_x = (W - fin_w) // 2
    fin_h = 105

    draw.rounded_rectangle([fin_x + 3, fin_y + 3, fin_x + fin_w + 3, fin_y + fin_h + 3], radius=25, fill="#CBD5E1")
    draw.rounded_rectangle([fin_x, fin_y, fin_x + fin_w, fin_y + fin_h], radius=25, fill="#0F172A", outline="#38BDF8", width=3)

    final_title = "SERVICIO CONCLUIDO Y EXPEDIENTE OPERATIVO CERRADO"
    bbox_fin1 = font_sec_title.getbbox(final_title)
    t1_w = bbox_fin1[2] - bbox_fin1[0]
    draw.text((fin_x + (fin_w - t1_w) // 2, fin_y + 20), final_title, font=font_sec_title, fill="#38BDF8")

    sub_fin = "Expediente integral completo: Levantamiento auditado, Cotización respaldada, Cuadrilla registrada, Facturación liberada y Entregables emitidos."
    bbox_fin2 = font_card_sub.getbbox(sub_fin)
    t2_w = bbox_fin2[2] - bbox_fin2[0]
    draw.text((fin_x + (fin_w - t2_w) // 2, fin_y + 58), sub_fin, font=font_card_sub, fill="#F8FAFC")

    # Flechas hacia el nodo final
    draw_arrow_down(e1_x + cw5 // 2, card_y5 + 140, fin_y - 10, color="#BE123C")
    draw_arrow_down(e2_x + cw5 // 2, card_y5 + 140, fin_y - 10, color="#2563EB")
    draw_arrow_down(e3_x + cw5 // 2, card_y5 + 140, fin_y - 10, color="#059669")
    draw_arrow_down(e4_x + cw5 // 2, card_y5 + 140, fin_y - 10, color="#475569")

    # Guardar imagen PNG
    img.save(output_path, "PNG", optimize=True)
    print(f"✅ Imagen PNG generada: {output_path} ({W}x{H} px)")

    # Guardar PDF de la imagen del diagrama
    pdf_diagram_path = "diagrama_flujo_sistema_GDS.pdf"
    img_rgb = img.convert("RGB")
    img_rgb.save(pdf_diagram_path, "PDF", resolution=150.0)
    print(f"✅ Diagrama PDF generado: {pdf_diagram_path}")

    return output_path, pdf_diagram_path

# ==============================================================================
# 2. GENERACIÓN DEL DOCUMENTO WORD (.DOCX) COMPLETO Y PROFESIONAL
# ==============================================================================

def set_cell_background(cell, fill_hex):
    tcPr = cell._element.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)

def set_cell_margins(cell, top=100, bottom=100, left=150, right=150):
    tcPr = cell._element.get_or_add_tcPr()
    tcMar = parse_xml(f'<w:tcMar {nsdecls("w")}>'
                      f'<w:top w:w="{top}" w:type="dxa"/>'
                      f'<w:bottom w:w="{bottom}" w:type="dxa"/>'
                      f'<w:left w:w="{left}" w:type="dxa"/>'
                      f'<w:right w:w="{right}" w:type="dxa"/>'
                      f'</w:tcMar>')
    tcPr.append(tcMar)

def create_word_document(image_path="diagrama_flujo_sistema_GDS.png", output_path="Diagrama_de_Flujo_Sistema_GDS.docx"):
    doc = Document()

    # Configuración de márgenes
    sections = doc.sections
    for s in sections:
        s.top_margin = Inches(0.8)
        s.bottom_margin = Inches(0.8)
        s.left_margin = Inches(0.8)
        s.right_margin = Inches(0.8)

    # Encabezado y pie
    header = sections[0].header
    p_hdr = header.paragraphs[0]
    p_hdr.text = "SISTEMA GDS | MANUAL DE ARQUITECTURA Y FLUJO OPERATIVO POR ROLES"
    p_hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    if p_hdr.runs:
        p_hdr.runs[0].font.name = "Segoe UI"
        p_hdr.runs[0].font.size = Pt(8.5)
        p_hdr.runs[0].font.color.rgb = RGBColor(148, 163, 184)

    footer = sections[0].footer
    p_ftr = footer.paragraphs[0]
    p_ftr.text = "Confidencial — GDS Control Operativo — Prohibida su reproducción sin autorización."
    p_ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    if p_ftr.runs:
        p_ftr.runs[0].font.name = "Segoe UI"
        p_ftr.runs[0].font.size = Pt(8.5)
        p_ftr.runs[0].font.color.rgb = RGBColor(148, 163, 184)

    # 1. ENCABEZADO Y TÍTULO
    p_pre = doc.add_paragraph()
    p_pre.paragraph_format.space_before = Pt(10)
    p_pre.paragraph_format.space_after = Pt(2)
    run_pre = p_pre.add_run("CONTROL Y GESTIÓN OPERATIVA INTEGRAL")
    run_pre.font.name = "Segoe UI"
    run_pre.font.size = Pt(10)
    run_pre.font.bold = True
    run_pre.font.color.rgb = RGBColor(37, 99, 235)

    p_title = doc.add_paragraph()
    p_title.paragraph_format.space_before = Pt(0)
    p_title.paragraph_format.space_after = Pt(6)
    run_title = p_title.add_run("DIAGRAMA DE FLUJO GENERAL DEL SISTEMA GDS")
    run_title.font.name = "Segoe UI"
    run_title.font.size = Pt(24)
    run_title.font.bold = True
    run_title.font.color.rgb = RGBColor(15, 23, 42)

    p_sub = doc.add_paragraph()
    p_sub.paragraph_format.space_before = Pt(0)
    p_sub.paragraph_format.space_after = Pt(18)
    run_sub = p_sub.add_run("Ciclo Operativo Completo de Inicio a Fin: Capacidades por Rol → Levantamiento Técnico (Site Survey con IA) → Cotización Dual-Gate → Despacho Logístico → Reportes Técnicos y Memoria de Red → Entregables Oficiales y Monitoreo GPS")
    run_sub.font.name = "Segoe UI"
    run_sub.font.size = Pt(11)
    run_sub.font.color.rgb = RGBColor(71, 85, 105)

    p_rule = doc.add_paragraph()
    p_rule.paragraph_format.space_after = Pt(14)
    r_rule = p_rule.add_run("―" * 58)
    r_rule.font.color.rgb = RGBColor(226, 232, 240)

    # 2. RESUMEN EJECUTIVO
    h1 = doc.add_heading(level=1)
    r_h1 = h1.add_run("1. Resumen Ejecutivo del Sistema")
    r_h1.font.name = "Segoe UI"
    r_h1.font.size = Pt(15)
    r_h1.font.bold = True
    r_h1.font.color.rgb = RGBColor(15, 23, 42)
    h1.paragraph_format.space_before = Pt(12)
    h1.paragraph_format.space_after = Pt(8)

    p_desc = doc.add_paragraph()
    p_desc.paragraph_format.space_after = Pt(12)
    p_desc.paragraph_format.line_spacing = 1.15
    r_desc = p_desc.add_run(
        "El Sistema GDS es una plataforma integral desarrollada en Django y MySQL para administrar con rigor "
        "y precisión el ciclo completo de los servicios de telecomunicaciones, infraestructura de redes, "
        "seguridad electrónica e instalaciones técnicas. Su arquitectura resuelve la desconexión tradicional entre "
        "las cuadrillas de campo, la ingeniería de diseño (proyectistas), el área comercial y la dirección financiera, "
        "asegurando la trazabilidad absoluta desde la prospección técnica inicial hasta la entrega final al cliente."
    )
    r_desc.font.name = "Segoe UI"
    r_desc.font.size = Pt(10.5)

    # 3. DIAGRAMA DE FLUJO GENERAL (IMAGEN INCRUSTADA)
    h2 = doc.add_heading(level=1)
    r_h2 = h2.add_run("2. Diagrama de Flujo General de Procesos")
    r_h2.font.name = "Segoe UI"
    r_h2.font.size = Pt(15)
    r_h2.font.bold = True
    r_h2.font.color.rgb = RGBColor(15, 23, 42)
    h2.paragraph_format.space_before = Pt(16)
    h2.paragraph_format.space_after = Pt(8)

    p_diag_desc = doc.add_paragraph()
    p_diag_desc.paragraph_format.space_after = Pt(12)
    r_diag_desc = p_diag_desc.add_run(
        "A continuación se presenta el mapa de procesos del Sistema GDS en alta resolución, ilustrando las compuertas "
        "de decisión técnica y comercial, la matriz de privilegios por rol, los blindajes de seguridad y los entregables:"
    )
    r_diag_desc.font.name = "Segoe UI"
    r_diag_desc.font.size = Pt(10.5)

    if os.path.exists(image_path):
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(6)
        run_img = p_img.add_run()
        run_img.add_picture(image_path, width=Inches(6.8))

        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_cap.paragraph_format.space_after = Pt(18)
        r_cap = p_cap.add_run("Figura 1: Diagrama de Flujo General de Procesos y Roles del Sistema GDS.")
        r_cap.font.name = "Segoe UI"
        r_cap.font.size = Pt(9)
        r_cap.font.italic = True
        r_cap.font.color.rgb = RGBColor(100, 116, 139)

    # 4. MATRIZ DE ROLES Y RESPONSABILIDADES
    h3 = doc.add_heading(level=1)
    r_h3 = h3.add_run("3. Matriz Exhaustiva de Roles y Capacidades del Sistema")
    r_h3.font.name = "Segoe UI"
    r_h3.font.size = Pt(15)
    r_h3.font.bold = True
    r_h3.font.color.rgb = RGBColor(15, 23, 42)
    h3.paragraph_format.space_before = Pt(16)
    h3.paragraph_format.space_after = Pt(8)

    tbl_roles = doc.add_table(rows=8, cols=3)
    tbl_roles.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_roles.autofit = False

    roles_data = [
        ("Rol del Sistema", "Alcance y Competencias Principales", "Capacidades y Restricciones Específicas"),
        ("Administrador (admin)",
         "Control ejecutivo, financiero y administrativo integral del sistema.",
         "• Acceso irrestricto a todos los módulos.\n• Gestión completa de usuarios (/usuarios/): creación, edición, roles y contraseñas.\n• Aprobación Comercial Final (Gate 2) de cotizaciones.\n• Borrado exclusivo de registros críticos (reportes y surveys).\n• Edición override sin importar el estado del proyecto."),
        ("Administrador de Ventas (admin_ventas)",
         "Supervisión comercial y asignación de prospectos de levantamiento.",
         "• Visualización y asignación de Site Surveys aptos a cotizadores específicos.\n• Monitoreo del avance de cotizaciones y márgenes globales.\n• Seguimiento del pipeline comercial sin permisos de borrado de infraestructura."),
        ("Proyectista (proyectistas)",
         "Ingeniería de detalle, factibilidad técnica y diseño de soluciones.",
         "• Creación y edición de Site Surveys con IA.\n• Validación técnica de viabilidad (pasa a Validado o Rechazado).\n• Promoción de surveys a estado 'Apto para Cotizar'.\n• Visto Bueno Técnico en Cotizaciones (Gate 1: valida que los modelos y marcas coticen lo levantado).\n• Creación de Memorias Técnicas de red (VLANs, IPs, topología)."),
        ("Cotizador (cotizadores)",
         "Presupuestación de proyectos, costeo de partidas y trato con proveedores.",
         "• Visualización de levantamientos en estatus 'Apto para Cotizar' o asignados a él.\n• Carga de cotizaciones con partidas, costos unitarios, margen y propuesta formal PDF.\n• Recepción de retroalimentación en caso de rechazo técnico (Gate 1) o comercial (Gate 2).\n• Restringido para modificar especificaciones de ingeniería o ver reportes operativos."),
        ("Técnico (tecnicos)",
         "Operación en sitio, levantamiento de campo e instalación física.",
         "• Levantamiento de datos en campo con soporte de notas de voz y refinado IA.\n• Consulta de la 'Vista Técnica' confidencial (purga del 100% de precios, costos y ganancias).\n• Registro de Reportes Técnicos diarios de servicio.\n• Captura de visitas, horas-hombre, firmas de entrega y materiales consumidos.\n• Carga de evidencia fotográfica HD en modo 'contain' (sin recortes involuntarios)."),
        ("Soporte Técnico (soporte_tecnico)",
         "Control de calidad, homologación de materiales y supervisión técnica.",
         "• Revisión en paralelo de listas de materiales sugeridos en el Site Survey.\n• Validación de compatibilidad de equipos de red y disponibilidad de inventario.\n• Adjunto de diagramas y especificaciones de red.\n• Monitoreo del estado de cuadrillas y avance de servicios desde el dashboard."),
        ("Cliente (cliente)",
         "Receptor formal de los entregables y seguimiento de servicios.",
         "• Visualización del estado de sus proyectos y órdenes de servicio autorizadas.\n• Descarga de entregables oficiales aprobados: Reporte Técnico PDF y Memoria de Red.")
    ]

    col_widths = [Inches(1.8), Inches(2.2), Inches(2.8)]
    for r_idx, row in enumerate(tbl_roles.rows):
        for c_idx, cell in enumerate(row.cells):
            cell.width = col_widths[c_idx]
            cell.text = roles_data[r_idx][c_idx]
            set_cell_margins(cell, top=70, bottom=70, left=90, right=90)
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            if p.runs:
                p.runs[0].font.name = "Segoe UI"
                p.runs[0].font.size = Pt(9.5)
            if r_idx == 0:
                set_cell_background(cell, "0F172A")
                if p.runs:
                    p.runs[0].font.bold = True
                    p.runs[0].font.color.rgb = RGBColor(255, 255, 255)
            else:
                bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
                set_cell_background(cell, bg)
                if c_idx == 0 and p.runs:
                    p.runs[0].font.bold = True

    p_space = doc.add_paragraph()
    p_space.paragraph_format.space_before = Pt(10)

    # 5. DETALLE DE FASES DEL PROCESO
    h4 = doc.add_heading(level=1)
    r_h4 = h4.add_run("4. Descripción Detallada de las Fases del Proceso Operativo")
    r_h4.font.name = "Segoe UI"
    r_h4.font.size = Pt(15)
    r_h4.font.bold = True
    r_h4.font.color.rgb = RGBColor(15, 23, 42)
    h4.paragraph_format.space_before = Pt(16)
    h4.paragraph_format.space_after = Pt(8)

    phases = [
        ("Fase 0: Autenticación, Control de Acceso y Perfiles", "1E293B", [
            ("Mecanismo de Seguridad:", "Implementado mediante backend de autenticación personalizado (accounts.backends.CustomAuthBackend) que admite inicio de sesión indistinto con correo electrónico o nombre de usuario."),
            ("Control Basado en Roles (RBAC):", "Decoradores estrictos (@admin_required, @login_required, mixins por rol) que redirigen cualquier intento de acceso no autorizado al dashboard principal con mensajes flash preventivos."),
            ("Módulo de Usuarios:", "El acceso al CRUD de usuarios (/usuarios/) es exclusivo del Administrador, impidiendo escalamiento de privilegios y garantizando unicidad de correos y contraseñas seguras.")
        ]),
        ("Fase 1: Levantamiento Técnico (Site Survey) con Asistencia IA", "2563EB", [
            ("Estado Borrador:", "El técnico o proyectista crea el levantamiento registrando cliente, sitio, coordenadas GPS, tipo de servicio, requerimientos y fotos de inspección inicial."),
            ("Integración Gemini AI & Whisper:", "El módulo ai_assistant procesa audios de notas de voz capturados en sitio y refina descripciones técnicas en lenguaje estructurado y checklists de materiales."),
            ("Paso a 'En Revisión':", "Al enviarse a revisión, se activa el candado survey.is_editable(), bloqueando cualquier modificación por parte de usuarios no-administradores."),
            ("Compuerta de Validación Técnica:", "El Proyectista titular audita los requerimientos. Si detecta inconsistencias, pasa a 'Rechazado' (con observaciones detalladas de ajuste). Si es viable, pasa a 'Validado'."),
            ("Revisión Paralela de Soporte Técnico:", "El equipo de soporte técnico valida la lista de materiales sugeridos y disponibilidad de inventario."),
            ("Promoción a 'Apto para Cotizar':", "Regla de integridad estricta: un survey solo puede ser promovido a 'Apto para Cotizar' si previamente alcanzó el estado 'Validado'. Este estado lo expone formalmente al departamento comercial.")
        ]),
        ("Fase 2: Asignación Comercial y Cotización Dual-Gate", "D97706", [
            ("Asignación de Proyectos:", "El Administrador o Administrador de Ventas asigna el levantamiento apto a un cotizador específico."),
            ("Carga Comercial:", "El cotizador carga el desglose de partidas, marcas, modelos, precios unitarios, margen y archivo formal en PDF."),
            ("Gate 1 — Visto Bueno de Ingeniería:", "El Proyectista asignado verifica que los equipos presupuestados cumplan estrictamente con las necesidades del levantamiento. Si no coinciden, se emite Rechazo Técnico."),
            ("Gate 2 — Aprobación Comercial Ejecutiva:", "El Administrador evalúa la rentabilidad, margen comercial y viabilidad financiera. Solo el Admin tiene el poder de emitir la 'Aprobación Final' definitiva."),
            ("Blindaje de Confidencialidad (Vista Técnica):", "Innovación clave: Cuando un técnico asignado a campo descarga o consulta la cotización para preparar el servicio, el sistema compila la 'Vista Técnica' confidencial. Este motor purga automáticamente el 100% de precios, costos, subtotales y márgenes comerciales, dejando únicamente descripciones de ingeniería, marcas y cantidades requeridas.")
        ]),
        ("Fase 3: Despacho Logístico y Ejecución de Trabajos en Campo", "059669", [
            ("Asignación de Recursos:", "Se vincula la cuadrilla técnica responsable y el vehículo utilitario de la empresa, registrando placas, kilometraje inicial y herramientas especializadas."),
            ("Intervención en Sitio:", "La cuadrilla realiza el tendido de cableado estructurado, empalmes de fibra óptica, montaje de gabinetes, canalización, cámaras CCTV, control de acceso y enlaces inalámbricos siguiendo las directrices de la Vista Técnica autorizada.")
        ]),
        ("Fase 4: Reportes Técnicos de Servicio y Memoria Técnica de Red", "7C3AED", [
            ("Reporte Técnico Diario:", "La cuadrilla registra en la plataforma web el avance de actividades en tiempo real, enlazado directamente a la orden de trabajo."),
            ("Registro Exacto de Visitas:", "Captura de fechas, horas de inicio y fin, personal presente, cálculo automático de horas-hombre invertidas y firmas de recibido."),
            ("Consumo de Materiales:", "Registro minucioso de bobinas de cable, conectores RJ45, patch cords, taquetes y consumibles para control exacto de inventario."),
            ("Evidencia Fotográfica de Alta Calidad:", "Módulo multimedia con renderizado en modo 'contain', garantizando que las fotos de antes, durante y después se preserven en su formato nativo sin cortes involuntarios ni pérdida de encuadre."),
            ("Memoria Técnica Especializada:", "Para proyectos de redes y telecomunicaciones, se captura la arquitectura de red: direccionamiento IP (Gateway, DNS, máscaras), segmentación de VLANs, topologías físicas y lógicas, puertos de switches y fotos anotadas.")
        ]),
        ("Fase 5: Cierre Operativo, Entregables Formales y Analítica", "E11D48", [
            ("Reporte Oficial PDF:", "Generación automática del expediente formal para el cliente con logotipo corporativo, datos de la empresa, firmas de entrega/recepción y galería fotográfica completa."),
            ("Memoria Técnica Word (.docx):", "Exportación automática a formato editable Word (.docx) con carátula formal, tablas de VLANs, diagramas y arquitectura para entrega a departamentos de TI."),
            ("Monitoreo en Mapa GPS y Dashboard:", "Georreferenciación inmediata en el mapa interactivo de servicios y actualización de indicadores clave de rendimiento (KPIs), estatus de cuadrillas y flota utilitaria."),
            ("Integración API REST v1:", "Endpoints seguros bajo autenticación por token Bearer (/api/v1/) para sincronización con sistemas ERP, CRM y copias de seguridad externas."),
            ("Servicio Concluido:", "Cierre formal del folio operativo, listo para facturación comercial, auditoría técnica y activación de garantías o pólizas de soporte.")
        ])
    ]

    for p_title, p_col, p_items in phases:
        h_phase = doc.add_heading(level=2)
        r_h_phase = h_phase.add_run(p_title)
        r_h_phase.font.name = "Segoe UI"
        r_h_phase.font.size = Pt(12.5)
        r_h_phase.font.bold = True
        hex_col = RGBColor.from_string(p_col)
        r_h_phase.font.color.rgb = hex_col
        h_phase.paragraph_format.space_before = Pt(12)
        h_phase.paragraph_format.space_after = Pt(4)

        for label, desc in p_items:
            p_it = doc.add_paragraph()
            p_it.paragraph_format.left_indent = Inches(0.2)
            p_it.paragraph_format.space_after = Pt(4)
            p_it.paragraph_format.line_spacing = 1.15
            r_lbl = p_it.add_run(f"• {label} ")
            r_lbl.font.name = "Segoe UI"
            r_lbl.font.size = Pt(10)
            r_lbl.font.bold = True
            r_lbl.font.color.rgb = RGBColor(15, 23, 42)

            r_txt = p_it.add_run(desc)
            r_txt.font.name = "Segoe UI"
            r_txt.font.size = Pt(10)
            r_txt.font.color.rgb = RGBColor(51, 65, 85)

    # 6. MATRIZ DE TRANSICIÓN DE ESTADOS
    h5 = doc.add_heading(level=1)
    r_h5 = h5.add_run("5. Matriz de Transición de Estados (State Machine)")
    r_h5.font.name = "Segoe UI"
    r_h5.font.size = Pt(15)
    r_h5.font.bold = True
    r_h5.font.color.rgb = RGBColor(15, 23, 42)
    h5.paragraph_format.space_before = Pt(16)
    h5.paragraph_format.space_after = Pt(8)

    tbl_sm = doc.add_table(rows=8, cols=4)
    tbl_sm.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_sm.autofit = False

    sm_data = [
        ("Módulo", "Estado", "Condición de Entrada", "Siguiente Estado Permitido"),
        ("Site Survey", "Borrador", "Creación inicial por Técnico / Proyectista", "En Revisión"),
        ("Site Survey", "En Revisión", "Envío formal para validación técnica", "Validado / Rechazado"),
        ("Site Survey", "Rechazado", "Inconsistencias detectadas por Proyectista", "Borrador (con observaciones de ajuste)"),
        ("Site Survey", "Validado", "Aprobación técnica de factibilidad", "Apto para Cotizar"),
        ("Site Survey", "Apto para Cotizar", "Promoción formal lista para cotización", "Cotización en Carga"),
        ("Cotización", "Pendiente", "Carga de partidas y costos por Cotizador", "V.B. Proyectista / Rechazo Técnico"),
        ("Cotización", "Aprobada Admin", "V.B. Técnico + Aprobación financiera", "Ejecución (Vista Técnica Cuadrilla)")
    ]

    sm_widths = [Inches(1.5), Inches(1.6), Inches(2.1), Inches(1.6)]
    for r_idx, row in enumerate(tbl_sm.rows):
        for c_idx, cell in enumerate(row.cells):
            cell.width = sm_widths[c_idx]
            cell.text = sm_data[r_idx][c_idx]
            set_cell_margins(cell, top=70, bottom=70, left=90, right=90)
            p = cell.paragraphs[0]
            if p.runs:
                p.runs[0].font.name = "Segoe UI"
                p.runs[0].font.size = Pt(9.5)
            if r_idx == 0:
                set_cell_background(cell, "1E293B")
                if p.runs:
                    p.runs[0].font.bold = True
                    p.runs[0].font.color.rgb = RGBColor(255, 255, 255)
            else:
                bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
                set_cell_background(cell, bg)
                if c_idx == 1 and p.runs:
                    p.runs[0].font.bold = True

    doc.save(output_path)
    print(f"✅ Documento Word generado: {output_path}")
    return output_path

# ==============================================================================
# 3. GENERACIÓN DEL DOCUMENTO PDF EJECUTIVO (.PDF) VIA EDGE HEADLESS
# ==============================================================================

def create_executive_pdf(image_path="diagrama_flujo_sistema_GDS.png", output_pdf="Diagrama_de_Flujo_Sistema_GDS.pdf"):
    abs_img_url = "file:///" + os.path.abspath(image_path).replace("\\", "/")

    html_content = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Diagrama de Flujo General del Sistema GDS</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 18mm 15mm 18mm 15mm;
    @top-right {{
      content: "SISTEMA GDS — MANUAL OPERATIVO";
      font-size: 8pt;
      color: #94a3b8;
      font-family: 'Segoe UI', Tahoma, sans-serif;
    }}
    @bottom-center {{
      content: "Confidencial — GDS Control Operativo — Prohibida su reproducción";
      font-size: 8pt;
      color: #94a3b8;
      font-family: 'Segoe UI', Tahoma, sans-serif;
    }}
  }}

  body {{
    font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    color: #1e293b;
    line-height: 1.5;
    background: #ffffff;
    font-size: 10pt;
    margin: 0;
    padding: 0;
  }}

  .header-box {{
    border-bottom: 2px solid #e2e8f0;
    padding-bottom: 12px;
    margin-bottom: 20px;
  }}

  .badge-system {{
    display: inline-block;
    background: #2563eb;
    color: #ffffff;
    font-size: 8pt;
    font-weight: 700;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    padding: 3px 8px;
    border-radius: 4px;
    margin-bottom: 6px;
  }}

  h1 {{
    font-size: 20pt;
    font-weight: 800;
    color: #0f172a;
    margin: 4px 0 6px 0;
    line-height: 1.2;
  }}

  .subtitle {{
    font-size: 9.5pt;
    color: #475569;
    margin: 0;
  }}

  h2 {{
    font-size: 13pt;
    font-weight: 700;
    color: #0f172a;
    border-bottom: 1.5px solid #cbd5e1;
    padding-bottom: 4px;
    margin-top: 24px;
    margin-bottom: 10px;
    page-break-after: avoid;
  }}

  h3 {{
    font-size: 11pt;
    font-weight: 700;
    color: #1e293b;
    margin-top: 14px;
    margin-bottom: 6px;
    page-break-after: avoid;
  }}

  p {{
    margin: 0 0 10px 0;
    text-align: justify;
  }}

  .lead {{
    font-size: 10pt;
    color: #334155;
    line-height: 1.6;
  }}

  /* Diagram container */
  .diagram-container {{
    text-align: center;
    margin: 15px 0 20px 0;
    page-break-inside: avoid;
  }}

  .diagram-container img {{
    max-width: 100%;
    height: auto;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.1);
  }}

  .diagram-caption {{
    font-size: 8.5pt;
    color: #64748b;
    font-style: italic;
    margin-top: 6px;
  }}

  /* Tables */
  table {{
    width: 100%;
    border-collapse: collapse;
    margin: 12px 0 18px 0;
    font-size: 9pt;
    page-break-inside: avoid;
  }}

  th {{
    background: #0f172a;
    color: #ffffff;
    font-weight: 700;
    text-align: left;
    padding: 8px 10px;
    border: 1px solid #0f172a;
  }}

  td {{
    padding: 7px 10px;
    border: 1px solid #cbd5e1;
    vertical-align: top;
  }}

  tr:nth-child(even) {{
    background: #f8fafc;
  }}

  .role-name {{
    font-weight: 700;
    color: #0f172a;
    white-space: nowrap;
  }}

  .phase-card {{
    background: #f8fafc;
    border-left: 4px solid #2563eb;
    border-radius: 4px;
    padding: 8px 12px;
    margin-bottom: 10px;
    page-break-inside: avoid;
  }}

  .phase-title {{
    font-size: 10pt;
    font-weight: 700;
    color: #0f172a;
    margin-bottom: 4px;
  }}

  ul {{
    margin: 4px 0 6px 18px;
    padding: 0;
  }}

  li {{
    margin-bottom: 3px;
    color: #334155;
  }}

  li strong {{
    color: #0f172a;
  }}

  .page-break {{
    page-break-before: always;
  }}
</style>
</head>
<body>

  <div class="header-box">
    <span class="badge-system">SISTEMA GDS — PLATAFORMA INTEGRAL</span>
    <h1>DIAGRAMA DE FLUJO GENERAL DEL SISTEMA GDS</h1>
    <p class="subtitle">Ciclo Operativo Completo de Inicio a Fin: Matriz de Roles &bull; Site Survey con IA &bull; Cotización Dual-Gate &bull; Despacho Logístico &bull; Reportes Técnicos &bull; Memoria de Red &bull; Entregables y GPS</p>
  </div>

  <h2>1. Resumen Ejecutivo de la Arquitectura</h2>
  <p class="lead">
    El <strong>Sistema GDS</strong> es una solución integral desarrollada en <strong>Django y MySQL</strong> diseñada para controlar con precisión quirúrjica el ciclo de vida de proyectos de telecomunicaciones, enlaces inalámbricos, cableado estructurado, fibra óptica, CCTV y sistemas de seguridad electrónica. Su diseño elimina la tradicional brecha entre las cuadrillas técnicas en sitio, los proyectistas de ingeniería, la mesa de cotización comercial y la dirección ejecutiva, estableciendo compuertas estrictas de validación y un blindaje total de información financiera.
  </p>

  <h2>2. Matriz Exhaustiva de Roles Operativos y Capacidades</h2>
  <p>Cada usuario en el Sistema GDS opera bajo un modelo de control de acceso basado en roles (RBAC) con responsabilidades estrictamente delimitadas de inicio a fin:</p>

  <table>
    <thead>
      <tr>
        <th style="width: 20%;">Rol del Sistema</th>
        <th style="width: 32%;">Alcance y Competencias</th>
        <th style="width: 48%;">Capacidades y Restricciones Específicas</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td class="role-name">Administrador<br><small style="color:#64748b;">(admin)</small></td>
        <td>Control ejecutivo, financiero y administrativo total.</td>
        <td>
          &bull; Acceso irrestricto a todos los módulos y dashboards.<br>
          &bull; Gestión de usuarios (<code>/usuarios/</code>): creación, roles y contraseñas.<br>
          &bull; <strong>Gate 2:</strong> Aprobación Comercial y Financiera final de cotizaciones.<br>
          &bull; Borrado exclusivo de reportes y surveys.<br>
          &bull; Capacidad de modificación (override) sin bloqueo de estado.
        </td>
      </tr>
      <tr>
        <td class="role-name">Admin de Ventas<br><small style="color:#64748b;">(admin_ventas)</small></td>
        <td>Gestión comercial y asignación de prospectos.</td>
        <td>
          &bull; Asignación de surveys aptos a cotizadores específicos.<br>
          &bull; Monitoreo de cotizaciones en proceso y seguimiento de ventas.<br>
          &bull; Visualización de márgenes y totales cotizados.<br>
          &bull; Restringido para borrar datos o editar usuarios.
        </td>
      </tr>
      <tr>
        <td class="role-name">Proyectista<br><small style="color:#64748b;">(proyectistas)</small></td>
        <td>Ingeniería, dimensionamiento y factibilidad técnica.</td>
        <td>
          &bull; Creación y edición de Site Surveys con asistencia IA.<br>
          &bull; Envío a revisión técnica y compuerta de validación técnica.<br>
          &bull; Promoción de levantamientos al estatus <strong>Apto para Cotizar</strong>.<br>
          &bull; <strong>Gate 1:</strong> Visto Bueno Técnico en cotizaciones.<br>
          &bull; Elaboración de Memorias Técnicas de red (VLANs, IPs, topología).
        </td>
      </tr>
      <tr>
        <td class="role-name">Cotizador<br><small style="color:#64748b;">(cotizadores)</small></td>
        <td>Presupuestación comercial y costeo con proveedores.</td>
        <td>
          &bull; Acceso a surveys en estatus 'Apto para Cotizar' o asignados.<br>
          &bull; Carga de partidas, precios unitarios, margen y propuesta en PDF.<br>
          &bull; Recepción de observaciones en rechazo técnico o comercial.<br>
          &bull; Restringido para modificar el levantamiento técnico original.
        </td>
      </tr>
      <tr>
        <td class="role-name">Técnico<br><small style="color:#64748b;">(tecnicos)</small></td>
        <td>Operación en sitio, levantamiento y ejecución de campo.</td>
        <td>
          &bull; Levantamiento inicial en campo con soporte de notas de voz IA.<br>
          &bull; Consulta de la <strong>Vista Técnica</strong> confidencial (0% precios / costos).<br>
          &bull; Registro diario de Reportes Técnicos, visitas y horas-hombre.<br>
          &bull; Descargo de materiales y consumibles de almacén.<br>
          &bull; Fotografías de evidencia en modo <code>contain</code> (sin recortes).
        </td>
      </tr>
      <tr>
        <td class="role-name">Soporte Técnico<br><small style="color:#64748b;">(soporte_tecnico)</small></td>
        <td>Control de calidad y revisión de materiales.</td>
        <td>
          &bull; Validación en paralelo de lista de materiales y equipos propuestos.<br>
          &bull; Verificación de compatibilidad técnica y disponibilidad en almacén.<br>
          &bull; Adjunto de diagramas y especificaciones de red.<br>
          &bull; Monitoreo de cuadrillas y avance de servicios desde el dashboard.
        </td>
      </tr>
      <tr>
        <td class="role-name">Cliente<br><small style="color:#64748b;">(cliente)</small></td>
        <td>Receptor formal de los entregables del servicio.</td>
        <td>
          &bull; Visualización del estado de sus órdenes de trabajo autorizadas.<br>
          &bull; Descarga de entregables oficiales aprobados: Reporte PDF y Memoria DOCX.
        </td>
      </tr>
    </tbody>
  </table>

  <div class="page-break"></div>

  <h2>3. Mapa Visual de Procesos (Diagrama de Flujo General)</h2>
  <p>Diagrama integral de arquitectura y ciclo operativo en 6 fases sucesivas:</p>

  <div class="diagram-container">
    <img src="{abs_img_url}" alt="Diagrama de Flujo General del Sistema GDS">
    <div class="diagram-caption">Figura 1: Arquitectura Operativa y Flujo de Procesos del Sistema GDS (Fases 0 a 5).</div>
  </div>

  <div class="page-break"></div>

  <h2>4. Descripción Detallada de las Fases del Proceso</h2>

  <div class="phase-card" style="border-left-color: #1e293b;">
    <div class="phase-title">Fase 0: Autenticación, Control de Acceso y Perfiles</div>
    <ul>
      <li><strong>Autenticación Híbrida:</strong> Soporta inicio de sesión mediante correo electrónico o nombre de usuario indistintamente.</li>
      <li><strong>Control Basado en Roles (RBAC):</strong> Decoradores estrictos impiden cualquier acción no autorizada redirigiendo al dashboard.</li>
      <li><strong>Módulo de Usuarios:</strong> Exclusivo del Administrador (<code>/usuarios/</code>), garantizando correos obligatorios y contraseñas seguras.</li>
    </ul>
  </div>

  <div class="phase-card" style="border-left-color: #2563eb;">
    <div class="phase-title">Fase 1: Levantamiento Técnico (Site Survey) con Asistencia IA</div>
    <ul>
      <li><strong>Estado Borrador:</strong> Captura en campo de cliente, dirección GPS, requerimientos técnicos y fotos preliminares.</li>
      <li><strong>Asistente IA (Gemini / Whisper):</strong> Transcripción de audios de voz y estructuración de listas de materiales sugeridos.</li>
      <li><strong>En Revisión y Bloqueo:</strong> Al enviarse a revisión, se activa el bloqueo <code>is_editable()</code> para proteger los datos.</li>
      <li><strong>Compuerta Técnica:</strong> El Proyectista evalúa la factibilidad. Si es viable pasa a <em>Validado</em>; si no, a <em>Rechazado</em> para corrección.</li>
      <li><strong>Revisión Paralela:</strong> Soporte Técnico audita los materiales y equipos propuestos.</li>
      <li><strong>Promoción a Apto:</strong> Un survey validado es promovido a <em>Apto para Cotizar</em>, liberándolo formalmente a ventas.</li>
    </ul>
  </div>

  <div class="phase-card" style="border-left-color: #d97706;">
    <div class="phase-title">Fase 2: Asignación Comercial y Cotización Dual-Gate</div>
    <ul>
      <li><strong>Asignación Comercial:</strong> El Administrador o Administrador de Ventas asigna el survey apto a un cotizador.</li>
      <li><strong>Carga de Partidas:</strong> El Cotizador captura partidas, modelos, costos, margen y adjunta la cotización formal en PDF.</li>
      <li><strong>Gate 1 (Visto Bueno Proyectista):</strong> Ingeniería audita que las partidas coincidan con el levantamiento técnico.</li>
      <li><strong>Gate 2 (Aprobación Admin):</strong> El Administrador evalúa rentabilidad y emite la aprobación final ejecutiva.</li>
      <li><strong>Blindaje de Confidencialidad:</strong> El sistema genera la <em>Vista Técnica</em> para la cuadrilla, purgando el 100% de precios y márgenes.</li>
    </ul>
  </div>

  <div class="phase-card" style="border-left-color: #059669;">
    <div class="phase-title">Fase 3: Despacho Logístico y Operación en Campo</div>
    <ul>
      <li><strong>Despacho y Flota:</strong> Asignación de vehículo utilitario de la empresa, registro de placas, kilometraje y cuadrilla responsable.</li>
      <li><strong>Operación en Sitio:</strong> Ejecución de canalización, cableado estructurado, fibra óptica, racks y cámaras guiados por la Vista Técnica.</li>
    </ul>
  </div>

  <div class="phase-card" style="border-left-color: #7c3aed;">
    <div class="phase-title">Fase 4: Documentación, Reportes Técnicos y Memoria de Red</div>
    <ul>
      <li><strong>Reporte Técnico Diario:</strong> Documentación del avance diario directamente vinculado a la orden de servicio.</li>
      <li><strong>Registro de Visitas:</strong> Captura de horas de entrada/salida, cálculo de horas-hombre y firmas digitales de recibido.</li>
      <li><strong>Control de Materiales:</strong> Descargo riguroso de bobinas de cable, conectores, patch cords y accesorios de almacén.</li>
      <li><strong>Evidencia Fotográfica HD:</strong> Fotos de antes, durante y después en modo <code>contain</code> (sin recortes involuntarios).</li>
      <li><strong>Memoria Técnica:</strong> Captura de direccionamiento IP, gateways, segmentación de VLANs y topología física/lógica.</li>
    </ul>
  </div>

  <div class="phase-card" style="border-left-color: #e11d48;">
    <div class="phase-title">Fase 5: Cierre Operativo, Entregables Oficiales y Analítica</div>
    <ul>
      <li><strong>Reporte Oficial PDF:</strong> Expediente formal para el cliente con carátula, galería fotográfica y firmas digitales.</li>
      <li><strong>Memoria Técnica DOCX:</strong> Documento editable de arquitectura de red para el departamento de TI del cliente.</li>
      <li><strong>Monitoreo GPS y KPIs:</strong> Georreferenciación en mapa web en tiempo real y métricas de avance de proyectos.</li>
      <li><strong>Integración API REST v1:</strong> Sincronización segura mediante token Bearer con sistemas ERP y CRM.</li>
      <li><strong>Servicio Concluido:</strong> Cierre de expediente, liberación de facturación comercial y activación de garantías.</li>
    </ul>
  </div>

  <h2>5. Matriz de Estados de Levantamientos y Cotizaciones</h2>
  <table>
    <thead>
      <tr>
        <th>Módulo</th>
        <th>Estado</th>
        <th>Condición de Entrada</th>
        <th>Siguiente Estado Permitido</th>
      </tr>
    </thead>
    <tbody>
      <tr>
        <td>Site Survey</td>
        <td><strong>Borrador</strong></td>
        <td>Creación inicial por Técnico o Proyectista</td>
        <td>En Revisión</td>
      </tr>
      <tr>
        <td>Site Survey</td>
        <td><strong>En Revisión</strong></td>
        <td>Envío formal para validación de ingeniería</td>
        <td>Validado / Rechazado</td>
      </tr>
      <tr>
        <td>Site Survey</td>
        <td><strong>Rechazado</strong></td>
        <td>Inconsistencias detectadas por Proyectista</td>
        <td>Borrador (con observaciones)</td>
      </tr>
      <tr>
        <td>Site Survey</td>
        <td><strong>Validado</strong></td>
        <td>Aprobación técnica de factibilidad</td>
        <td>Apto para Cotizar</td>
      </tr>
      <tr>
        <td>Site Survey</td>
        <td><strong>Apto para Cotizar</strong></td>
        <td>Promoción formal lista para comercial</td>
        <td>Cotización en Carga</td>
      </tr>
      <tr>
        <td>Cotización</td>
        <td><strong>Pendiente</strong></td>
        <td>Carga de partidas y costos por Cotizador</td>
        <td>V.B. Proyectista (Gate 1) / Rechazo</td>
      </tr>
      <tr>
        <td>Cotización</td>
        <td><strong>Aprobada Admin</strong></td>
        <td>V.B. Técnico + Aprobación financiera final</td>
        <td>Ejecución (Vista Técnica Cuadrilla)</td>
      </tr>
    </tbody>
  </table>

</body>
</html>
"""

    html_path = os.path.abspath("temp_diagrama_flujo.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_content)

    edge_path = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
    file_url = "file:///" + html_path.replace("\\", "/")
    abs_output_pdf = os.path.abspath(output_pdf)

    cmd = [
        edge_path,
        "--headless",
        "--disable-gpu",
        "--no-pdf-header-footer",
        f"--print-to-pdf={abs_output_pdf}",
        file_url
    ]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if os.path.exists(html_path):
        os.remove(html_path)

    if os.path.exists(abs_output_pdf):
        print(f"✅ Documento PDF Ejecutivo generado: {abs_output_pdf} ({os.path.getsize(abs_output_pdf)} bytes)")
    else:
        print(f"❌ Error al generar PDF con Edge: returncode={res.returncode}")

    return abs_output_pdf

# ==============================================================================
# MAIN EXECUTION
# ==============================================================================

if __name__ == "__main__":
    print("\nIniciando generación de entregables del Diagrama de Flujo del Sistema GDS...")
    img_path, pdf_diag = create_flowchart_image("diagrama_flujo_sistema_GDS.png")
    docx_path = create_word_document(img_path, "Diagrama_de_Flujo_Sistema_GDS.docx")
    exec_pdf = create_executive_pdf(img_path, "Diagrama_de_Flujo_Sistema_GDS.pdf")
    print("\n✨ Todos los entregables generados exitosamente:")
    print(f" 1. Imagen PNG: {img_path}")
    print(f" 2. Diagrama PDF: {pdf_diag}")
    print(f" 3. Documento Word: {docx_path}")
    print(f" 4. Documento PDF Ejecutivo: {exec_pdf}\n")
