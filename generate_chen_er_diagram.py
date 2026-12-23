import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import Polygon, Rectangle, Ellipse
import numpy as np

def draw_chen_diagram(output_path="diagrama_entidad_relacion_chen.png"):
    # High resolution canvas
    fig = plt.figure(figsize=(36, 26), dpi=300)
    ax = fig.add_subplot(111)
    ax.set_xlim(0, 360)
    ax.set_ylim(0, 260)
    ax.axis('off')

    # White / Paper background
    fig.patch.set_facecolor('#FFFFFF')
    ax.set_facecolor('#FFFFFF')

    # Title Header (Chen ER Model standard)
    ax.text(180, 252, "DIAGRAMA ENTIDAD - RELACIÓN (MODELO DE PETER CHEN)",
            color='#111827', fontsize=22, fontweight='bold', ha='center', va='center', fontfamily='sans-serif')
    ax.text(180, 246, "SISTEMA GDS • MODELADO CONCEPTUAL FORMAL DE BASE DE DATOS",
            color='#4B5563', fontsize=12, fontweight='bold', ha='center', va='center', fontfamily='sans-serif')

    # Colors
    LINE_COLOR = '#1F2937'  # Dark slate / black
    ENTITY_BG = '#FFFFFF'
    ENTITY_EDGE = '#111827'
    REL_BG = '#FFFFFF'
    REL_EDGE = '#111827'
    ATTR_BG = '#FFFFFF'
    ATTR_EDGE = '#111827'
    TEXT_COLOR = '#111827'

    # Drawing Helpers
    def draw_entity(cx, cy, w, h, name, is_weak=False):
        # Outer box
        rect = Rectangle((cx - w/2, cy - h/2), w, h, facecolor=ENTITY_BG, edgecolor=ENTITY_EDGE, lw=1.6, zorder=3)
        ax.add_patch(rect)
        if is_weak:
            # Inner box
            gap = 1.2
            rect_inner = Rectangle((cx - w/2 + gap, cy - h/2 + gap), w - 2*gap, h - 2*gap,
                                   facecolor='none', edgecolor=ENTITY_EDGE, lw=1.2, zorder=4)
            ax.add_patch(rect_inner)
        ax.text(cx, cy, name, color=TEXT_COLOR, fontsize=8.5, fontweight='bold',
                ha='center', va='center', zorder=5, fontfamily='sans-serif')

    def draw_relationship(cx, cy, rw, rh, name, is_weak=False):
        pts = np.array([
            [cx, cy + rh/2],
            [cx + rw/2, cy],
            [cx, cy - rh/2],
            [cx - rw/2, cy]
        ])
        poly = Polygon(pts, closed=True, facecolor=REL_BG, edgecolor=REL_EDGE, lw=1.6, zorder=3)
        ax.add_patch(poly)
        if is_weak:
            gap_w, gap_h = 1.4, 1.0
            pts_inner = np.array([
                [cx, cy + (rh/2 - gap_h)],
                [cx + (rw/2 - gap_w), cy],
                [cx, cy - (rh/2 - gap_h)],
                [cx - (rw/2 - gap_w), cy]
            ])
            poly_in = Polygon(pts_inner, closed=True, facecolor='none', edgecolor=REL_EDGE, lw=1.2, zorder=4)
            ax.add_patch(poly_in)
        ax.text(cx, cy, name, color=TEXT_COLOR, fontsize=7.2, fontweight='bold',
                ha='center', va='center', zorder=5, fontfamily='sans-serif')

    def draw_attribute(cx, cy, w, h, name, ent_x, ent_y, is_pk=False, is_multivalued=False, is_derived=False):
        # Connection line
        ax.plot([cx, ent_x], [cy, ent_y], color=LINE_COLOR, lw=1.0, zorder=1)
        # Ellipse
        ls = '--' if is_derived else '-'
        ell = Ellipse((cx, cy), w, h, facecolor=ATTR_BG, edgecolor=ATTR_EDGE, lw=1.2, ls=ls, zorder=3)
        ax.add_patch(ell)
        if is_multivalued:
            ell_in = Ellipse((cx, cy), w*0.82, h*0.82, facecolor='none', edgecolor=ATTR_EDGE, lw=1.0, zorder=4)
            ax.add_patch(ell_in)
        # Text
        txt = ax.text(cx, cy, name, color=TEXT_COLOR, fontsize=6.8, ha='center', va='center', zorder=5, fontfamily='sans-serif')
        if is_pk:
            # Underline PK text
            # Draw line directly under text
            uw = len(name) * 0.45
            ax.plot([cx - uw/2, cx + uw/2], [cy - h*0.22, cy - h*0.22], color=TEXT_COLOR, lw=1.2, zorder=6)

    def draw_rel_line(p_ent, p_rel, card="1", is_total=False):
        x1, y1 = p_ent
        x2, y2 = p_rel
        if not is_total:
            ax.plot([x1, x2], [y1, y2], color=LINE_COLOR, lw=1.4, zorder=2)
        else:
            # Double line for total participation
            dx = x2 - x1
            dy = y2 - y1
            dist = np.hypot(dx, dy)
            if dist > 0:
                offset = 0.5
                ox = -dy / dist * offset
                oy = dx / dist * offset
                ax.plot([x1 + ox, x2 + ox], [y1 + oy, y2 + oy], color=LINE_COLOR, lw=1.1, zorder=2)
                ax.plot([x1 - ox, x2 - ox], [y1 - oy, y2 - oy], color=LINE_COLOR, lw=1.1, zorder=2)
        # Cardinality text near entity
        if card:
            # Place at 25% from entity
            tx = x1 + (x2 - x1)*0.28
            ty = y1 + (y2 - y1)*0.28
            # slight perpendicular shift
            ax.text(tx, ty + 1.2, card, color='#1E40AF', fontsize=8.5, fontweight='bold',
                    ha='center', va='center', zorder=6,
                    bbox=dict(boxstyle="square,pad=0.15", fc='#FFFFFF', ec='none'))

    # ==================== ENTITIES ====================
    # 1. USUARIO (Left Center)
    E_USER = (75, 175)
    draw_entity(E_USER[0], E_USER[1], 24, 11, "USUARIO")
    # Attributes of USUARIO
    user_attrs = [
        ("id", 42, 205, True, False, False),
        ("nombre", 58, 215, False, False, False),
        ("username", 78, 220, True, False, False),
        ("email", 98, 215, True, False, False),
        ("password", 112, 205, False, False, False),
        ("rol", 42, 175, False, False, False),
        ("foto", 42, 158, False, False, False),
        ("is_active", 52, 145, False, False, False),
        ("fecha_creacion", 75, 140, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in user_attrs:
        draw_attribute(ax_pos, ay_pos, 13, 6.5, aname, E_USER[0], E_USER[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 2. CLIENTE (Top Center)
    E_CLIENT = (180, 228)
    draw_entity(E_CLIENT[0], E_CLIENT[1], 24, 11, "CLIENTE")
    client_attrs = [
        ("id", 148, 238, True, False, False),
        ("nombre", 162, 245, False, False, False),
        ("direccion", 180, 247, False, False, False),
        ("telefono", 198, 245, False, False, False),
        ("contacto", 212, 238, False, False, False),
        ("ciudad", 216, 226, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in client_attrs:
        draw_attribute(ax_pos, ay_pos, 13, 6.5, aname, E_CLIENT[0], E_CLIENT[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 3. SITE_SURVEY (Center)
    E_SURVEY = (180, 160)
    draw_entity(E_SURVEY[0], E_SURVEY[1], 28, 13, "SITE_SURVEY")
    survey_attrs = [
        ("id", 142, 182, True, False, False),
        ("titulo", 144, 168, False, False, False),
        ("fecha", 144, 154, False, False, False),
        ("horario", 148, 140, False, False, False),
        ("descripcion", 164, 134, False, False, False),
        ("status", 180, 132, False, False, False),
        ("materiales_sug", 198, 134, False, False, False),
        ("lat_lng", 212, 140, False, False, False),
        ("nas_sync", 216, 154, False, False, False),
        ("dias_activo", 216, 168, False, False, True),  # Derived
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in survey_attrs:
        draw_attribute(ax_pos, ay_pos, 14, 6.5, aname, E_SURVEY[0], E_SURVEY[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 4. FOTO_SURVEY (Weak Entity)
    E_FOTO_S = (145, 102)
    draw_entity(E_FOTO_S[0], E_FOTO_S[1], 22, 10, "FOTO_SURVEY", is_weak=True)
    foto_s_attrs = [
        ("id", 124, 114, True, False, False),
        ("path", 122, 102, False, False, False),
        ("categoria", 124, 90, False, False, False),
        ("descripcion", 140, 84, False, False, False),
        ("incluir_doc", 156, 84, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in foto_s_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_FOTO_S[0], E_FOTO_S[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 5. DIAGRAMA_SURVEY (Weak Entity)
    E_DIAG_S = (180, 72)
    draw_entity(E_DIAG_S[0], E_DIAG_S[1], 24, 10, "DIAG_SURVEY", is_weak=True)
    diag_s_attrs = [
        ("id", 158, 62, True, False, False),
        ("origen", 172, 54, False, False, False),
        ("path", 188, 54, False, False, False),
        ("descripcion", 202, 62, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in diag_s_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_DIAG_S[0], E_DIAG_S[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 6. ACTIVIDAD_SURVEY (Weak Entity)
    E_ACT_S = (215, 102)
    draw_entity(E_ACT_S[0], E_ACT_S[1], 24, 10, "ACTIV_SURVEY", is_weak=True)
    act_s_attrs = [
        ("id", 204, 84, True, False, False),
        ("evento", 220, 84, False, False, False),
        ("campo", 236, 90, False, False, False),
        ("fecha", 236, 102, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in act_s_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_ACT_S[0], E_ACT_S[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 7. COTIZACION (Bottom Center-Left)
    E_COTIZ = (110, 60)
    draw_entity(E_COTIZ[0], E_COTIZ[1], 24, 11, "COTIZACION")
    cotiz_attrs = [
        ("id", 84, 72, True, False, False),
        ("monto", 80, 60, False, False, False),
        ("archivo_pdf", 84, 48, False, False, False),
        ("status", 98, 42, False, False, False),
        ("obs_proy", 114, 42, False, False, False),
        ("obs_admin", 128, 48, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in cotiz_attrs:
        draw_attribute(ax_pos, ay_pos, 13, 6.2, aname, E_COTIZ[0], E_COTIZ[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 8. REPORTE (Center-Right)
    E_REPORT = (285, 160)
    draw_entity(E_REPORT[0], E_REPORT[1], 26, 13, "REPORTE")
    report_attrs = [
        ("id", 262, 186, True, False, False),
        ("fecha", 260, 172, False, False, False),
        ("horario", 260, 158, False, False, False),
        ("tipo_servicio", 262, 144, False, False, False),
        ("falla", 274, 136, False, False, False),
        ("solucion", 290, 136, False, False, False),
        ("cotiz_num", 304, 142, False, False, False),
        ("forma_pago", 310, 154, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in report_attrs:
        draw_attribute(ax_pos, ay_pos, 13, 6.5, aname, E_REPORT[0], E_REPORT[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 9. FOTO_REPORTE (Weak Entity)
    E_FOTO_R = (260, 95)
    draw_entity(E_FOTO_R[0], E_FOTO_R[1], 22, 10, "FOTO_REPORTE", is_weak=True)
    foto_r_attrs = [
        ("id", 242, 106, True, False, False),
        ("path", 242, 94, False, False, False),
        ("descripcion", 246, 82, False, False, False),
        ("incluir_doc", 260, 78, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in foto_r_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_FOTO_R[0], E_FOTO_R[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 10. MATERIAL_REPORTE (Weak Entity)
    E_MAT_R = (290, 72)
    draw_entity(E_MAT_R[0], E_MAT_R[1], 24, 10, "MAT_REPORTE", is_weak=True)
    mat_r_attrs = [
        ("id", 274, 60, True, False, False),
        ("nombre", 290, 52, False, False, False),
        ("cantidad", 306, 60, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in mat_r_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_MAT_R[0], E_MAT_R[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 11. VISITA_REPORTE (Weak Entity)
    E_VIS_R = (320, 95)
    draw_entity(E_VIS_R[0], E_VIS_R[1], 22, 10, "VISITA_REP", is_weak=True)
    vis_r_attrs = [
        ("id", 320, 78, True, False, False),
        ("fecha", 336, 82, False, False, False),
        ("horario", 338, 94, False, False, False),
        ("personal", 338, 106, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in vis_r_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_VIS_R[0], E_VIS_R[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 12. MEMORIA_TECNICA (1:1 with Reporte)
    E_MEM = (335, 225)
    draw_entity(E_MEM[0], E_MEM[1], 26, 12, "MEMORIA_TECNICA")
    mem_attrs = [
        ("id", 314, 240, True, False, False),
        ("proyecto", 330, 246, False, False, False),
        ("objetivo", 348, 246, False, False, False),
        ("topologia", 356, 238, False, False, False),
        ("inventario", 358, 226, False, False, False),
        ("credenciales", 356, 214, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in mem_attrs:
        draw_attribute(ax_pos, ay_pos, 13, 6.5, aname, E_MEM[0], E_MEM[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 13. VEHICULO (Far Right)
    E_VEH = (335, 160)
    draw_entity(E_VEH[0], E_VEH[1], 22, 11, "VEHICULO")
    veh_attrs = [
        ("id", 346, 180, True, False, False),
        ("nombre", 356, 168, False, False, False),
        ("placas", 354, 150, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in veh_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_VEH[0], E_VEH[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 14. GUIA_TECNICA (Top Left)
    E_GUIA = (25, 225)
    draw_entity(E_GUIA[0], E_GUIA[1], 22, 11, "GUIA_TECNICA")
    guia_attrs = [
        ("id", 12, 244, True, False, False),
        ("key", 25, 248, True, False, False),
        ("nombre", 38, 244, True, False, False),
        ("icono", 10, 232, False, False, False),
        ("keywords", 10, 218, False, False, False),
        ("is_active", 25, 208, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in guia_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_GUIA[0], E_GUIA[1], is_pk=pk, is_multivalued=multi, is_derived=der)

    # 15. NOTIFICACION (Bottom Left)
    E_NOTIF = (25, 120)
    draw_entity(E_NOTIF[0], E_NOTIF[1], 24, 11, "NOTIFICACION")
    notif_attrs = [
        ("id", 10, 138, True, False, False),
        ("titulo", 25, 142, False, False, False),
        ("mensaje", 38, 138, False, False, False),
        ("nivel", 10, 124, False, False, False),
        ("link_url", 10, 108, False, False, False),
        ("leido", 25, 102, False, False, False),
    ]
    for aname, ax_pos, ay_pos, pk, multi, der in notif_attrs:
        draw_attribute(ax_pos, ay_pos, 12, 6, aname, E_NOTIF[0], E_NOTIF[1], is_pk=pk, is_multivalued=multi, is_derived=der)


    # ==================== RELATIONSHIPS (ROMBOS) ====================
    # 1. CLIENTE - SITE_SURVEY (SOLICITA)
    R_SOLICITA = (180, 195)
    draw_relationship(R_SOLICITA[0], R_SOLICITA[1], 18, 10, "SOLICITA")
    draw_rel_line((E_CLIENT[0], E_CLIENT[1] - 5.5), (R_SOLICITA[0], R_SOLICITA[1] + 5), card="1", is_total=False)
    draw_rel_line((E_SURVEY[0], E_SURVEY[1] + 6.5), (R_SOLICITA[0], R_SOLICITA[1] - 5), card="N", is_total=True)

    # 2. USUARIO - SITE_SURVEY (VALIDA)
    R_VALIDA = (128, 175)
    draw_relationship(R_VALIDA[0], R_VALIDA[1], 16, 9, "VALIDA")
    draw_rel_line((E_USER[0] + 12, E_USER[1]), (R_VALIDA[0] - 8, R_VALIDA[1]), card="1", is_total=False)
    draw_rel_line((E_SURVEY[0] - 14, E_SURVEY[1] + 2), (R_VALIDA[0] + 8, R_VALIDA[1]), card="N", is_total=False)

    # 3. SITE_SURVEY - COTIZACION (ORIGINA)
    R_ORIGINA = (145, 135)
    draw_relationship(R_ORIGINA[0], R_ORIGINA[1], 16, 9, "ORIGINA")
    draw_rel_line((E_SURVEY[0] - 10, E_SURVEY[1] - 6.5), (R_ORIGINA[0] + 6, R_ORIGINA[1] + 4), card="1", is_total=False)
    draw_rel_line((E_COTIZ[0] + 8, E_COTIZ[1] + 5.5), (R_ORIGINA[0] - 6, R_ORIGINA[1] - 4), card="N", is_total=True)

    # 4. USUARIO - COTIZACION (ELABORA)
    R_ELABORA = (88, 115)
    draw_relationship(R_ELABORA[0], R_ELABORA[1], 16, 9, "ELABORA")
    draw_rel_line((E_USER[0], E_USER[1] - 5.5), (R_ELABORA[0] - 4, R_ELABORA[1] + 4.5), card="1", is_total=False)
    draw_rel_line((E_COTIZ[0] - 8, E_COTIZ[1] + 5.5), (R_ELABORA[0] + 4, R_ELABORA[1] - 4.5), card="N", is_total=True)

    # 5. SITE_SURVEY - REPORTE (DERIVA_EN)
    R_DERIVA = (235, 160)
    draw_relationship(R_DERIVA[0], R_DERIVA[1], 18, 9, "DERIVA_EN")
    draw_rel_line((E_SURVEY[0] + 14, E_SURVEY[1]), (R_DERIVA[0] - 9, R_DERIVA[1]), card="1", is_total=False)
    draw_rel_line((E_REPORT[0] - 13, E_REPORT[1]), (R_DERIVA[0] + 9, R_DERIVA[1]), card="N", is_total=False)

    # 6. REPORTE - MEMORIA_TECNICA (DOCUMENTA 1:1)
    R_DOC = (310, 195)
    draw_relationship(R_DOC[0], R_DOC[1], 18, 9, "DOCUMENTA")
    draw_rel_line((E_REPORT[0] + 10, E_REPORT[1] + 6.5), (R_DOC[0] - 7, R_DOC[1] - 3.5), card="1", is_total=False)
    draw_rel_line((E_MEM[0] - 10, E_MEM[1] - 6), (R_DOC[0] + 7, R_DOC[1] + 3.5), card="1", is_total=True)

    # 7. VEHICULO - REPORTE (ASIGNA)
    R_ASIGNA = (310, 160)
    draw_relationship(R_ASIGNA[0], R_ASIGNA[1], 14, 8, "ASIGNA")
    draw_rel_line((E_VEH[0] - 11, E_VEH[1]), (R_ASIGNA[0] + 7, R_ASIGNA[1]), card="1", is_total=False)
    draw_rel_line((E_REPORT[0] + 13, E_REPORT[1]), (R_ASIGNA[0] - 7, R_ASIGNA[1]), card="N", is_total=False)

    # 8. USUARIO - GUIA_TECNICA (CREA)
    R_CREA = (48, 202)
    draw_relationship(R_CREA[0], R_CREA[1], 14, 8, "CREA")
    draw_rel_line((E_USER[0] - 12, E_USER[1] + 3), (R_CREA[0] + 7, R_CREA[1] - 3), card="1", is_total=False)
    draw_rel_line((E_GUIA[0] + 10, E_GUIA[1] - 5), (R_CREA[0] - 7, R_CREA[1] + 3), card="N", is_total=False)

    # 9. USUARIO - NOTIFICACION (NOTIFICA)
    R_NOTIF = (48, 148)
    draw_relationship(R_NOTIF[0], R_NOTIF[1], 15, 8, "NOTIFICA")
    draw_rel_line((E_USER[0] - 12, E_USER[1] - 3), (R_NOTIF[0] + 7, R_NOTIF[1] + 3), card="1", is_total=False)
    draw_rel_line((E_NOTIF[0] + 10, E_NOTIF[1] + 5), (R_NOTIF[0] - 7, R_NOTIF[1] - 3), card="N", is_total=True)

    # 10. IDENTIFYING RELATIONSHIPS FOR WEAK ENTITIES (DOUBLE DIAMONDS)
    # Survey Photos
    R_TIENE_F = (162, 130)
    draw_relationship(R_TIENE_F[0], R_TIENE_F[1], 16, 8.5, "TIENE_FOTOS", is_weak=True)
    draw_rel_line((E_SURVEY[0] - 8, E_SURVEY[1] - 6.5), (R_TIENE_F[0] + 5, R_TIENE_F[1] + 4), card="1", is_total=False)
    draw_rel_line((E_FOTO_S[0] + 6, E_FOTO_S[1] + 5), (R_TIENE_F[0] - 5, R_TIENE_F[1] - 4), card="N", is_total=True)

    # Survey Diagrams
    R_TIENE_D = (180, 115)
    draw_relationship(R_TIENE_D[0], R_TIENE_D[1], 16, 8.5, "TIENE_DIAG", is_weak=True)
    draw_rel_line((E_SURVEY[0], E_SURVEY[1] - 6.5), (R_TIENE_D[0], R_TIENE_D[1] + 4.2), card="1", is_total=False)
    draw_rel_line((E_DIAG_S[0], E_DIAG_S[1] + 5), (R_TIENE_D[0], R_TIENE_D[1] - 4.2), card="N", is_total=True)

    # Survey Activity
    R_AUDITA = (198, 130)
    draw_relationship(R_AUDITA[0], R_AUDITA[1], 16, 8.5, "AUDITA", is_weak=True)
    draw_rel_line((E_SURVEY[0] + 8, E_SURVEY[1] - 6.5), (R_AUDITA[0] - 5, R_AUDITA[1] + 4), card="1", is_total=False)
    draw_rel_line((E_ACT_S[0] - 6, E_ACT_S[1] + 5), (R_AUDITA[0] + 5, R_AUDITA[1] - 4), card="N", is_total=True)

    # Report Photos
    R_REP_F = (272, 128)
    draw_relationship(R_REP_F[0], R_REP_F[1], 16, 8.5, "TIENE_FOTOS", is_weak=True)
    draw_rel_line((E_REPORT[0] - 6, E_REPORT[1] - 6.5), (R_REP_F[0] + 4, R_REP_F[1] + 4), card="1", is_total=False)
    draw_rel_line((E_FOTO_R[0] + 5, E_FOTO_R[1] + 5), (R_REP_F[0] - 4, R_REP_F[1] - 4), card="N", is_total=True)

    # Report Materials
    R_REP_M = (288, 115)
    draw_relationship(R_REP_M[0], R_REP_M[1], 16, 8.5, "USA_INSUMO", is_weak=True)
    draw_rel_line((E_REPORT[0], E_REPORT[1] - 6.5), (R_REP_M[0], R_REP_M[1] + 4.2), card="1", is_total=False)
    draw_rel_line((E_MAT_R[0], E_MAT_R[1] + 5), (R_REP_M[0], R_REP_M[1] - 4.2), card="N", is_total=True)

    # Report Visits
    R_REP_V = (304, 128)
    draw_relationship(R_REP_V[0], R_REP_V[1], 16, 8.5, "REG_VISITA", is_weak=True)
    draw_rel_line((E_REPORT[0] + 6, E_REPORT[1] - 6.5), (R_REP_V[0] - 4, R_REP_V[1] + 4), card="1", is_total=False)
    draw_rel_line((E_VIS_R[0] - 5, E_VIS_R[1] + 5), (R_REP_V[0] + 4, R_REP_V[1] - 4), card="N", is_total=True)


    # ==================== LEGEND (CONVENCIONES DE CHEN) ====================
    leg_box = Rectangle((15, 12), 330, 22, facecolor='#F9FAFB', edgecolor='#9CA3AF', lw=1.2, zorder=2)
    ax.add_patch(leg_box)
    ax.text(180, 30, "SIMBOLOGÍA OFICIAL DE PETER CHEN (NOTACIÓN ER CLÁSICA)",
            fontsize=10.5, fontweight='bold', ha='center', va='center', color='#111827')

    # Samples in legend
    # 1. Entity
    r_sam = Rectangle((25, 17), 16, 7, facecolor='#FFFFFF', edgecolor='#111827', lw=1.4)
    ax.add_patch(r_sam)
    ax.text(33, 20.5, "ENTIDAD", fontsize=6.5, fontweight='bold', ha='center', va='center')
    ax.text(33, 14.5, "Entidad Fuerte", fontsize=6.5, ha='center', va='center', color='#4B5563')

    # 2. Weak Entity
    rw_sam = Rectangle((60, 17), 16, 7, facecolor='#FFFFFF', edgecolor='#111827', lw=1.4)
    ax.add_patch(rw_sam)
    rw_sam_in = Rectangle((61, 18), 14, 5, facecolor='none', edgecolor='#111827', lw=1.0)
    ax.add_patch(rw_sam_in)
    ax.text(68, 20.5, "DÉBIL", fontsize=6.5, fontweight='bold', ha='center', va='center')
    ax.text(68, 14.5, "Entidad Débil", fontsize=6.5, ha='center', va='center', color='#4B5563')

    # 3. Relationship
    pts_r = np.array([[105, 24], [113, 20.5], [105, 17], [97, 20.5]])
    poly_r = Polygon(pts_r, closed=True, facecolor='#FFFFFF', edgecolor='#111827', lw=1.4)
    ax.add_patch(poly_r)
    ax.text(105, 20.5, "RELACIÓN", fontsize=5.8, fontweight='bold', ha='center', va='center')
    ax.text(105, 14.5, "Relación Estándar", fontsize=6.5, ha='center', va='center', color='#4B5563')

    # 4. Weak Relationship
    pts_rw = np.array([[138, 24], [146, 20.5], [138, 17], [130, 20.5]])
    poly_rw = Polygon(pts_rw, closed=True, facecolor='#FFFFFF', edgecolor='#111827', lw=1.4)
    ax.add_patch(poly_rw)
    pts_rwi = np.array([[138, 22.8], [144, 20.5], [138, 18.2], [132, 20.5]])
    poly_rwi = Polygon(pts_rwi, closed=True, facecolor='none', edgecolor='#111827', lw=1.0)
    ax.add_patch(poly_rwi)
    ax.text(138, 20.5, "IDENTIF.", fontsize=5.5, fontweight='bold', ha='center', va='center')
    ax.text(138, 14.5, "Relación Identificadora", fontsize=6.5, ha='center', va='center', color='#4B5563')

    # 5. Regular Attribute
    ell_sam = Ellipse((175, 20.5), 14, 6, facecolor='#FFFFFF', edgecolor='#111827', lw=1.2)
    ax.add_patch(ell_sam)
    ax.text(175, 20.5, "Atributo", fontsize=6.5, ha='center', va='center')
    ax.text(175, 14.5, "Atributo Simple", fontsize=6.5, ha='center', va='center', color='#4B5563')

    # 6. Primary Key Attribute
    ell_pk = Ellipse((210, 20.5), 14, 6, facecolor='#FFFFFF', edgecolor='#111827', lw=1.2)
    ax.add_patch(ell_pk)
    ax.text(210, 20.5, "clave_id", fontsize=6.5, ha='center', va='center')
    ax.plot([206, 214], [18.8, 18.8], color='#111827', lw=1.2)
    ax.text(210, 14.5, "Clave Primaria (Subrayada)", fontsize=6.5, ha='center', va='center', color='#4B5563')

    # 7. Derived Attribute
    ell_der = Ellipse((250, 20.5), 14, 6, facecolor='#FFFFFF', edgecolor='#111827', lw=1.2, ls='--')
    ax.add_patch(ell_der)
    ax.text(250, 20.5, "calculado", fontsize=6.5, ha='center', va='center')
    ax.text(250, 14.5, "Atributo Derivado", fontsize=6.5, ha='center', va='center', color='#4B5563')

    # 8. Participation & Cardinality
    ax.plot([280, 305], [22, 22], color='#111827', lw=1.2)
    ax.text(292.5, 23.5, "1", color='#1E40AF', fontsize=7.5, fontweight='bold', ha='center')
    ax.plot([280, 305], [19.2, 19.2], color='#111827', lw=1.0)
    ax.plot([280, 305], [17.8, 17.8], color='#111827', lw=1.0)
    ax.text(292.5, 15.5, "N (Total)", color='#1E40AF', fontsize=7.5, fontweight='bold', ha='center')
    ax.text(324, 20.5, "Línea Simple: Participación Parcial\nLínea Doble: Participación Total",
            fontsize=6.5, ha='left', va='center', color='#4B5563')

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print(f"Peter Chen ER Diagram generated successfully at {output_path}")

if __name__ == '__main__':
    draw_chen_diagram(r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion_chen.png")
    # Also save as the primary image requested
    draw_chen_diagram(r"c:\xampp\htdocs\GDS.py\diagrama_entidad_relacion.png")
