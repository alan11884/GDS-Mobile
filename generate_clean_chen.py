import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Ellipse
import numpy as np

def generate_clean_chen():
    # Dimensiones equilibradas para que al verse en pantalla o Word se lea TODO perfectamente
    # Usamos 30x20 pulgadas a 200 DPI -> 6000 x 4000 px, pero con fuentes GRANDES (11 a 22 pt)
    fig = plt.figure(figsize=(32, 22), dpi=220)
    ax = fig.add_subplot(111)
    
    # Coordenadas 0..320 en X, 0..220 en Y
    ax.set_xlim(0, 320)
    ax.set_ylim(0, 220)
    ax.axis('off')

    fig.patch.set_facecolor('#FFFFFF')
    ax.set_facecolor('#FFFFFF')

    # Encabezado
    ax.text(160, 212, "DIAGRAMA ENTIDAD - RELACIÓN (MODELO DE PETER CHEN)",
            fontsize=24, fontweight='heavy', ha='center', va='center', color='#0F172A', fontfamily='sans-serif')
    ax.text(160, 206, "SISTEMA GDS • MODELADO CONCEPTUAL DE BASE DE DATOS",
            fontsize=13, fontweight='bold', ha='center', va='center', color='#475569', fontfamily='sans-serif')

    LINE_COLOR = '#0F172A'

    # 1. Dibujar Entidad
    def draw_entity(cx, cy, w, h, name, is_weak=False):
        # Rectángulo exterior
        rect = Rectangle((cx - w/2, cy - h/2), w, h, facecolor='#FFFFFF', edgecolor=LINE_COLOR, lw=2.2, zorder=4)
        ax.add_patch(rect)
        if is_weak:
            gap = 1.4
            rect_in = Rectangle((cx - w/2 + gap, cy - h/2 + gap), w - 2*gap, h - 2*gap,
                                facecolor='none', edgecolor=LINE_COLOR, lw=1.6, zorder=5)
            ax.add_patch(rect_in)
        ax.text(cx, cy, name, fontsize=12, fontweight='bold', ha='center', va='center',
                color='#0F172A', zorder=6, fontfamily='sans-serif')

    # 2. Dibujar Relación (Rombo)
    def draw_relationship(cx, cy, rw, rh, name, is_weak=False):
        pts = np.array([
            [cx, cy + rh/2],
            [cx + rw/2, cy],
            [cx, cy - rh/2],
            [cx - rw/2, cy]
        ])
        poly = Polygon(pts, closed=True, facecolor='#FFFFFF', edgecolor=LINE_COLOR, lw=2.2, zorder=4)
        ax.add_patch(poly)
        if is_weak:
            gap_w, gap_h = 1.8, 1.2
            pts_in = np.array([
                [cx, cy + (rh/2 - gap_h)],
                [cx + (rw/2 - gap_w), cy],
                [cx, cy - (rh/2 - gap_h)],
                [cx - (rw/2 - gap_w), cy]
            ])
            poly_in = Polygon(pts_in, closed=True, facecolor='none', edgecolor=LINE_COLOR, lw=1.6, zorder=5)
            ax.add_patch(poly_in)
        ax.text(cx, cy, name, fontsize=10.5, fontweight='bold', ha='center', va='center',
                color='#0F172A', zorder=6, fontfamily='sans-serif')

    # 3. Dibujar Atributo (Óvalo)
    def draw_attr(cx, cy, w, h, name, ent_cx, ent_cy, is_pk=False, is_derived=False):
        # Línea hacia la entidad
        ax.plot([cx, ent_cx], [cy, ent_cy], color=LINE_COLOR, lw=1.4, zorder=2)
        # Elipse
        ls = '--' if is_derived else '-'
        ell = Ellipse((cx, cy), w, h, facecolor='#FFFFFF', edgecolor=LINE_COLOR, lw=1.6, ls=ls, zorder=4)
        ax.add_patch(ell)
        # Texto
        ax.text(cx, cy, name, fontsize=10, ha='center', va='center',
                color='#0F172A', zorder=6, fontfamily='sans-serif')
        if is_pk:
            # Subrayar clave primaria
            uw = len(name) * 0.72
            ax.plot([cx - uw/2, cx + uw/2], [cy - h*0.26, cy - h*0.26], color='#0F172A', lw=1.8, zorder=7)

    # 4. Dibujar Conector de Relación con Cardinalidad
    def draw_rel_line(p_ent, p_rel, card="1", is_total=False):
        x1, y1 = p_ent
        x2, y2 = p_rel
        if not is_total:
            ax.plot([x1, x2], [y1, y2], color=LINE_COLOR, lw=2.0, zorder=3)
        else:
            # Línea doble para participación total
            dx = x2 - x1
            dy = y2 - y1
            dist = np.hypot(dx, dy)
            if dist > 0:
                off = 0.65
                ox = -dy / dist * off
                oy = dx / dist * off
                ax.plot([x1 + ox, x2 + ox], [y1 + oy, y2 + oy], color=LINE_COLOR, lw=1.5, zorder=3)
                ax.plot([x1 - ox, x2 - ox], [y1 - oy, y2 - oy], color=LINE_COLOR, lw=1.5, zorder=3)
        # Etiqueta de cardinalidad en grande y legible cerca de la entidad
        if card:
            tx = x1 + (x2 - x1) * 0.28
            ty = y1 + (y2 - y1) * 0.28
            ax.text(tx, ty + 1.2, card, fontsize=12, fontweight='heavy', ha='center', va='center',
                    color='#1D4ED8', zorder=7,
                    bbox=dict(boxstyle="square,pad=0.2", fc='#FFFFFF', ec='none'))

    # ================= POSICIONAMIENTO DE ENTIDADES =================
    # Dimensiones estándar de entidades: 30x12
    # Dimensiones estándar de rombos: 22x12
    # Dimensiones estándar de atributos: 14x7

    # 1. CLIENTE (Arriba Centro)
    E_CLI = (160, 185)
    draw_entity(E_CLI[0], E_CLI[1], 30, 12, "CLIENTE")
    draw_attr(128, 198, 14, 7, "id", E_CLI[0], E_CLI[1], is_pk=True)
    draw_attr(148, 201, 15, 7, "nombre", E_CLI[0], E_CLI[1])
    draw_attr(172, 201, 16, 7, "contacto", E_CLI[0], E_CLI[1])
    draw_attr(192, 198, 15, 7, "telefono", E_CLI[0], E_CLI[1])
    draw_attr(194, 182, 14, 7, "ciudad", E_CLI[0], E_CLI[1])

    # 2. SITE_SURVEY (Centro de la arquitectura)
    E_SURV = (160, 130)
    draw_entity(E_SURV[0], E_SURV[1], 34, 14, "SITE_SURVEY")
    draw_attr(120, 145, 14, 7, "id", E_SURV[0], E_SURV[1], is_pk=True)
    draw_attr(120, 133, 16, 7, "titulo", E_SURV[0], E_SURV[1])
    draw_attr(122, 121, 14, 7, "fecha", E_SURV[0], E_SURV[1])
    draw_attr(132, 110, 15, 7, "status", E_SURV[0], E_SURV[1])
    draw_attr(188, 110, 18, 7, "materiales", E_SURV[0], E_SURV[1])
    draw_attr(198, 121, 18, 7, "dias_activo", E_SURV[0], E_SURV[1], is_derived=True)

    # 3. USUARIO (Lado Izquierdo Centro)
    E_USR = (55, 130)
    draw_entity(E_USR[0], E_USR[1], 32, 14, "USUARIO")
    draw_attr(25, 152, 14, 7, "id", E_USR[0], E_USR[1], is_pk=True)
    draw_attr(45, 156, 15, 7, "nombre", E_USR[0], E_USR[1])
    draw_attr(65, 156, 15, 7, "email", E_USR[0], E_USR[1], is_pk=True)
    draw_attr(85, 152, 14, 7, "rol", E_USR[0], E_USR[1])
    draw_attr(22, 137, 14, 7, "password", E_USR[0], E_USR[1])
    draw_attr(22, 123, 14, 7, "is_active", E_USR[0], E_USR[1])

    # 4. COTIZACION (Abajo Izquierda)
    E_COT = (95, 60)
    draw_entity(E_COT[0], E_COT[1], 32, 13, "COTIZACION")
    draw_attr(65, 45, 14, 7, "id", E_COT[0], E_COT[1], is_pk=True)
    draw_attr(85, 40, 14, 7, "monto", E_COT[0], E_COT[1])
    draw_attr(105, 40, 15, 7, "status", E_COT[0], E_COT[1])
    draw_attr(125, 45, 16, 7, "archivo_pdf", E_COT[0], E_COT[1])

    # 5. REPORTE (Lado Derecho Centro)
    E_REP = (245, 130)
    draw_entity(E_REP[0], E_REP[1], 32, 14, "REPORTE")
    draw_attr(225, 152, 14, 7, "id", E_REP[0], E_REP[1], is_pk=True)
    draw_attr(245, 156, 14, 7, "fecha", E_REP[0], E_REP[1])
    draw_attr(265, 156, 16, 7, "servicio", E_REP[0], E_REP[1])
    draw_attr(285, 152, 15, 7, "solucion", E_REP[0], E_REP[1])

    # 6. MEMORIA_TECNICA (Arriba Derecha, 1:1 con Reporte)
    E_MEM = (275, 185)
    draw_entity(E_MEM[0], E_MEM[1], 34, 13, "MEMORIA_TECNICA")
    draw_attr(255, 201, 14, 7, "id", E_MEM[0], E_MEM[1], is_pk=True)
    draw_attr(275, 203, 16, 7, "proyecto", E_MEM[0], E_MEM[1])
    draw_attr(295, 201, 16, 7, "objetivo", E_MEM[0], E_MEM[1])
    draw_attr(304, 185, 18, 7, "inventario", E_MEM[0], E_MEM[1])

    # 7. VEHICULO (Extremo Derecho)
    E_VEH = (295, 80)
    draw_entity(E_VEH[0], E_VEH[1], 28, 12, "VEHICULO")
    draw_attr(280, 62, 14, 7, "id", E_VEH[0], E_VEH[1], is_pk=True)
    draw_attr(300, 60, 15, 7, "nombre", E_VEH[0], E_VEH[1])
    draw_attr(312, 75, 14, 7, "placas", E_VEH[0], E_VEH[1])

    # 8. GUIA_TECNICA (Arriba Izquierda)
    E_GUIA = (45, 185)
    draw_entity(E_GUIA[0], E_GUIA[1], 30, 12, "GUIA_TECNICA")
    draw_attr(18, 198, 14, 7, "id", E_GUIA[0], E_GUIA[1], is_pk=True)
    draw_attr(38, 203, 14, 7, "key", E_GUIA[0], E_GUIA[1], is_pk=True)
    draw_attr(58, 203, 15, 7, "nombre", E_GUIA[0], E_GUIA[1])
    draw_attr(78, 198, 14, 7, "icono", E_GUIA[0], E_GUIA[1])

    # 9. NOTIFICACION (Abajo Izquierda Extremo)
    E_NOT = (35, 75)
    draw_entity(E_NOT[0], E_NOT[1], 30, 12, "NOTIFICACION")
    draw_attr(12, 60, 14, 7, "id", E_NOT[0], E_NOT[1], is_pk=True)
    draw_attr(30, 52, 15, 7, "titulo", E_NOT[0], E_NOT[1])
    draw_attr(50, 52, 15, 7, "mensaje", E_NOT[0], E_NOT[1])
    draw_attr(60, 68, 14, 7, "leido", E_NOT[0], E_NOT[1])

    # ================= ENTIDADES DÉBILES =================
    # 10. FOTO_SURVEY (Débil subordinada a Site Survey)
    E_FOT_S = (145, 75)
    draw_entity(E_FOT_S[0], E_FOT_S[1], 26, 11, "FOTO_SURVEY", is_weak=True)
    draw_attr(132, 58, 13, 6.5, "id_foto", E_FOT_S[0], E_FOT_S[1], is_pk=True)
    draw_attr(150, 56, 13, 6.5, "path", E_FOT_S[0], E_FOT_S[1])
    draw_attr(165, 64, 15, 6.5, "categoria", E_FOT_S[0], E_FOT_S[1])

    # 11. DIAGRAMA_SURVEY (Débil subordinada a Site Survey)
    E_DIA_S = (185, 75)
    draw_entity(E_DIA_S[0], E_DIA_S[1], 26, 11, "PLANO_SURVEY", is_weak=True)
    draw_attr(175, 58, 13, 6.5, "id_plano", E_DIA_S[0], E_DIA_S[1], is_pk=True)
    draw_attr(192, 56, 13, 6.5, "origen", E_DIA_S[0], E_DIA_S[1])
    draw_attr(206, 64, 14, 6.5, "archivo", E_DIA_S[0], E_DIA_S[1])

    # 12. FOTO_REPORTE (Débil subordinada a Reporte)
    E_FOT_R = (225, 75)
    draw_entity(E_FOT_R[0], E_FOT_R[1], 26, 11, "FOTO_REPORTE", is_weak=True)
    draw_attr(215, 58, 13, 6.5, "id_foto", E_FOT_R[0], E_FOT_R[1], is_pk=True)
    draw_attr(232, 56, 13, 6.5, "path", E_FOT_R[0], E_FOT_R[1])
    draw_attr(244, 64, 16, 6.5, "descripcion", E_FOT_R[0], E_FOT_R[1])

    # 13. MATERIAL_REPORTE (Débil subordinada a Reporte)
    E_MAT_R = (260, 75)
    draw_entity(E_MAT_R[0], E_MAT_R[1], 26, 11, "MAT_REPORTE", is_weak=True)
    draw_attr(252, 58, 13, 6.5, "id_mat", E_MAT_R[0], E_MAT_R[1], is_pk=True)
    draw_attr(268, 56, 14, 6.5, "nombre", E_MAT_R[0], E_MAT_R[1])
    draw_attr(280, 64, 14, 6.5, "cantidad", E_MAT_R[0], E_MAT_R[1])


    # ================= RELACIONES (ROMBOS) =================
    # 1. CLIENTE - SOLICITA - SITE_SURVEY
    R_SOL = (160, 158)
    draw_relationship(R_SOL[0], R_SOL[1], 22, 11, "SOLICITA")
    draw_rel_line((E_CLI[0], E_CLI[1] - 6), (R_SOL[0], R_SOL[1] + 5.5), card="1")
    draw_rel_line((E_SURV[0], E_SURV[1] + 7), (R_SOL[0], R_SOL[1] - 5.5), card="N", is_total=True)

    # 2. USUARIO - VALIDA - SITE_SURVEY
    R_VAL = (108, 130)
    draw_relationship(R_VAL[0], R_VAL[1], 22, 11, "VALIDA")
    draw_rel_line((E_USR[0] + 16, E_USR[1]), (R_VAL[0] - 11, R_VAL[1]), card="1")
    draw_rel_line((E_SURV[0] - 17, E_SURV[1]), (R_VAL[0] + 11, R_VAL[1]), card="N")

    # 3. SITE_SURVEY - ORIGINA - COTIZACION
    R_ORI = (128, 95)
    draw_relationship(R_ORI[0], R_ORI[1], 22, 11, "ORIGINA")
    draw_rel_line((E_SURV[0] - 12, E_SURV[1] - 7), (R_ORI[0] + 8, R_ORI[1] + 5), card="1")
    draw_rel_line((E_COT[0] + 10, E_COT[1] + 6.5), (R_ORI[0] - 8, R_ORI[1] - 5), card="N", is_total=True)

    # 4. USUARIO - ELABORA - COTIZACION
    R_ELA = (75, 95)
    draw_relationship(R_ELA[0], R_ELA[1], 22, 11, "ELABORA")
    draw_rel_line((E_USR[0] + 8, E_USR[1] - 7), (R_ELA[0] - 8, R_ELA[1] + 5), card="1")
    draw_rel_line((E_COT[0] - 8, E_COT[1] + 6.5), (R_ELA[0] + 8, R_ELA[1] - 5), card="N")

    # 5. SITE_SURVEY - DERIVA_EN - REPORTE
    R_DER = (202, 130)
    draw_relationship(R_DER[0], R_DER[1], 23, 11, "DERIVA_EN")
    draw_rel_line((E_SURV[0] + 17, E_SURV[1]), (R_DER[0] - 11.5, R_DER[1]), card="1")
    draw_rel_line((E_REP[0] - 16, E_REP[1]), (R_DER[0] + 11.5, R_DER[1]), card="N")

    # 6. REPORTE - DOCUMENTA - MEMORIA_TECNICA (1 a 1)
    R_DOC = (260, 160)
    draw_relationship(R_DOC[0], R_DOC[1], 23, 11, "DOCUMENTA")
    draw_rel_line((E_REP[0] + 8, E_REP[1] + 7), (R_DOC[0] - 8, R_DOC[1] - 5), card="1")
    draw_rel_line((E_MEM[0] - 8, E_MEM[1] - 6.5), (R_DOC[0] + 8, R_DOC[1] + 5), card="1", is_total=True)

    # 7. VEHICULO - ASIGNADO_A - REPORTE
    R_ASG = (270, 105)
    draw_relationship(R_ASG[0], R_ASG[1], 23, 11, "ASIGNADO_A")
    draw_rel_line((E_VEH[0] - 14, E_VEH[1] + 5), (R_ASG[0] + 10, R_ASG[1] - 5), card="1")
    draw_rel_line((E_REP[0] + 10, E_REP[1] - 7), (R_ASG[0] - 10, R_ASG[1] + 5), card="N")

    # 8. USUARIO - CREA - GUIA_TECNICA
    R_CRE = (50, 160)
    draw_relationship(R_CRE[0], R_CRE[1], 20, 10, "CREA")
    draw_rel_line((E_USR[0], E_USR[1] + 7), (R_CRE[0], R_CRE[1] - 5), card="1")
    draw_rel_line((E_GUIA[0], E_GUIA[1] - 6), (R_CRE[0], R_CRE[1] + 5), card="N")

    # 9. USUARIO - RECIBE - NOTIFICACION
    R_REC = (45, 102)
    draw_relationship(R_REC[0], R_REC[1], 20, 10, "RECIBE")
    draw_rel_line((E_USR[0] - 6, E_USR[1] - 7), (R_REC[0] + 4, R_REC[1] + 5), card="1")
    draw_rel_line((E_NOT[0] + 6, E_NOT[1] + 6), (R_REC[0] - 4, R_REC[1] - 5), card="N", is_total=True)

    # 10. RELACIONES IDENTIFICADORAS DE ENTIDADES DÉBILES (DOBLE ROMBO)
    # Site Survey -> Foto Survey
    R_FOTS = (152, 102)
    draw_relationship(R_FOTS[0], R_FOTS[1], 20, 10, "CONTIENE", is_weak=True)
    draw_rel_line((E_SURV[0] - 6, E_SURV[1] - 7), (R_FOTS[0], R_FOTS[1] + 5), card="1")
    draw_rel_line((E_FOT_S[0], E_FOT_S[1] + 5.5), (R_FOTS[0], R_FOTS[1] - 5), card="N", is_total=True)

    # Site Survey -> Plano Survey
    R_DIAS = (175, 102)
    draw_relationship(R_DIAS[0], R_DIAS[1], 20, 10, "INCLUYE", is_weak=True)
    draw_rel_line((E_SURV[0] + 6, E_SURV[1] - 7), (R_DIAS[0], R_DIAS[1] + 5), card="1")
    draw_rel_line((E_DIA_S[0], E_DIA_S[1] + 5.5), (R_DIAS[0], R_DIAS[1] - 5), card="N", is_total=True)

    # Reporte -> Foto Reporte
    R_FOTR = (235, 102)
    draw_relationship(R_FOTR[0], R_FOTR[1], 20, 10, "TIENE_FOTO", is_weak=True)
    draw_rel_line((E_REP[0] - 6, E_REP[1] - 7), (R_FOTR[0], R_FOTR[1] + 5), card="1")
    draw_rel_line((E_FOT_R[0], E_FOT_R[1] + 5.5), (R_FOTR[0], R_FOTR[1] - 5), card="N", is_total=True)

    # Reporte -> Material Reporte
    R_MATR = (255, 102)
    draw_relationship(R_MATR[0], R_MATR[1], 20, 10, "CONSUME", is_weak=True)
    draw_rel_line((E_REP[0] + 6, E_REP[1] - 7), (R_MATR[0], R_MATR[1] + 5), card="1")
    draw_rel_line((E_MAT_R[0], E_MAT_R[1] + 5.5), (R_MATR[0], R_MATR[1] - 5), card="N", is_total=True)


    # ================= CUADRO DE LEYENDA (SIMBOLOGÍA DE CHEN) =================
    leg = Rectangle((15, 10), 290, 20, facecolor='#F8FAFC', edgecolor='#64748B', lw=1.6, zorder=2)
    ax.add_patch(leg)
    ax.text(160, 25, "CONVENCIONES FORMALES DE PETER CHEN (NOTACIÓN ER)",
            fontsize=12, fontweight='heavy', ha='center', va='center', color='#0F172A')

    # Ejemplos en leyenda
    # 1. Entidad Fuerte
    r1 = Rectangle((25, 14), 18, 7, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6)
    ax.add_patch(r1)
    ax.text(34, 17.5, "ENTIDAD", fontsize=8.5, fontweight='bold', ha='center', va='center')
    ax.text(34, 12, "Entidad Fuerte", fontsize=8, ha='center', color='#475569')

    # 2. Entidad Débil
    r2 = Rectangle((60, 14), 18, 7, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6)
    ax.add_patch(r2)
    r2_in = Rectangle((61.2, 15), 15.6, 5, facecolor='none', edgecolor='#0F172A', lw=1.2)
    ax.add_patch(r2_in)
    ax.text(69, 17.5, "DÉBIL", fontsize=8.5, fontweight='bold', ha='center', va='center')
    ax.text(69, 12, "Entidad Débil", fontsize=8, ha='center', color='#475569')

    # 3. Relación
    pts_rel = np.array([[105, 21], [114, 17.5], [105, 14], [96, 17.5]])
    poly_rel = Polygon(pts_rel, closed=True, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6)
    ax.add_patch(poly_rel)
    ax.text(105, 17.5, "RELACIÓN", fontsize=7.5, fontweight='bold', ha='center', va='center')
    ax.text(105, 12, "Relación Regular", fontsize=8, ha='center', color='#475569')

    # 4. Relación Débil
    pts_reld = np.array([[138, 21], [147, 17.5], [138, 14], [129, 17.5]])
    poly_reld = Polygon(pts_reld, closed=True, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6)
    ax.add_patch(poly_reld)
    pts_reldi = np.array([[138, 19.8], [144.5, 17.5], [138, 15.2], [131.5, 17.5]])
    poly_reldi = Polygon(pts_reldi, closed=True, facecolor='none', edgecolor='#0F172A', lw=1.2)
    ax.add_patch(poly_reldi)
    ax.text(138, 17.5, "IDENTIF.", fontsize=7, fontweight='bold', ha='center', va='center')
    ax.text(138, 12, "Rel. Identificadora", fontsize=8, ha='center', color='#475569')

    # 5. Atributo
    e1 = Ellipse((172, 17.5), 14, 6.5, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.5)
    ax.add_patch(e1)
    ax.text(172, 17.5, "Atributo", fontsize=8, ha='center', va='center')
    ax.text(172, 12, "Atributo Simple", fontsize=8, ha='center', color='#475569')

    # 6. Clave Primaria
    e2 = Ellipse((205, 17.5), 14, 6.5, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.5)
    ax.add_patch(e2)
    ax.text(205, 17.5, "clave_id", fontsize=8, ha='center', va='center')
    ax.plot([201, 209], [15.6, 15.6], color='#0F172A', lw=1.5)
    ax.text(205, 12, "Clave Primaria (Subrayada)", fontsize=8, ha='center', color='#475569')

    # 7. Atributo Derivado
    e3 = Ellipse((240, 17.5), 14, 6.5, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.5, ls='--')
    ax.add_patch(e3)
    ax.text(240, 17.5, "calculado", fontsize=8, ha='center', va='center')
    ax.text(240, 12, "Atributo Derivado", fontsize=8, ha='center', color='#475569')

    # 8. Participación / Cardinalidad
    ax.plot([268, 296], [19, 19], color='#0F172A', lw=1.6)
    ax.text(282, 20.5, "1 (Parcial)", color='#1D4ED8', fontsize=8, fontweight='bold', ha='center')
    ax.plot([268, 296], [16.5, 16.5], color='#0F172A', lw=1.3)
    ax.plot([268, 296], [15.1, 15.1], color='#0F172A', lw=1.3)
    ax.text(282, 12.5, "N (Total)", color='#1D4ED8', fontsize=8, fontweight='bold', ha='center')

    plt.tight_layout()
    out1 = r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion.png"
    out2 = r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion_chen.png"
    plt.savefig(out1, dpi=250, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.savefig(out2, dpi=250, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print("Clean Chen ER diagram saved successfully!")

if __name__ == '__main__':
    generate_clean_chen()
