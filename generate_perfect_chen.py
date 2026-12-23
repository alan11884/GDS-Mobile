import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Ellipse
import numpy as np

def generate_perfect_chen():
    # Canvas amplio y proporcionado
    fig = plt.figure(figsize=(34, 23), dpi=220)
    ax = fig.add_subplot(111)
    
    # Coordenadas
    ax.set_xlim(0, 340)
    ax.set_ylim(0, 230)
    ax.axis('off')

    fig.patch.set_facecolor('#FFFFFF')
    ax.set_facecolor('#FFFFFF')

    # Encabezado
    ax.text(170, 222, "DIAGRAMA ENTIDAD - RELACIÓN (MODELO DE PETER CHEN)",
            fontsize=24, fontweight='bold', ha='center', va='center', color='#0F172A', fontfamily='sans-serif')
    ax.text(170, 216, "SISTEMA GDS • MODELADO CONCEPTUAL DE BASE DE DATOS",
            fontsize=13, fontweight='bold', ha='center', va='center', color='#475569', fontfamily='sans-serif')

    LINE_COLOR = '#0F172A'

    # 1. Dibujar Entidad
    def draw_entity(cx, cy, w, h, name, is_weak=False):
        rect = Rectangle((cx - w/2, cy - h/2), w, h, facecolor='#FFFFFF', edgecolor=LINE_COLOR, lw=2.2, zorder=4)
        ax.add_patch(rect)
        if is_weak:
            gap = 1.3
            rect_in = Rectangle((cx - w/2 + gap, cy - h/2 + gap), w - 2*gap, h - 2*gap,
                                facecolor='none', edgecolor=LINE_COLOR, lw=1.6, zorder=5)
            ax.add_patch(rect_in)
        ax.text(cx, cy, name, fontsize=11.5, fontweight='bold', ha='center', va='center',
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
        ax.text(cx, cy, name, fontsize=10, fontweight='bold', ha='center', va='center',
                color='#0F172A', zorder=6, fontfamily='sans-serif')

    # 3. Dibujar Atributo (Óvalo)
    def draw_attr(cx, cy, w, h, name, ent_cx, ent_cy, is_pk=False, is_derived=False):
        ax.plot([cx, ent_cx], [cy, ent_cy], color=LINE_COLOR, lw=1.3, zorder=2)
        ls = '--' if is_derived else '-'
        ell = Ellipse((cx, cy), w, h, facecolor='#FFFFFF', edgecolor=LINE_COLOR, lw=1.5, ls=ls, zorder=4)
        ax.add_patch(ell)
        ax.text(cx, cy, name, fontsize=9.5, ha='center', va='center',
                color='#0F172A', zorder=6, fontfamily='sans-serif')
        if is_pk:
            uw = len(name) * 0.70
            ax.plot([cx - uw/2, cx + uw/2], [cy - h*0.26, cy - h*0.26], color='#0F172A', lw=1.6, zorder=7)

    # 4. Dibujar Conector de Relación con Cardinalidad
    def draw_rel_line(p_ent, p_rel, card="1", is_total=False):
        x1, y1 = p_ent
        x2, y2 = p_rel
        if not is_total:
            ax.plot([x1, x2], [y1, y2], color=LINE_COLOR, lw=2.0, zorder=3)
        else:
            dx = x2 - x1
            dy = y2 - y1
            dist = np.hypot(dx, dy)
            if dist > 0:
                off = 0.65
                ox = -dy / dist * off
                oy = dx / dist * off
                ax.plot([x1 + ox, x2 + ox], [y1 + oy, y2 + oy], color=LINE_COLOR, lw=1.5, zorder=3)
                ax.plot([x1 - ox, x2 - ox], [y1 - oy, y2 - oy], color=LINE_COLOR, lw=1.5, zorder=3)
        if card:
            tx = x1 + (x2 - x1) * 0.30
            ty = y1 + (y2 - y1) * 0.30
            ax.text(tx, ty, card, fontsize=11.5, fontweight='bold', ha='center', va='center',
                    color='#1D4ED8', zorder=7,
                    bbox=dict(boxstyle="square,pad=0.2", fc='#FFFFFF', ec='none'))

    # ================= 1. CLIENTE (Norte Centro) =================
    E_CLI = (165, 192)
    draw_entity(E_CLI[0], E_CLI[1], 28, 12, "CLIENTE")
    draw_attr(132, 206, 13, 6.5, "id", E_CLI[0], E_CLI[1], is_pk=True)
    draw_attr(150, 209, 15, 6.5, "nombre", E_CLI[0], E_CLI[1])
    draw_attr(172, 209, 16, 6.5, "contacto", E_CLI[0], E_CLI[1])
    draw_attr(192, 206, 15, 6.5, "telefono", E_CLI[0], E_CLI[1])
    draw_attr(198, 192, 14, 6.5, "ciudad", E_CLI[0], E_CLI[1])

    # ================= 2. SITE_SURVEY (Centro) =================
    E_SURV = (165, 132)
    draw_entity(E_SURV[0], E_SURV[1], 34, 14, "SITE_SURVEY")
    # Atributos en las 4 esquinas libres de conectores
    draw_attr(132, 149, 13, 6.5, "id", E_SURV[0], E_SURV[1], is_pk=True)
    draw_attr(145, 151, 15, 6.5, "titulo", E_SURV[0], E_SURV[1])
    draw_attr(185, 151, 16, 6.5, "materiales", E_SURV[0], E_SURV[1])
    draw_attr(130, 116, 14, 6.5, "fecha", E_SURV[0], E_SURV[1])
    draw_attr(198, 146, 14, 6.5, "status", E_SURV[0], E_SURV[1])
    draw_attr(195, 118, 17, 6.5, "dias_activo", E_SURV[0], E_SURV[1], is_derived=True)

    # ================= 3. USUARIO (Oeste Centro) =================
    E_USR = (58, 132)
    draw_entity(E_USR[0], E_USR[1], 30, 14, "USUARIO")
    # Atributos colocados exclusivamente a la izquierda para despejar arriba, abajo y derecha
    draw_attr(22, 154, 13, 6.5, "id", E_USR[0], E_USR[1], is_pk=True)
    draw_attr(20, 143, 14, 6.5, "nombre", E_USR[0], E_USR[1])
    draw_attr(20, 132, 14, 6.5, "email", E_USR[0], E_USR[1], is_pk=True)
    draw_attr(20, 121, 13, 6.5, "rol", E_USR[0], E_USR[1])
    draw_attr(22, 110, 14, 6.5, "password", E_USR[0], E_USR[1])

    # ================= 4. GUIA_TECNICA (Noroeste) =================
    E_GUIA = (58, 192)
    draw_entity(E_GUIA[0], E_GUIA[1], 28, 12, "GUIA_TECNICA")
    draw_attr(28, 206, 13, 6.5, "id", E_GUIA[0], E_GUIA[1], is_pk=True)
    draw_attr(46, 209, 13, 6.5, "key", E_GUIA[0], E_GUIA[1], is_pk=True)
    draw_attr(66, 209, 15, 6.5, "nombre", E_GUIA[0], E_GUIA[1])
    draw_attr(85, 206, 14, 6.5, "icono", E_GUIA[0], E_GUIA[1])

    # ================= 5. NOTIFICACION (Suroeste) =================
    E_NOT = (48, 65)
    draw_entity(E_NOT[0], E_NOT[1], 28, 12, "NOTIFICACION")
    draw_attr(22, 50, 13, 6.5, "id", E_NOT[0], E_NOT[1], is_pk=True)
    draw_attr(39, 44, 14, 6.5, "titulo", E_NOT[0], E_NOT[1])
    draw_attr(57, 44, 15, 6.5, "mensaje", E_NOT[0], E_NOT[1])
    draw_attr(72, 50, 14, 6.5, "leido", E_NOT[0], E_NOT[1])

    # ================= 6. COTIZACION (Sur-Oeste) =================
    E_COT = (105, 65)
    draw_entity(E_COT[0], E_COT[1], 30, 13, "COTIZACION")
    draw_attr(88, 48, 13, 6.5, "id", E_COT[0], E_COT[1], is_pk=True)
    draw_attr(104, 44, 14, 6.5, "monto", E_COT[0], E_COT[1])
    draw_attr(120, 44, 14, 6.5, "status", E_COT[0], E_COT[1])
    draw_attr(134, 50, 15, 6.5, "archivo", E_COT[0], E_COT[1])

    # ================= 7. FOTO_SURVEY & PLANO_SURVEY (Débiles Sur de Survey) =================
    E_FOT_S = (148, 70)
    draw_entity(E_FOT_S[0], E_FOT_S[1], 24, 11, "FOTO_SURVEY", is_weak=True)
    draw_attr(140, 52, 13, 6.2, "id_foto", E_FOT_S[0], E_FOT_S[1], is_pk=True)
    draw_attr(156, 52, 13, 6.2, "path", E_FOT_S[0], E_FOT_S[1])

    E_DIA_S = (182, 70)
    draw_entity(E_DIA_S[0], E_DIA_S[1], 24, 11, "PLANO_SURVEY", is_weak=True)
    draw_attr(174, 52, 13, 6.2, "id_plano", E_DIA_S[0], E_DIA_S[1], is_pk=True)
    draw_attr(190, 52, 13, 6.2, "origen", E_DIA_S[0], E_DIA_S[1])

    # ================= 8. REPORTE (Este Centro) =================
    E_REP = (255, 132)
    draw_entity(E_REP[0], E_REP[1], 30, 14, "REPORTE")
    draw_attr(235, 151, 13, 6.5, "id", E_REP[0], E_REP[1], is_pk=True)
    draw_attr(252, 153, 14, 6.5, "fecha", E_REP[0], E_REP[1])
    draw_attr(268, 151, 15, 6.5, "servicio", E_REP[0], E_REP[1])
    draw_attr(285, 139, 15, 6.5, "solucion", E_REP[0], E_REP[1])

    # ================= 9. MEMORIA_TECNICA (Noreste 1:1) =================
    E_MEM = (292, 192)
    draw_entity(E_MEM[0], E_MEM[1], 32, 13, "MEMORIA_TECNICA")
    draw_attr(265, 206, 13, 6.5, "id", E_MEM[0], E_MEM[1], is_pk=True)
    draw_attr(283, 209, 15, 6.5, "proyecto", E_MEM[0], E_MEM[1])
    draw_attr(303, 209, 15, 6.5, "objetivo", E_MEM[0], E_MEM[1])
    draw_attr(320, 204, 16, 6.5, "inventario", E_MEM[0], E_MEM[1])

    # ================= 10. FOTO_REPORTE & MAT_REPORTE (Débiles Sur de Reporte) =================
    E_FOT_R = (222, 70)
    draw_entity(E_FOT_R[0], E_FOT_R[1], 24, 11, "FOTO_REPORTE", is_weak=True)
    draw_attr(214, 52, 13, 6.2, "id_foto", E_FOT_R[0], E_FOT_R[1], is_pk=True)
    draw_attr(230, 52, 13, 6.2, "path", E_FOT_R[0], E_FOT_R[1])

    E_MAT_R = (255, 70)
    draw_entity(E_MAT_R[0], E_MAT_R[1], 24, 11, "MAT_REPORTE", is_weak=True)
    draw_attr(248, 52, 13, 6.2, "id_mat", E_MAT_R[0], E_MAT_R[1], is_pk=True)
    draw_attr(264, 52, 14, 6.2, "nombre", E_MAT_R[0], E_MAT_R[1])

    # ================= 11. VEHICULO (Sureste) =================
    E_VEH = (295, 70)
    draw_entity(E_VEH[0], E_VEH[1], 26, 11, "VEHICULO")
    draw_attr(288, 52, 13, 6.2, "id", E_VEH[0], E_VEH[1], is_pk=True)
    draw_attr(304, 52, 14, 6.2, "placas", E_VEH[0], E_VEH[1])


    # ================= RELACIONES (ROMBOS) =================
    # 1. CLIENTE - SOLICITA - SITE_SURVEY
    R_SOL = (165, 163)
    draw_relationship(R_SOL[0], R_SOL[1], 22, 11, "SOLICITA")
    draw_rel_line((E_CLI[0], E_CLI[1] - 6), (R_SOL[0], R_SOL[1] + 5.5), card="1")
    draw_rel_line((E_SURV[0], E_SURV[1] + 7), (R_SOL[0], R_SOL[1] - 5.5), card="N", is_total=True)

    # 2. USUARIO - VALIDA - SITE_SURVEY
    R_VAL = (112, 132)
    draw_relationship(R_VAL[0], R_VAL[1], 21, 11, "VALIDA")
    draw_rel_line((E_USR[0] + 15, E_USR[1]), (R_VAL[0] - 10.5, R_VAL[1]), card="1")
    draw_rel_line((E_SURV[0] - 17, E_SURV[1]), (R_VAL[0] + 10.5, R_VAL[1]), card="N")

    # 3. SITE_SURVEY - ORIGINA - COTIZACION
    R_ORI = (134, 100)
    draw_relationship(R_ORI[0], R_ORI[1], 21, 10.5, "ORIGINA")
    draw_rel_line((E_SURV[0] - 12, E_SURV[1] - 7), (R_ORI[0] + 7, R_ORI[1] + 5), card="1")
    draw_rel_line((E_COT[0] + 10, E_COT[1] + 6.5), (R_ORI[0] - 7, R_ORI[1] - 5), card="N", is_total=True)

    # 4. USUARIO - ELABORA - COTIZACION
    R_ELA = (80, 98)
    draw_relationship(R_ELA[0], R_ELA[1], 21, 10.5, "ELABORA")
    draw_rel_line((E_USR[0] + 6, E_USR[1] - 7), (R_ELA[0] - 6, R_ELA[1] + 5), card="1")
    draw_rel_line((E_COT[0] - 8, E_COT[1] + 6.5), (R_ELA[0] + 6, R_ELA[1] - 5), card="N")

    # 5. SITE_SURVEY - DERIVA_EN - REPORTE
    R_DER = (210, 132)
    draw_relationship(R_DER[0], R_DER[1], 22, 11, "DERIVA_EN")
    draw_rel_line((E_SURV[0] + 17, E_SURV[1]), (R_DER[0] - 11, R_DER[1]), card="1")
    draw_rel_line((E_REP[0] - 15, E_REP[1]), (R_DER[0] + 11, R_DER[1]), card="N")

    # 6. REPORTE - DOCUMENTA - MEMORIA_TECNICA (1 a 1)
    R_DOC = (274, 163)
    draw_relationship(R_DOC[0], R_DOC[1], 22, 11, "DOCUMENTA")
    draw_rel_line((E_REP[0] + 8, E_REP[1] + 7), (R_DOC[0] - 7, R_DOC[1] - 5.5), card="1")
    draw_rel_line((E_MEM[0] - 8, E_MEM[1] - 6.5), (R_DOC[0] + 7, R_DOC[1] + 5.5), card="1", is_total=True)

    # 7. USUARIO - CREA - GUIA_TECNICA
    R_CRE = (58, 163)
    draw_relationship(R_CRE[0], R_CRE[1], 19, 10, "CREA")
    draw_rel_line((E_USR[0], E_USR[1] + 7), (R_CRE[0], R_CRE[1] - 5), card="1")
    draw_rel_line((E_GUIA[0], E_GUIA[1] - 6), (R_CRE[0], R_CRE[1] + 5), card="N")

    # 8. USUARIO - RECIBE - NOTIFICACION
    R_REC = (52, 98)
    draw_relationship(R_REC[0], R_REC[1], 19, 10, "RECIBE")
    draw_rel_line((E_USR[0] - 3, E_USR[1] - 7), (R_REC[0] + 1, R_REC[1] + 5), card="1")
    draw_rel_line((E_NOT[0] + 3, E_NOT[1] + 6), (R_REC[0] - 1, R_REC[1] - 5), card="N", is_total=True)

    # 9. RELACIONES IDENTIFICADORAS DÉBILES (DOBLE ROMBO)
    # Survey -> Foto Survey
    R_FOTS = (152, 102)
    draw_relationship(R_FOTS[0], R_FOTS[1], 19, 9.5, "CONTIENE", is_weak=True)
    draw_rel_line((E_SURV[0] - 6, E_SURV[1] - 7), (R_FOTS[0], R_FOTS[1] + 4.8), card="1")
    draw_rel_line((E_FOT_S[0], E_FOT_S[1] + 5.5), (R_FOTS[0], R_FOTS[1] - 4.8), card="N", is_total=True)

    # Survey -> Plano Survey
    R_DIAS = (176, 102)
    draw_relationship(R_DIAS[0], R_DIAS[1], 19, 9.5, "INCLUYE", is_weak=True)
    draw_rel_line((E_SURV[0] + 6, E_SURV[1] - 7), (R_DIAS[0], R_DIAS[1] + 4.8), card="1")
    draw_rel_line((E_DIA_S[0], E_DIA_S[1] + 5.5), (R_DIAS[0], R_DIAS[1] - 4.8), card="N", is_total=True)

    # Reporte -> Foto Reporte
    R_FOTR = (234, 102)
    draw_relationship(R_FOTR[0], R_FOTR[1], 19, 9.5, "TIENE_FOTO", is_weak=True)
    draw_rel_line((E_REP[0] - 8, E_REP[1] - 7), (R_FOTR[0], R_FOTR[1] + 4.8), card="1")
    draw_rel_line((E_FOT_R[0], E_FOT_R[1] + 5.5), (R_FOTR[0], R_FOTR[1] - 4.8), card="N", is_total=True)

    # Reporte -> Material Reporte
    R_MATR = (255, 102)
    draw_relationship(R_MATR[0], R_MATR[1], 19, 9.5, "CONSUME", is_weak=True)
    draw_rel_line((E_REP[0], E_REP[1] - 7), (R_MATR[0], R_MATR[1] + 4.8), card="1")
    draw_rel_line((E_MAT_R[0], E_MAT_R[1] + 5.5), (R_MATR[0], R_MATR[1] - 4.8), card="N", is_total=True)

    # Reporte -> Vehiculo
    R_ASG = (280, 102)
    draw_relationship(R_ASG[0], R_ASG[1], 20, 9.5, "ASIGNADO_A")
    draw_rel_line((E_REP[0] + 9, E_REP[1] - 7), (R_ASG[0] - 6, R_ASG[1] + 4.8), card="1")
    draw_rel_line((E_VEH[0] - 6, E_VEH[1] + 5.5), (R_ASG[0] + 6, R_ASG[1] - 4.8), card="N")


    # ================= LEYENDA (SIMBOLOGÍA DE CHEN) =================
    leg = Rectangle((15, 8), 310, 20, facecolor='#F8FAFC', edgecolor='#64748B', lw=1.6, zorder=2)
    ax.add_patch(leg)
    ax.text(170, 23.5, "CONVENCIONES FORMALES DE PETER CHEN (NOTACIÓN ER)",
            fontsize=12, fontweight='bold', ha='center', va='center', color='#0F172A')

    # 1. Entidad Fuerte
    r1 = Rectangle((25, 12), 20, 8, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6, zorder=3)
    ax.add_patch(r1)
    ax.text(35, 16, "ENTIDAD", fontsize=8.5, fontweight='bold', ha='center', va='center')
    ax.text(35, 10, "Entidad Fuerte", fontsize=8, ha='center', color='#475569')

    # 2. Entidad Débil
    r2 = Rectangle((60, 12), 20, 8, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6, zorder=3)
    ax.add_patch(r2)
    r2_in = Rectangle((61.2, 13.2), 17.6, 5.6, facecolor='none', edgecolor='#0F172A', lw=1.2, zorder=4)
    ax.add_patch(r2_in)
    ax.text(70, 16, "DÉBIL", fontsize=8.5, fontweight='bold', ha='center', va='center')
    ax.text(70, 10, "Entidad Débil", fontsize=8, ha='center', color='#475569')

    # 3. Relación
    pts_rel = np.array([[108, 20], [118, 16], [108, 12], [98, 16]])
    poly_rel = Polygon(pts_rel, closed=True, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6, zorder=3)
    ax.add_patch(poly_rel)
    ax.text(108, 16, "RELACIÓN", fontsize=7.5, fontweight='bold', ha='center', va='center')
    ax.text(108, 10, "Relación Estándar", fontsize=8, ha='center', color='#475569')

    # 4. Relación Débil
    pts_reld = np.array([[144, 20], [154, 16], [144, 12], [134, 16]])
    poly_reld = Polygon(pts_reld, closed=True, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.6, zorder=3)
    ax.add_patch(poly_reld)
    pts_reldi = np.array([[144, 18.6], [151.2, 16], [144, 13.4], [136.8, 16]])
    poly_reldi = Polygon(pts_reldi, closed=True, facecolor='none', edgecolor='#0F172A', lw=1.2, zorder=4)
    ax.add_patch(poly_reldi)
    ax.text(144, 16, "IDENTIF.", fontsize=7, fontweight='bold', ha='center', va='center')
    ax.text(144, 10, "Rel. Identificadora", fontsize=8, ha='center', color='#475569')

    # 5. Atributo
    e1 = Ellipse((180, 16), 15, 7, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.5, zorder=3)
    ax.add_patch(e1)
    ax.text(180, 16, "Atributo", fontsize=8, ha='center', va='center')
    ax.text(180, 10, "Atributo Simple", fontsize=8, ha='center', color='#475569')

    # 6. Clave Primaria
    e2 = Ellipse((216, 16), 15, 7, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.5, zorder=3)
    ax.add_patch(e2)
    ax.text(216, 16, "clave_id", fontsize=8, ha='center', va='center')
    ax.plot([211.5, 220.5], [14.1, 14.1], color='#0F172A', lw=1.5, zorder=4)
    ax.text(216, 10, "Clave Primaria", fontsize=8, ha='center', color='#475569')

    # 7. Atributo Derivado
    e3 = Ellipse((252, 16), 15, 7, facecolor='#FFFFFF', edgecolor='#0F172A', lw=1.5, ls='--', zorder=3)
    ax.add_patch(e3)
    ax.text(252, 16, "calculado", fontsize=8, ha='center', va='center')
    ax.text(252, 10, "Atributo Derivado", fontsize=8, ha='center', color='#475569')

    # 8. Participación / Cardinalidad
    ax.plot([282, 312], [18, 18], color='#0F172A', lw=1.6)
    ax.text(297, 19.5, "1 (Parcial)", color='#1D4ED8', fontsize=8, fontweight='bold', ha='center')
    ax.plot([282, 312], [14.8, 14.8], color='#0F172A', lw=1.3)
    ax.plot([282, 312], [13.4, 13.4], color='#0F172A', lw=1.3)
    ax.text(297, 10.5, "N (Total)", color='#1D4ED8', fontsize=8, fontweight='bold', ha='center')

    plt.tight_layout()
    out1 = r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion.png"
    out2 = r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion_chen.png"
    plt.savefig(out1, dpi=250, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.savefig(out2, dpi=250, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print("Perfect Chen ER diagram generated!")

if __name__ == '__main__':
    generate_perfect_chen()
