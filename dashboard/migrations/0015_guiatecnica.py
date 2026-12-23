from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


DEFAULT_GUIDES = [
    ('Networking', 'Networking', 'wifi', 'redes, networking, wifi, switch, access point, ap, vlan'),
    ('CCTV', 'Videovigilancia', 'video', 'cctv, videovigilancia, camara, nvr, dvr'),
    ('Infraestructura', 'Canalizacion', 'layers', 'canalizacion, conduit, charola, tuberia, infraestructura'),
    ('Seguridad', 'Control Acceso', 'shield-check', 'control acceso, control de acceso, biometrico, tarjeta, chapa'),
    ('Cerco', 'Cerco Electrico', 'zap', 'cerco, cerca electrica, cerco electrico, energizador, perimetral'),
    ('CableadoEstructurado', 'Cableado Estructurado', 'cable', 'cableado estructurado, cat6, cat 6, patch panel, nodo'),
    ('Energia', 'Energia', 'battery-charging', 'energia, ups, tierra fisica, respaldo, electrico'),
    ('Telefonia', 'Telefonia IP', 'phone', 'telefonia, voip, sip, conmutador, extension'),
    ('Datacenter', 'Datacenter', 'database', 'datacenter, data center, servidor, storage, rack'),
    ('PlantaExterior', 'Planta Exterior', 'utility-pole', 'planta exterior, red publica, fibra optica, poste, subterranea'),
    ('Firewalls', 'Firewalls', 'shield', 'firewall, vpn, seguridad de redes, filtrado, utm'),
    ('AlarmaIntrusion', 'Alarma Intrusion', 'siren', 'alarma, intrusion, sensor, barrera infrarroja, perimetral'),
    ('Incendios', 'Contra Incendios', 'flame', 'incendio, humo, temperatura, deteccion, supresion'),
    ('PacienteEnfermera', 'Paciente-Enfermera', 'heart-pulse', 'paciente, enfermera, hospital, llamado, habitacion'),
    ('Radioenlaces', 'Radioenlaces', 'radio-tower', 'radioenlace, radio enlace, antena, linea de vista, multipunto'),
    ('AmplificadoresCelular', 'Senal Celular', 'signal', 'senal celular, repetidor, amplificador, cobertura celular'),
    ('ControlAccesoVehicular', 'Acceso Vehicular', 'door-open', 'acceso vehicular, peatonal, barrera, torniquete, placas'),
    ('ControlAsistencia', 'Control Asistencia', 'scan-face', 'control asistencia, asistencia, checador, biometrico, facial'),
]


def seed_default_guides(apps, schema_editor):
    GuiaTecnica = apps.get_model('dashboard', 'GuiaTecnica')
    for key, nombre, icon, keywords in DEFAULT_GUIDES:
        GuiaTecnica.objects.update_or_create(
            key=key,
            defaults={
                'nombre': nombre,
                'icon': icon,
                'keywords': keywords,
                'is_active': True,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('dashboard', '0014_cliente_sitesurvey_cliente_ref'),
    ]

    operations = [
        migrations.CreateModel(
            name='GuiaTecnica',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('key', models.SlugField(max_length=90, unique=True)),
                ('nombre', models.CharField(max_length=255, unique=True)),
                ('icon', models.CharField(default='wrench', max_length=50)),
                ('keywords', models.TextField(blank=True, null=True)),
                ('is_active', models.BooleanField(default=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='guias_tecnicas_creadas', to=settings.AUTH_USER_MODEL)),
            ],
            options={
                'db_table': 'guias_tecnicas',
                'ordering': ['nombre'],
            },
        ),
        migrations.RunPython(seed_default_guides, migrations.RunPython.noop),
    ]
