from django.db import migrations


GUIDE_LABELS = {
    'Infraestructura': 'Canalización',
    'Cerco': 'Cerco Eléctrico',
    'Energia': 'Energía',
    'Telefonia': 'Telefonía IP',
    'PlantaExterior': 'Planta Exterior',
    'AlarmaIntrusion': 'Alarma Intrusión',
    'Incendios': 'Contra Incendios',
    'AmplificadoresCelular': 'Señal Celular',
    'Seguridad': 'Control Acceso',
}


def update_labels(apps, schema_editor):
    GuiaTecnica = apps.get_model('dashboard', 'GuiaTecnica')
    for key, nombre in GUIDE_LABELS.items():
        GuiaTecnica.objects.filter(key=key).update(nombre=nombre)


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0015_guiatecnica'),
    ]

    operations = [
        migrations.RunPython(update_labels, migrations.RunPython.noop),
    ]
