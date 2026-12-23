import os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.patches import FancyBboxPatch
from PIL import Image

def build_diagram(theme='light', output_path='diagrama_entidad_relacion.png'):
    fig = plt.figure(figsize=(32, 22), dpi=250)
    ax = fig.add_subplot(111)
    ax.set_xlim(0, 320)
    ax.set_ylim(0, 220)
    ax.axis('off')

    is_dark = (theme == 'dark')

    bg_color = '#0F172A' if is_dark else '#F8FAFC'
    fig.patch.set_facecolor(bg_color)
    ax.set_facecolor(bg_color)

    card_bg = '#1E293B' if is_dark else '#FFFFFF'
    border_default = '#334155' if is_dark else '#CBD5E1'
    text_primary = '#F8FAFC' if is_dark else '#0F172A'
    text_secondary = '#94A3B8' if is_dark else '#64748B'

    # Title Box
    title_box_fc = '#1E293B' if is_dark else '#FFFFFF'
    title_box_ec = '#38BDF8' if is_dark else '#0284C7'
    title_box = FancyBboxPatch((10, 202), 300, 14, boxstyle="round,pad=0.5,rounding_size=1.5",
                               fc=title_box_fc, ec=title_box_ec, lw=2.5)
    ax.add_patch(title_box)
    ax.text(160, 210, "SISTEMA GDS - MODELO ENTIDAD - RELACIÓN (MER / ERD)", 
            color=text_primary, fontsize=22, fontweight='bold', ha='center', va='center', fontfamily='sans-serif')
    ax.text(160, 205, "Base de Datos MySQL • Django 4.2 / Python 3.14 • Arquitectura Integral: Levantamientos, Cotizaciones, Reportes y Memorias Técnicas",
            color=text_secondary, fontsize=11, ha='center', va='center', fontfamily='sans-serif')

    # Color Palette per Module
    COLORS = {
        'auth': {'header': '#0284C7' if is_dark else '#0369A1', 'border': '#38BDF8' if is_dark else '#0284C7'},
        'catalog': {'header': '#0D9488' if is_dark else '#0F766E', 'border': '#2DD4BF' if is_dark else '#0D9488'},
        'survey': {'header': '#4F46E5' if is_dark else '#4338CA', 'border': '#818CF8' if is_dark else '#4F46E5'},
        'quote': {'header': '#D97706' if is_dark else '#B45309', 'border': '#FBBF24' if is_dark else '#D97706'},
        'report': {'header': '#7C3AED' if is_dark else '#6D28D9', 'border': '#A78BFA' if is_dark else '#7C3AED'},
        'notif': {'header': '#E11D48' if is_dark else '#BE123C', 'border': '#FB7185' if is_dark else '#E11D48'},
    }

    entities = {
        'users': {
            'module': 'auth', 'x': 10, 'y': 195, 'w': 42, 'h': 40,
            'title': 'users (CustomUser)',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('  ', 'name', 'VARCHAR(255)'),
                ('UQ', 'username', 'VARCHAR(255)'),
                ('UQ', 'email', 'VARCHAR(254)'),
                ('  ', 'password', 'VARCHAR(128)'),
                ('  ', 'role', 'VARCHAR(50) [admin|tec...]'),
                ('  ', 'photo', 'VARCHAR(255) NULL'),
                ('  ', 'is_active / is_staff', 'BOOLEAN'),
                ('  ', 'is_superuser', 'BOOLEAN'),
                ('  ', 'created_at', 'DATETIME'),
                ('  ', 'updated_at', 'DATETIME'),
            ]
        },
        'notifications': {
            'module': 'notif', 'x': 10, 'y': 148, 'w': 42, 'h': 36,
            'title': 'notifications',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'recipient_id', 'BIGINT -> users'),
                ('FK', 'actor_id', 'BIGINT -> users NULL'),
                ('  ', 'title', 'VARCHAR(180)'),
                ('  ', 'body', 'TEXT'),
                ('  ', 'link_url', 'VARCHAR(255)'),
                ('  ', 'level', 'VARCHAR(20) [info|warn...]'),
                ('  ', 'category', 'VARCHAR(80)'),
                ('  ', 'target_type / id', 'VARCHAR(80), INT'),
                ('  ', 'read_at', 'DATETIME NULL'),
                ('  ', 'created_at', 'DATETIME'),
            ]
        },
        'guias_tecnicas': {
            'module': 'catalog', 'x': 10, 'y': 105, 'w': 42, 'h': 30,
            'title': 'guias_tecnicas',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('UQ', 'key', 'VARCHAR(90)'),
                ('UQ', 'nombre', 'VARCHAR(255)'),
                ('  ', 'icon', 'VARCHAR(50)'),
                ('  ', 'keywords', 'TEXT NULL'),
                ('  ', 'is_active', 'BOOLEAN'),
                ('FK', 'created_by_id', 'BIGINT -> users'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'vehicles': {
            'module': 'catalog', 'x': 10, 'y': 68, 'w': 42, 'h': 22,
            'title': 'vehicles',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('  ', 'nombre', 'VARCHAR(255)'),
                ('  ', 'placas', 'VARCHAR(255) NULL'),
                ('  ', 'created_at', 'DATETIME'),
                ('  ', 'updated_at', 'DATETIME'),
            ]
        },
        'clientes': {
            'module': 'catalog', 'x': 60, 'y': 195, 'w': 46, 'h': 28,
            'title': 'clientes',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('IX', 'nombre', 'VARCHAR(255)'),
                ('  ', 'direccion', 'TEXT NULL'),
                ('  ', 'telefono / contacto', 'VARCHAR(255)'),
                ('  ', 'ciudad', 'VARCHAR(255) NULL'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'site_surveys': {
            'module': 'survey', 'x': 114, 'y': 195, 'w': 54, 'h': 72,
            'title': 'site_surveys',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('  ', 'titulo_proyecto', 'VARCHAR(255)'),
                ('  ', 'fecha / horario', 'DATE, TIME'),
                ('  ', 'cliente_nombre / contacto', 'VARCHAR(255)'),
                ('FK', 'cliente_ref_id', 'BIGINT -> clientes'),
                ('  ', 'proyectista / tecnico', 'VARCHAR(255)'),
                ('  ', 'cotizador_nombre', 'VARCHAR(255)'),
                ('  ', 'asistentes / personal', 'TEXT NULL'),
                ('  ', 'descripcion / area', 'TEXT NULL'),
                ('  ', 'materiales_sugeridos', 'TEXT NULL'),
                ('  ', 'soporte_materiales_st', 'VARCHAR(50)'),
                ('FK', 'soporte_mat_changed_by', 'BIGINT -> users'),
                ('  ', 'status', 'VARCHAR(50) [apto|val...]'),
                ('FK', 'status_changed_by_id', 'BIGINT -> users'),
                ('  ', 'lat / lng / ciudad', 'DECIMAL, VARCHAR'),
                ('  ', 'nas_sync_status / path', 'VARCHAR, TEXT'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'site_survey_photos': {
            'module': 'survey', 'x': 60, 'y': 160, 'w': 46, 'h': 30,
            'title': 'site_survey_photos',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'site_survey_id', 'BIGINT -> site_surveys'),
                ('  ', 'path', 'VARCHAR(255)'),
                ('  ', 'categoria / descripcion', 'VARCHAR, TEXT'),
                ('  ', 'incluir_documento', 'BOOLEAN'),
                ('  ', 'descartada', 'BOOLEAN'),
                ('FK', 'user_id', 'BIGINT -> users'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'site_survey_diagrams': {
            'module': 'survey', 'x': 60, 'y': 123, 'w': 46, 'h': 29,
            'title': 'site_survey_diagrams',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'site_survey_id', 'BIGINT -> site_surveys'),
                ('  ', 'origen', "VARCHAR(20) [gds|cliente]"),
                ('  ', 'path / original_name', 'VARCHAR(255)'),
                ('  ', 'descripcion', 'TEXT NULL'),
                ('FK', 'user_id', 'BIGINT -> users'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'site_survey_activities': {
            'module': 'survey', 'x': 60, 'y': 87, 'w': 46, 'h': 25,
            'title': 'site_survey_activities',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'site_survey_id', 'BIGINT -> site_surveys'),
                ('FK', 'user_id', 'BIGINT -> users'),
                ('  ', 'event', 'VARCHAR(50)'),
                ('  ', 'field', 'VARCHAR(100) NULL'),
                ('  ', 'created_at', 'DATETIME'),
            ]
        },
        'cotizaciones': {
            'module': 'quote', 'x': 114, 'y': 115, 'w': 54, 'h': 46,
            'title': 'cotizaciones',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'site_survey_id', 'BIGINT -> site_surveys'),
                ('FK', 'user_id', 'BIGINT -> users (Cotizador)'),
                ('  ', 'monto', 'DECIMAL(15,2) NULL'),
                ('  ', 'comentarios', 'TEXT NULL'),
                ('  ', 'archivo_path / nombre', 'VARCHAR(255)'),
                ('  ', 'status', 'VARCHAR(50) [validada...]'),
                ('  ', 'observaciones_proy / admin', 'TEXT NULL'),
                ('FK', 'status_changed_by_id', 'BIGINT -> users'),
                ('FK', 'proyectista_rev_by_id', 'BIGINT -> users'),
                ('FK', 'admin_rev_by_id', 'BIGINT -> users'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'reports': {
            'module': 'report', 'x': 180, 'y': 195, 'w': 54, 'h': 64,
            'title': 'reports (Reportes de Servicio)',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('  ', 'fecha / horario', 'DATE, TIME'),
                ('  ', 'cliente / direccion / tel', 'VARCHAR, TEXT'),
                ('  ', 'ciudad / tecnicos', 'VARCHAR, TEXT'),
                ('  ', 'proyectista / cotizado_por', 'TEXT NULL'),
                ('  ', 'tipo_servicio / cotiz_num', 'VARCHAR(255)'),
                ('  ', 'inst_especif / descripcion', 'TEXT NULL'),
                ('  ', 'falla / solucion / extras', 'VARCHAR, TEXT'),
                ('  ', 'validado_por / forma_pago', 'VARCHAR(255)'),
                ('FK', 'site_survey_id', 'BIGINT -> site_surveys'),
                ('FK', 'vehicle_id', 'BIGINT -> vehicles'),
                ('FK', 'created_by_id', 'BIGINT -> users'),
                ('  ', 'notas / timestamps', 'TEXT, DATETIME'),
            ]
        },
        'report_technical_memories': {
            'module': 'report', 'x': 244, 'y': 195, 'w': 66, 'h': 64,
            'title': 'report_technical_memories (1:1)',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'report_id', 'BIGINT -> reports (UNIQUE)'),
                ('  ', 'project_name / client_ctx', 'VARCHAR, TEXT'),
                ('  ', 'service_categories', 'JSON'),
                ('  ', 'objective / audience / limit', 'TEXT'),
                ('  ', 'solution_overview / arch', 'TEXT'),
                ('  ', 'physical_conn / technologies', 'TEXT'),
                ('  ', 'network_services / security', 'TEXT'),
                ('  ', 'equipment_inventory / creds', 'TEXT'),
                ('  ', 'technical_tables / images', 'JSON'),
                ('  ', 'content_blocks / annexes', 'JSON, TEXT'),
                ('  ', 'prepared_by / reviewed_by', 'VARCHAR(255)'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'report_photos': {
            'module': 'report', 'x': 180, 'y': 123, 'w': 54, 'h': 29,
            'title': 'report_photos',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'report_id', 'BIGINT -> reports'),
                ('FK', 'user_id', 'BIGINT -> users'),
                ('  ', 'path', 'VARCHAR(255)'),
                ('  ', 'descripcion', 'TEXT NULL'),
                ('  ', 'incluir_documento', 'BOOLEAN'),
                ('  ', 'descartada', 'BOOLEAN'),
                ('  ', 'created_at / updated_at', 'DATETIME'),
            ]
        },
        'report_materials': {
            'module': 'report', 'x': 244, 'y': 123, 'w': 32, 'h': 25,
            'title': 'report_materials',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'report_id', 'BIGINT -> reports'),
                ('FK', 'user_id', 'BIGINT -> users'),
                ('  ', 'nombre', 'VARCHAR(255)'),
                ('  ', 'cantidad', 'INTEGER'),
                ('  ', 'created_at', 'DATETIME'),
            ]
        },
        'reporte_visitas': {
            'module': 'report', 'x': 280, 'y': 123, 'w': 30, 'h': 25,
            'title': 'reporte_visitas',
            'fields': [
                ('PK', 'id', 'BIGINT AUTO'),
                ('FK', 'reporte_id', 'BIGINT -> reports'),
                ('  ', 'fecha', 'DATE'),
                ('  ', 'hora_inicio / fin', 'TIME'),
                ('  ', 'personal', 'TEXT NULL'),
                ('  ', 'created_at', 'DATETIME'),
            ]
        },
    }

    # Render entities
    for name, ent in entities.items():
        x, y, w, h = ent['x'], ent['y'] - ent['h'], ent['w'], ent['h']
        mod = ent['module']
        c = COLORS[mod]

        # Card shadow if light mode
        if not is_dark:
            shadow = FancyBboxPatch((x + 0.5, y - 0.5), w, h, boxstyle="round,pad=0.3,rounding_size=0.8",
                                    fc='#E2E8F0', ec='none')
            ax.add_patch(shadow)

        # Body Box
        box = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.3,rounding_size=0.8",
                             fc=card_bg, ec=c['border'], lw=1.6)
        ax.add_patch(box)

        # Header Box
        header_h = 4.2
        header_box = FancyBboxPatch((x, y + h - header_h), w, header_h,
                                    boxstyle="round,pad=0.3,rounding_size=0.8",
                                    fc=c['header'], ec=c['border'], lw=1.2)
        ax.add_patch(header_box)

        # Header text
        ax.text(x + w/2, y + h - header_h/2, ent['title'],
                color='#FFFFFF', fontsize=9.2, fontweight='bold', ha='center', va='center', fontfamily='sans-serif')

        # Fields
        cur_y = y + h - header_h - 1.8
        for badge, fname, ftype in ent['fields']:
            badge_color = '#B45309' if not is_dark else '#F59E0B'
            if badge == 'FK':
                badge_color = '#0284C7' if not is_dark else '#38BDF8'
            elif badge in ('UQ', 'IX'):
                badge_color = '#7C3AED' if not is_dark else '#A855F7'
            
            ax.text(x + 1.2, cur_y, f"[{badge}]" if badge.strip() else "    ",
                    color=badge_color, fontsize=7.2, fontweight='bold', va='center', fontfamily='monospace')
            ax.text(x + 6.5, cur_y, fname,
                    color=text_primary, fontsize=7.5, fontweight='bold' if badge in ('PK', 'FK') else 'normal',
                    va='center', fontfamily='sans-serif')
            ax.text(x + w - 1.2, cur_y, ftype,
                    color=text_secondary, fontsize=7.0, ha='right', va='center', fontfamily='sans-serif')
            
            cur_y -= 2.3

    # Draw relation helper
    def draw_relation(p1, p2, label="", card1="1", card2="N", color="#64748B", lw=1.8):
        x1, y1 = p1
        x2, y2 = p2
        ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=lw,
                                    mutation_scale=14))
        
        mx, my = (x1 + x2)/2, (y1 + y2)/2
        lbl_bg = '#0F172A' if is_dark else '#FFFFFF'
        if label:
            ax.text(mx, my + 1.2, label, color=color, fontsize=7.5, fontweight='bold',
                    ha='center', va='center', bbox=dict(boxstyle="round,pad=0.2", fc=lbl_bg, ec=color, lw=0.8))
        if card1:
            ax.text(x1 + (1.5 if x2 > x1 else -1.5), y1 + 1.2, card1,
                    color=text_primary, fontsize=7.5, fontweight='bold', ha='center', va='center')
        if card2:
            ax.text(x2 + (-2.5 if x2 > x1 else 2.5), y2 + 1.2, card2,
                    color=text_primary, fontsize=7.5, fontweight='bold', ha='center', va='center')

    # Relations
    draw_relation((106, 180), (114, 180), label="1:N registra", card1="1", card2="N", color="#0D9488")
    draw_relation((141, 123), (141, 115), label="1:N cotiza", card1="1", card2="N", color="#D97706")
    draw_relation((168, 175), (180, 175), label="1:N ejecuta", card1="1", card2="N", color="#4F46E5")
    draw_relation((234, 163), (244, 163), label="1:1 memoria técnica", card1="1", card2="1", color="#7C3AED", lw=2.2)
    draw_relation((207, 131), (207, 123), label="1:N fotos", card1="1", card2="N", color="#7C3AED")
    draw_relation((234, 140), (244, 136), label="1:N materiales", card1="1", card2="N", color="#7C3AED")
    draw_relation((234, 133), (280, 133), label="1:N visitas", card1="1", card2="N", color="#7C3AED")
    draw_relation((52, 79), (180, 145), label="1:N vehículo", card1="1", card2="N", color="#0D9488")
    draw_relation((114, 165), (106, 165), label="1:N fotos", card1="1", card2="N", color="#4F46E5")
    draw_relation((114, 150), (106, 138), label="1:N planos/diagramas", card1="1", card2="N", color="#4F46E5")
    draw_relation((114, 135), (106, 100), label="1:N bitácora", card1="1", card2="N", color="#4F46E5")
    draw_relation((31, 155), (31, 148), label="1:N notifica", card1="1", card2="N", color="#E11D48")
    draw_relation((31, 112), (31, 105), label="1:N crea", card1="1", card2="N", color="#0284C7")
    draw_relation((52, 185), (114, 185), label="1:N valida / elabora", card1="1", card2="N", color="#0284C7")
    draw_relation((52, 170), (114, 105), label="1:N cotiza / aprueba", card1="1", card2="N", color="#D97706")

    # Legend at bottom
    leg_box = FancyBboxPatch((10, 8), 300, 24, boxstyle="round,pad=0.5,rounding_size=1.2",
                             fc=card_bg, ec=border_default, lw=1.5)
    ax.add_patch(leg_box)
    
    ax.text(160, 26, "CONVENCIONES Y SIMBOLOGÍA DEL DIAGRAMA ENTIDAD - RELACIÓN", color=text_primary,
            fontsize=12, fontweight='bold', ha='center', va='center')

    leg_items = [
        ("Usuarios & Gobernanza", COLORS['auth']['header']),
        ("Catálogos Base (Clientes, Vehículos)", COLORS['catalog']['header']),
        ("Levantamientos (Site Surveys)", COLORS['survey']['header']),
        ("Costeo & Cotizaciones", COLORS['quote']['header']),
        ("Reportes de Servicio & Memorias", COLORS['report']['header']),
        ("Notificaciones del Sistema", COLORS['notif']['header']),
    ]
    
    lx = 22
    for title, col in leg_items:
        tag = FancyBboxPatch((lx, 15), 38, 6.5, boxstyle="round,pad=0.3,rounding_size=0.6",
                             fc=col, ec='#FFFFFF', lw=0.8)
        ax.add_patch(tag)
        ax.text(lx + 19, 18.2, title, color='#FFFFFF', fontsize=7.8, fontweight='bold', ha='center', va='center')
        lx += 45

    card_text = "Notación: [PK] Llave Primaria • [FK] Llave Foránea • [UQ] Clave Única • [IX] Índice de Rendimiento • Flecha: Relación 1 a N / 1 a 1"
    ax.text(160, 11, card_text, color=text_secondary, fontsize=8.5, ha='center', va='center')

    plt.tight_layout()
    plt.savefig(output_path, dpi=300, bbox_inches='tight', facecolor=fig.get_facecolor(), edgecolor='none')
    plt.close()
    print(f"Generated {output_path} ({theme} theme)")

if __name__ == '__main__':
    build_diagram(theme='light', output_path='diagrama_entidad_relacion.png')
    build_diagram(theme='dark', output_path='diagrama_entidad_relacion_dark.png')
