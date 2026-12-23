from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0045_reportexpense_external_id_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='reportevisita',
            name='estado_documentacion',
            field=models.CharField(
                choices=[
                    ('pendiente', 'Pendiente'),
                    ('en_progreso', 'En progreso'),
                    ('finalizada', 'Finalizada'),
                ],
                db_index=True,
                default='pendiente',
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name='reportevisita',
            name='resumen_diario',
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name='reportevisita',
            name='finalizada_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='reportevisita',
            name='finalizada_por',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='visitas_documentadas_finalizadas',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
