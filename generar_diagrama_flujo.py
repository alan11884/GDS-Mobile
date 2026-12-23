import os
import sys
from PIL import Image, ImageDraw, ImageFont
import docx
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

# Configurar salida UTF-8
if sys.stdout:
    sys.stdout.reconfigure(encoding='utf-8')

# -------------------------------------------------------------
# 1. GENERACIÓN DEL DIAGRAMA DE FLUJO EN IMAGEN PNG (ALTA RESOLUCIÓN)
# -------------------------------------------------------------

def create_flowchart_image(output_path="diagrama_flujo_sistema_GDS.png"):
    W = 1800
    H = 2950
    img = Image.new("RGB", (W, H), "#F8FAFC")
    draw = ImageDraw.Draw(img)

    # Cargar tipografías del sistema
    try:
        font_title = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 36)
        font_subtitle = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 17)
        font_sec_title = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 20)
        font_card_title = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 17)
        font_card_sub = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 13)
        font_badge = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 11)
        font_arrow = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 12)
    except Exception:
        font_title = ImageFont.load_default()
        font_subtitle = font_sec_title = font_card_title = font_card_sub = font_badge = font_arrow = font_title

    # Funciones auxiliares de dibujo
    def draw_badge(x, y, text, bg, fg="#FFFFFF"):
        bbox = font_badge.getbbox(text)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        pad_x = 8
        pad_y = 4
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
        cur_y = y + 10
        if badge_txt:
            _, bh = draw_badge(x + 12, cur_y, badge_txt, badge_bg, fg=badge_fg)
            cur_y += bh + 8
        else:
            cur_y += 4

        # Título
        draw.text((x + 12, cur_y), title, font=font_card_title, fill="#0F172A")
        cur_y += 24

        # Líneas descriptivas
        for line in lines:
            draw.text((x + 12, cur_y), line, font=font_card_sub, fill="#475569")
            cur_y += 18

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

    # ------------------ ENCABEZADO ------------------
    draw.rectangle([0, 0, W, 120], fill="#0F172A")
    draw.text((60, 25), "SISTEMA GDS — DIAGRAMA DE FLUJO GENERAL", font=font_title, fill="#FFFFFF")
    draw.text((60, 75), "Ciclo Operativo Integral: Roles  →  Site Survey (IA)  →  Cotización (Dual-Gate)  →  Ejecución  →  Reportes  →  Entregables & GPS", font=font_subtitle, fill="#94A3B8")

    left_m = 60
    right_m = W - 60
    content_w = right_m - left_m

    # ------------------ SECCIÓN 0: ROLES Y PERMISOS ------------------
    s0_top = 145
    s0_h = 205
    draw.rounded_rectangle([left_m, s0_top, right_m, s0_top + s0_h], radius=10, fill="#F1F5F9", outline="#CBD5E1", width=2)
    # Título sección
    draw.rounded_rectangle([left_m, s0_top, right_m, s0_top + 40], radius=10, fill="#334155")
    draw.rectangle([left_m, s0_top + 25, right_m, s0_top + 40], fill="#334155")
    draw.text((left_m + 20, s0_top + 10), "0. CONTROL DE ACCESO Y MATRIZ DE ROLES OPERATIVOS", font=font_sec_title, fill="#FFFFFF")

    # 5 Tarjetas de roles
    roles = [
        ("ADMINISTRADOR", "#1E293B", "Control total", ["Aprobación comercial final", "Gestión de usuarios y logs", "Borrado exclusivo reportes"]),
        ("PROYECTISTA", "#2563EB", "Ingeniería y diseño", ["Levantamientos y diagramas", "Validación técnica survey", "Visto bueno N1 cotización"]),
        ("COTIZADOR", "#D97706", "Comercial / Ventas", ["Detección surveys aptos", "Carga desglose y costos", "Gestión de partidas"]),
        ("TÉCNICO", "#059669", "Operación de campo", ["Levantamiento en sitio", "Ejecución de servicios", "Reportes, visitas y fotos"]),
        ("SOPORTE TÉCNICO", "#7C3AED", "Supervisión", ["Revisión de calidad", "Adjuntos de diagramas", "Monitoreo en dashboard"]),
    ]
    role_w = (content_w - 30 - 4 * 15) // 5
    r_x = left_m + 15
    for r_title, r_color, r_sub, r_lines in roles:
        draw_card(r_x, s0_top + 50, role_w, 135, r_title, r_color, r_sub, r_lines, "#CBD5E1", bg_col="#FFFFFF")
        r_x += role_w + 15

    # Flecha hacia Sección 1
    draw_arrow_down(W // 2, s0_top + s0_h, s0_top + s0_h + 30, color="#2563EB")

    # ------------------ SECCIÓN 1: SITE SURVEY ------------------
    s1_top = s0_top + s0_h + 35
    s1_h = 470
    draw.rounded_rectangle([left_m, s1_top, right_m, s1_top + s1_h], radius=10, fill="#EFF6FF", outline="#93C5FD", width=2)
    # Título sección
    draw.rounded_rectangle([left_m, s1_top, right_m, s1_top + 40], radius=10, fill="#2563EB")
    draw.rectangle([left_m, s1_top + 25, right_m, s1_top + 40], fill="#2563EB")
    draw.text((left_m + 20, s1_top + 10), "1. FASE DE LEVANTAMIENTO TÉCNICO (SITE SURVEY) CON ASISTENCIA IA", font=font_sec_title, fill="#FFFFFF")

    # Fila 1: Borrador -> Asistencia IA -> En Revisión
    card_y = s1_top + 55
    cw1 = 490
    gap1 = (content_w - 40 - 3 * cw1) // 2

    # Card 1: Creación
    c1_x = left_m + 20
    draw_card(c1_x, card_y, cw1, 125, "ESTADO: BORRADOR", "#2563EB", "Creación de Levantamiento",
              ["Técnico o Proyectista en campo captura datos,", "cliente, dirección GPS, requerimientos y fotos preliminares."], "#93C5FD")

    # Card 2: IA
    c2_x = c1_x + cw1 + gap1
    draw_card(c2_x, card_y, cw1, 125, "ASISTENTE IA (GEMINI)", "#6366F1", "Refinamiento de Información",
              ["Transcripción de audios de levantamiento y notas de voz,", "refinado inteligente de requerimientos y checklist de trabajo."], "#818CF8", bg_col="#EEF2FF")

    # Card 3: En Revisión
    c3_x = c2_x + cw1 + gap1
    draw_card(c3_x, card_y, cw1, 125, "ESTADO: EN REVISIÓN", "#0284C7", "Envío a Revisión y Bloqueo",
              ["Bloqueo automático de edición para no-administradores.", "Pasa formalmente a bandeja de validación técnica."], "#38BDF8")

    # Flechas fila 1
    draw_arrow_right(c1_x + cw1, c2_x - 10, card_y + 62, color="#2563EB")
    draw_arrow_right(c2_x + cw1, c3_x - 10, card_y + 62, color="#0284C7")

    # Flecha bajando desde Card 3 a Decisión Técnica
    dec_y = card_y + 165
    draw_arrow_down(c3_x + cw1 // 2, card_y + 125, dec_y - 10, color="#0284C7")

    # Decisión Técnica (Card en c3_x)
    draw_card(c3_x, dec_y, cw1, 110, "EVALUACIÓN TÉCNICA", "#7C3AED", "¿Cumple Especificaciones?",
              ["Proyectista o Admin audita alcance técnico,", "fotos preliminares y lista de materiales."], "#C4B5FD", bg_col="#FAF5FF")

    # Ramas de decisión:
    # Rama NO: Hacia la izquierda -> Rechazado
    rech_x = c1_x + 120
    rech_w = cw1 + 100
    draw_card(rech_x, dec_y, rech_w, 110, "ESTADO: RECHAZADO", "#DC2626", "Corrección Requerida",
              ["Devuelto a estado Borrador con observaciones de ajuste.", "El personal técnico corrige la información en sitio."], "#FCA5A5", bg_col="#FEF2F2")

    draw_arrow_left(c3_x, rech_x + rech_w + 10, dec_y + 55, color="#DC2626", label="NO (Observaciones)", label_bg="#FEE2E2")
    # Retorno de Rechazado a Borrador (línea quebrada hacia arriba)
    draw.line([(rech_x + rech_w // 2, dec_y), (rech_x + rech_w // 2, card_y + 145), (c1_x + cw1 // 2, card_y + 145), (c1_x + cw1 // 2, card_y + 130)], fill="#DC2626", width=2)
    draw.polygon([(c1_x + cw1 // 2, card_y + 125), (c1_x + cw1 // 2 - 5, card_y + 133), (c1_x + cw1 // 2 + 5, card_y + 133)], fill="#DC2626")

    # Rama SÍ: Hacia abajo -> Validado -> Apto para Cotizar
    val_y = dec_y + 140
    val_w = 400
    val_x = c3_x + (cw1 - val_w) // 2
    draw_card(val_x, val_y, val_w, 90, "ESTADO: VALIDADO", "#059669", "Levantamiento Validado",
              ["Alcance y factibilidad técnica aprobados."], "#6EE7B7", bg_col="#ECFDF5")
    draw_arrow_down(c3_x + cw1 // 2, dec_y + 110, val_y - 10, color="#059669", label="SÍ (Aprobado)", label_bg="#D1FAE5")

    # Apto para Cotizar a la izquierda de Validado
    apto_x = c2_x - 30
    apto_w = 440
    draw_card(apto_x, val_y, apto_w, 90, "ESTADO: APTO PARA COTIZAR", "#16A34A", "Liberado para Cotización",
              ["Survey desbloqueado para área comercial."], "#86EFAC", bg_col="#F0FDF4")
    draw_arrow_left(val_x, apto_x + apto_w + 10, val_y + 45, color="#16A34A", label="Promover a Apto", label_bg="#DCFCE7")

    # ------------------ SECCIÓN 2: COTIZACIÓN (DUAL-GATE) ------------------
    s2_top = s1_top + s1_h + 35
    s2_h = 475
    draw.rounded_rectangle([left_m, s2_top, right_m, s2_top + s2_h], radius=10, fill="#FFFBEB", outline="#FDE68A", width=2)
    # Título sección
    draw.rounded_rectangle([left_m, s2_top, right_m, s2_top + 40], radius=10, fill="#D97706")
    draw.rectangle([left_m, s2_top + 25, right_m, s2_top + 40], fill="#D97706")
    draw.text((left_m + 20, s2_top + 10), "2. FASE DE COTIZACIÓN Y VALIDACIÓN FINANCIERA (DUAL-GATE)", font=font_sec_title, fill="#FFFFFF")

    # Fila 1: Carga -> Gate 1 (Proyectista) -> Gate 2 (Admin)
    c2_card_y = s2_top + 55
    cw2 = 490
    gap2 = (content_w - 40 - 3 * cw2) // 2

    # Card 1: Carga
    q1_x = left_m + 20
    draw_card(q1_x, c2_card_y, cw2, 125, "ESTADO: PENDIENTE", "#D97706", "Carga de Cotización Comercial",
              ["Cotizador vincula survey apto, sube archivo,", "desglose de equipos, partidas y precios unitarios."], "#FDE68A")

    # Flecha desde Apto para Cotizar hacia Carga de Cotización Comercial
    draw.line([(apto_x + apto_w // 2, val_y + 90), (apto_x + apto_w // 2, s1_top + s1_h + 15), (q1_x + cw2 // 2, s1_top + s1_h + 15), (q1_x + cw2 // 2, c2_card_y - 10)], fill="#D97706", width=2)
    draw.polygon([(q1_x + cw2 // 2, c2_card_y - 2), (q1_x + cw2 // 2 - 6, c2_card_y - 10), (q1_x + cw2 // 2 + 6, c2_card_y - 10)], fill="#D97706")

    # Gate 1: Proyectista
    q2_x = q1_x + cw2 + gap2
    draw_card(q2_x, c2_card_y, cw2, 125, "GATE 1: REVISIÓN TÉCNICA", "#7C3AED", "Visto Bueno Proyectista",
              ["¿Partidas y modelos coinciden con levantamiento?", "Validación de compatibilidad y marcas."], "#DDD6FE", bg_col="#FAF5FF")

    # Gate 2: Admin
    q3_x = q2_x + cw2 + gap2
    draw_card(q3_x, c2_card_y, cw2, 125, "GATE 2: REVISIÓN COMERCIAL", "#1E293B", "Aprobación Final Administrador",
              ["¿Margen comercial, costos y condiciones viables?", "Aprobación ejecutiva definitiva de la empresa."], "#CBD5E1")

    # Flechas Fila 1
    draw_arrow_right(q1_x + cw2, q2_x - 10, c2_card_y + 62, color="#D97706")
    draw_arrow_right(q2_x + cw2, q3_x - 10, c2_card_y + 62, color="#059669", label="V.B. Técnico", label_bg="#D1FAE5")

    # Rechazos en Fila 2 debajo de cada Gate
    rech_gate_y = c2_card_y + 160
    rech_w2 = cw2

    # Rechazo Proyectista
    draw_card(q2_x, rech_gate_y, rech_w2, 105, "RECHAZO TÉCNICO", "#DC2626", "Corrección Técnica",
              ["Observaciones sobre modelos o marcas.", "Devuelto al cotizador para ajuste."], "#FCA5A5", bg_col="#FEF2F2")
    draw_arrow_down(q2_x + cw2 // 2, c2_card_y + 125, rech_gate_y - 10, color="#DC2626", label="No cumple", label_bg="#FEE2E2")
    # Retorno de Rechazo Técnico a Carga de Cotización
    draw.line([(q2_x, rech_gate_y + 52), (q1_x + cw2 // 2, rech_gate_y + 52), (q1_x + cw2 // 2, c2_card_y + 130)], fill="#DC2626", width=2)
    draw.polygon([(q1_x + cw2 // 2, c2_card_y + 125), (q1_x + cw2 // 2 - 5, c2_card_y + 133), (q1_x + cw2 // 2 + 5, c2_card_y + 133)], fill="#DC2626")

    # Rechazo Admin
    draw_card(q3_x, rech_gate_y, rech_w2, 105, "RECHAZO ADMINISTRATIVO", "#DC2626", "Ajuste Comercial",
              ["Ajuste de margen de utilidad o descuentos.", "Devuelto para corrección financiera."], "#FCA5A5", bg_col="#FEF2F2")
    draw_arrow_down(q3_x + cw2 // 2, c2_card_y + 125, rech_gate_y - 10, color="#DC2626", label="No rentable", label_bg="#FEE2E2")

    # Aprobación Definitiva y Blindaje de Confidencialidad
    aprob_y = rech_gate_y + 135
    aprob_w = 480
    aprob_x = q3_x + (cw2 - aprob_w) // 2
    draw_card(aprob_x, aprob_y, aprob_w, 100, "ESTADO: VALIDADA ADMIN", "#059669", "Cotización Aprobada Final",
              ["Autorizada para compra de material y asignación.", "Folio comercial liberado para ejecución."], "#6EE7B7", bg_col="#ECFDF5")
    # Flecha bajando desde Gate 2 a Aprobada Final
    draw.line([(q3_x + cw2 - 40, c2_card_y + 125), (q3_x + cw2 - 40, aprob_y - 10)], fill="#059669", width=2)
    draw.polygon([(q3_x + cw2 - 40, aprob_y - 2), (q3_x + cw2 - 46, aprob_y - 10), (q3_x + cw2 - 34, aprob_y - 10)], fill="#059669")

    # Blindaje Confidencial a la izquierda de Aprobada Final
    blind_x = q1_x + 80
    blind_w = 840
    draw_card(blind_x, aprob_y, blind_w, 100, "BLINDAJE DE SEGURIDAD FINANCIERA", "#2563EB", "Generación de Vista Técnica para Cuadrilla",
              ["El sistema enmascara y elimina automáticamente el 100% de precios, costos y márgenes.", "El personal técnico en campo solo visualiza cantidades, marcas y especificaciones de instalación."], "#93C5FD", bg_col="#EFF6FF")
    draw_arrow_left(aprob_x, blind_x + blind_w + 10, aprob_y + 50, color="#2563EB", label="Filtro confidencial", label_bg="#DBEAFE")

    # ------------------ SECCIÓN 3: EJECUCIÓN EN CAMPO ------------------
    s3_top = s2_top + s2_h + 35
    s3_h = 245
    draw.rounded_rectangle([left_m, s3_top, right_m, s3_top + s3_h], radius=10, fill="#F0FDF4", outline="#86EFAC", width=2)
    # Título sección
    draw.rounded_rectangle([left_m, s3_top, right_m, s3_top + 40], radius=10, fill="#059669")
    draw.rectangle([left_m, s3_top + 25, right_m, s3_top + 40], fill="#059669")
    draw.text((left_m + 20, s3_top + 10), "3. FASE DE DESPACHO LOGÍSTICO Y OPERACIÓN EN CAMPO", font=font_sec_title, fill="#FFFFFF")

    card_y3 = s3_top + 55
    cw3 = (content_w - 40 - 20) // 2

    # Card Despacho
    d1_x = left_m + 20
    draw_card(d1_x, card_y3, cw3, 125, "LOGÍSTICA Y FLOTA", "#047857", "Despacho y Asignación de Cuadrilla",
              ["Asignación de vehículo utilitario, placas y kilometraje inicial.", "Designación de técnicos responsables del servicio."], "#A7F3D0")

    # Flecha bajando desde Blindaje Confidencial hacia Despacho
    draw_arrow_down(d1_x + cw3 // 2, aprob_y + 100, card_y3 - 10, color="#059669")

    # Card Operación
    d2_x = d1_x + cw3 + 20
    draw_card(d2_x, card_y3, cw3, 125, "OPERACIÓN TÉCNICA", "#065F46", "Ejecución de Trabajos en Sitio",
              ["Instalación física según la Vista Técnica (cableado, fibra, CCTV, racks).", "Resolución de incidencias y configuración de equipos activos."], "#A7F3D0")

    draw_arrow_right(d1_x + cw3, d2_x - 10, card_y3 + 62, color="#059669")

    # Flecha bajando a Fase 4 desde centro
    draw_arrow_down(W // 2, s3_top + s3_h, s3_top + s3_h + 30, color="#7C3AED")

    # ------------------ SECCIÓN 4: REPORTES TÉCNICOS Y MEMORIA ------------------
    s4_top = s3_top + s3_h + 35
    s4_h = 390
    draw.rounded_rectangle([left_m, s4_top, right_m, s4_top + s4_h], radius=10, fill="#FAF5FF", outline="#DDD6FE", width=2)
    # Título sección
    draw.rounded_rectangle([left_m, s4_top, right_m, s4_top + 40], radius=10, fill="#7C3AED")
    draw.rectangle([left_m, s4_top + 25, right_m, s4_top + 40], fill="#7C3AED")
    draw.text((left_m + 20, s4_top + 10), "4. FASE DE DOCUMENTACIÓN, REPORTE TÉCNICO Y MEMORIA DE RED", font=font_sec_title, fill="#FFFFFF")

    # Reporte Central
    rep_w = 760
    rep_x = (W - rep_w) // 2
    rep_y = s4_top + 55
    draw_card(rep_x, rep_y, rep_w, 105, "DOCUMENTACIÓN DIARIA", "#7C3AED", "Creación del Reporte Técnico de Servicio",
              ["El técnico documenta la intervención directamente vinculada al Site Survey y orden de trabajo.", "Captura de actividades realizadas, avance de proyecto y observaciones técnicas."], "#DDD6FE")

    # 3 Cajas en paralelo debajo del reporte
    rep_sub_y = rep_y + 140
    cw4 = (content_w - 40 - 2 * 20) // 3

    # Visitas
    v1_x = left_m + 20
    draw_card(v1_x, rep_sub_y, cw4, 120, "CONTROL DE TIEMPOS", "#6366F1", "Registro de Visitas",
              ["Horas de entrada y salida exactas.", "Personal técnico presente en sitio.", "Cálculo de horas hombre invertidas."], "#C7D2FE")

    # Materiales
    v2_x = v1_x + cw4 + 20
    draw_card(v2_x, rep_sub_y, cw4, 120, "CONTROL DE CONSUMIBLES", "#8B5CF6", "Registro de Materiales",
              ["Piezas y consumibles utilizados.", "Metros de cable, conectores y parches.", "Descargo contra inventario operativo."], "#DDD6FE")

    # Fotos
    v3_x = v2_x + cw4 + 20
    draw_card(v3_x, rep_sub_y, cw4, 120, "EVIDENCIA FOTOGRÁFICA", "#A855F7", "Fotografías en Modo 'Contain'",
              ["Fotos de antes, durante y después.", "Sin recortes involuntarios (modo contain).", "Preservación de alta resolución."], "#E9D5FF")

    # Árbol de flechas desde el reporte central hacia las 3 cajas
    rep_mid_x = W // 2
    trunk_y = rep_y + 120
    draw.line([(rep_mid_x, rep_y + 105), (rep_mid_x, trunk_y)], fill="#7C3AED", width=2)
    draw.line([(v1_x + cw4 // 2, trunk_y), (v3_x + cw4 // 2, trunk_y)], fill="#7C3AED", width=2)

    draw_arrow_down(v1_x + cw4 // 2, trunk_y, rep_sub_y - 10, color="#6366F1")
    draw_arrow_down(v2_x + cw4 // 2, trunk_y, rep_sub_y - 10, color="#8B5CF6")
    draw_arrow_down(v3_x + cw4 // 2, trunk_y, rep_sub_y - 10, color="#A855F7")

    # Flecha bajando hacia Fase 5
    draw_arrow_down(W // 2, s4_top + s4_h, s4_top + s4_h + 30, color="#E11D48")

    # ------------------ SECCIÓN 5: ENTREGABLES Y CIERRE ------------------
    s5_top = s4_top + s4_h + 35
    s5_h = 390
    draw.rounded_rectangle([left_m, s5_top, right_m, s5_top + s5_h], radius=10, fill="#FFF1F2", outline="#FECDD3", width=2)
    # Título sección
    draw.rounded_rectangle([left_m, s5_top, right_m, s5_top + 40], radius=10, fill="#E11D48")
    draw.rectangle([left_m, s5_top + 25, right_m, s5_top + 40], fill="#E11D48")
    draw.text((left_m + 20, s5_top + 10), "5. FASE DE ENTREGABLES FORMALES, MONITOREO Y CIERRE OPERATIVO", font=font_sec_title, fill="#FFFFFF")

    # 4 Entregables
    card_y5 = s5_top + 55
    cw5 = (content_w - 40 - 3 * 15) // 4

    # Entregable 1: PDF Oficial
    e1_x = left_m + 20
    draw_card(e1_x, card_y5, cw5, 135, "DOCUMENTO PDF", "#BE123C", "Reporte Oficial PDF",
              ["Documento formal para cliente.", "Fotografías integrales contain.", "Firmas de recibido y entrega."], "#FECDD3")

    # Entregable 2: Memoria Word
    e2_x = e1_x + cw5 + 15
    draw_card(e2_x, card_y5, cw5, 135, "ENTREGABLE DOCX", "#2563EB", "Memoria Técnica Word",
              ["Generación en formato editable.", "Direccionamiento IP y VLANs.", "Topología y fotos anotadas."], "#BFDBFE")

    # Entregable 3: Mapa GPS
    e3_x = e2_x + cw5 + 15
    draw_card(e3_x, card_y5, cw5, 135, "MONITOREO GPS", "#059669", "Mapa de Servicios y KPIs",
              ["Georreferenciación en mapa web.", "Métricas de avance y vehículos.", "Filtros por cliente y fecha."], "#A7F3D0")

    # Entregable 4: API Externa
    e4_x = e3_x + cw5 + 15
    draw_card(e4_x, card_y5, cw5, 135, "INTEGRACIÓN REST", "#475569", "API Externa (v1)",
              ["Sincronización vía Bearer token.", "Exportación a ERP/CRM externo.", "Respaldos y auditoría de datos."], "#CBD5E1")

    # NODO FINAL: SERVICIO CONCLUIDO Y ENTREGADO
    fin_y = card_y5 + 175
    fin_w = 950
    fin_x = (W - fin_w) // 2
    fin_h = 105

    draw.rounded_rectangle([fin_x + 3, fin_y + 3, fin_x + fin_w + 3, fin_y + fin_h + 3], radius=25, fill="#CBD5E1")
    draw.rounded_rectangle([fin_x, fin_y, fin_x + fin_w, fin_y + fin_h], radius=25, fill="#0F172A", outline="#38BDF8", width=3)

    final_title = "SERVICIO CONCLUIDO Y EXPEDIENTE CERRADO"
    bbox_fin1 = font_sec_title.getbbox(final_title)
    t1_w = bbox_fin1[2] - bbox_fin1[0]
    draw.text((fin_x + (fin_w - t1_w) // 2, fin_y + 22), final_title, font=font_sec_title, fill="#38BDF8")

    sub_fin = "Expediente integral completo: Levantamiento auditado, Cotización respaldada, Cuadrilla registrada y Entregables oficiales emitidos."
    bbox_fin2 = font_card_sub.getbbox(sub_fin)
    t2_w = bbox_fin2[2] - bbox_fin2[0]
    draw.text((fin_x + (fin_w - t2_w) // 2, fin_y + 60), sub_fin, font=font_card_sub, fill="#F8FAFC")

    # Flechas desde las 4 tarjetas hacia el nodo final
    draw_arrow_down(e1_x + cw5 // 2, card_y5 + 135, fin_y - 10, color="#BE123C")
    draw_arrow_down(e2_x + cw5 // 2, card_y5 + 135, fin_y - 10, color="#2563EB")
    draw_arrow_down(e3_x + cw5 // 2, card_y5 + 135, fin_y - 10, color="#059669")
    draw_arrow_down(e4_x + cw5 // 2, card_y5 + 135, fin_y - 10, color="#475569")

    # Guardar imagen
    img.save(output_path, "PNG", optimize=True)
    print(f" Imagen guardada exitosamente: {output_path} ({W}x{H} px)")
    return output_path

# -------------------------------------------------------------
# 2. GENERACIÓN DEL DOCUMENTO WORD PROFESIONAL (.DOCX)
# -------------------------------------------------------------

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

    # Configuración de márgenes de página
    sections = doc.sections
    for s in sections:
        s.top_margin = Inches(0.8)
        s.bottom_margin = Inches(0.8)
        s.left_margin = Inches(0.8)
        s.right_margin = Inches(0.8)

    # Estilos de encabezado y pie de página
    header = sections[0].header
    p_hdr = header.paragraphs[0]
    p_hdr.text = "SISTEMA GDS | MANUAL DE ARQUITECTURA Y FLUJO OPERATIVO"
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

    # 1. ENCABEZADO PRINCIPAL / PORTADA ELEGANTE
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
    run_sub = p_sub.add_run("Ciclo Operativo Completo: Levantamiento (Site Survey con IA) → Cotización Dual-Gate → Despacho Logístico → Reportes Técnicos y Memoria de Red → Entregables Oficiales y Monitoreo GPS")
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
        "El Sistema GDS es una plataforma integral desarrollada en Django y MySQL para gobernar con precisión "
        "quirúrgica el ciclo de vida de los servicios de telecomunicaciones, infraestructura de red, seguridad "
        "electrónica e instalaciones técnicas. Su arquitectura resuelve la desconexión tradicional entre el "
        "personal de campo, los diseñadores de soluciones (proyectistas) y la dirección comercial/administrativa, "
        "garantizando la trazabilidad absoluta desde la inspección inicial hasta la entrega final al cliente."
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
        "A continuación se presenta el mapa visual de procesos del Sistema GDS en alta resolución, ilustrando las 5 fases "
        "operativas, compuertas de decisión técnica y financiera, blindajes de confidencialidad y entregables formales:"
    )
    r_diag_desc.font.name = "Segoe UI"
    r_diag_desc.font.size = Pt(10.5)

    # Insertar imagen centrada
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
        r_cap = p_cap.add_run("Figura 1: Diagrama de Flujo Integral del Sistema GDS (Fases 0 a 5).")
        r_cap.font.name = "Segoe UI"
        r_cap.font.size = Pt(9)
        r_cap.font.italic = True
        r_cap.font.color.rgb = RGBColor(100, 116, 139)

    # 4. MATRIZ DE ROLES Y RESPONSABILIDADES
    h3 = doc.add_heading(level=1)
    r_h3 = h3.add_run("3. Matriz de Roles y Responsabilidades")
    r_h3.font.name = "Segoe UI"
    r_h3.font.size = Pt(15)
    r_h3.font.bold = True
    r_h3.font.color.rgb = RGBColor(15, 23, 42)
    h3.paragraph_format.space_before = Pt(16)
    h3.paragraph_format.space_after = Pt(8)

    tbl_roles = doc.add_table(rows=6, cols=3)
    tbl_roles.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl_roles.autofit = False

    roles_data = [
        ("Rol del Sistema", "Enfoque y Competencia Principal", "Permisos y Restricciones Clave"),
        ("Administrador (admin)", "Control ejecutivo y financiero integral", "Acceso total, gestión de usuarios (/usuarios/), aprobación comercial final (Gate 2), borrado exclusivo de reportes y surveys."),
        ("Proyectista (proyectistas)", "Ingeniería, dimensionamiento y factibilidad", "Creación de levantamientos, validación técnica de surveys, aprobación técnica de cotizaciones (Gate 1), redacción de Memorias Técnicas."),
        ("Cotizador (cotizadores)", "Presupuestación comercial y proveedores", "Visualización de surveys aptos, carga de cotizaciones con partidas, costos y márgenes comerciales. Restringido para ver reportes ajenos."),
        ("Técnico (tecnicos)", "Operación e instalación física en sitio", "Levantamiento de campo con IA, captura de reportes diarios, visitas, materiales y fotos HD. Visualización EXCLUSIVA de Vista Técnica confidencial (sin precios)."),
        ("Soporte Técnico (soporte_tecnico)", "Control de calidad y seguimiento", "Supervisión de cuadrillas, adjunto de diagramas de red y fotografías técnicas, monitoreo en tiempo real desde el mapa y dashboard."),
    ]

    col_widths = [Inches(1.8), Inches(2.2), Inches(2.8)]
    for r_idx, row in enumerate(tbl_roles.rows):
        for c_idx, cell in enumerate(row.cells):
            cell.width = col_widths[c_idx]
            cell.text = roles_data[r_idx][c_idx]
            set_cell_margins(cell, top=80, bottom=80, left=100, right=100)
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
    r_h4 = h4.add_run("4. Descripción Detallada de las Fases del Proceso")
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
            ("Módulo de Usuarios:", "El acceso al CRUD de usuarios (/usuarios/) es exclusivo del Administrador, impidiendo escalamiento de privilegios.")
        ]),
        ("Fase 1: Levantamiento Técnico (Site Survey) con Asistencia IA", "2563EB", [
            ("Estado Borrador:", "El técnico o proyectista crea el levantamiento registrando cliente, sitio, coordenadas GPS, tipo de servicio, requerimientos y fotos de inspección inicial."),
            ("Integración Gemini AI:", "El módulo ai_assistant procesa audios de notas de voz capturados en sitio y refina descripciones técnicas en lenguaje estructurado y checklists de trabajo."),
            ("Paso a 'En Revisión':", "Al enviarse a revisión, se activa el candado survey.is_editable(), bloqueando cualquier modificación por parte de usuarios no-administradores."),
            ("Compuerta de Validación Técnica:", "El Proyectista titular audita los requerimientos. Si detecta inconsistencias, pasa a 'Rechazado' (con observaciones detalladas de ajuste). Si es viable, pasa a 'Validado'."),
            ("Promoción a 'Apto para Cotizar':", "Regla de integridad estricta: un survey solo puede ser promovido a 'Apto para Cotizar' si previamente alcanzó el estado 'Validado'. Este estado lo expone formalmente al departamento comercial.")
        ]),
        ("Fase 2: Cotización y Validación Financiera Dual-Gate", "D97706", [
            ("Detección de Proyectos Aptos:", "El cotizador visualiza el listado de levantamientos con estatus 'Apto para Cotizar' y carga el desglose de partidas, marcas, modelos, precios unitarios y archivo soporte."),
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
            ("Registro Exacto de Visitas:", "Captura de fechas, horas de inicio y fin, personal presente y cálculo automático de horas-hombre invertidas."),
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

    # 6. MATRIZ DE TRANSICIÓN DE ESTADOS (STATE MACHINE)
    h5 = doc.add_heading(level=1)
    r_h5 = h5.add_run("5. Matriz de Estados de Levantamientos y Cotizaciones")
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
        ("Site Survey", "En Revisión", "Envío para validación técnica", "Validado / Rechazado"),
        ("Site Survey", "Rechazado", "Inconsistencias detectadas por Proyectista", "Borrador (con observaciones)"),
        ("Site Survey", "Validado", "Aprobación técnica de factibilidad", "Apto para Cotizar"),
        ("Site Survey", "Apto para Cotizar", "Survey validado listo para cotizador", "Cotización en Carga"),
        ("Cotización", "Pendiente", "Carga de archivo comercial y partidas", "Aprobada Proy / Rechazada"),
        ("Cotización", "Aprobada Admin", "Visto bueno técnico + Aprobación financiera", "Ejecución (Vista Técnica)")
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

    # 7. CONCLUSIÓN Y BENEFICIOS OPERATIVOS
    h6 = doc.add_heading(level=1)
    r_h6 = h6.add_run("6. Beneficios Operativos y Blindaje del Negocio")
    r_h6.font.name = "Segoe UI"
    r_h6.font.size = Pt(15)
    r_h6.font.bold = True
    r_h6.font.color.rgb = RGBColor(15, 23, 42)
    h6.paragraph_format.space_before = Pt(16)
    h6.paragraph_format.space_after = Pt(8)

    p_ben = doc.add_paragraph()
    p_ben.paragraph_format.space_after = Pt(8)
    p_ben.paragraph_format.line_spacing = 1.15
    r_ben = p_ben.add_run(
        "La implementación estructurada del flujo de procesos del Sistema GDS aporta ventajas competitivas contundentes:\n"
        "1. Cero Errores de Alcance: Al no permitir cotizar ningún proyecto sin un levantamiento previo validado por ingeniería, se erradican los sobrecostos y cotizaciones a ciegas.\n"
        "2. Confidencialidad Blindada: La cuadrilla técnica se concentra en la correcta instalación de equipos sin conocer márgenes comerciales ni precios finales del cliente.\n"
        "3. Trazabilidad Fotográfica Inmutable: Las evidencias en modo contain evitan recortes de fotos críticas en auditorías de entrega.\n"
        "4. Reducción de Tiempos Administrativos: Generación automática de documentos oficiales en PDF y DOCX listos para entrega inmediata al cliente final."
    )
    r_ben.font.name = "Segoe UI"
    r_ben.font.size = Pt(10)
    r_ben.font.color.rgb = RGBColor(51, 65, 85)

    doc.save(output_path)
    print(f" Documento Word guardado exitosamente: {output_path}")
    return output_path

if __name__ == "__main__":
    img_file = create_flowchart_image("diagrama_flujo_sistema_GDS.png")
    doc_file = create_word_document(img_file, "Diagrama_de_Flujo_Sistema_GDS.docx")
    print("\n Proceso completado con éxito.")
