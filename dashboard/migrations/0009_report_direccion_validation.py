from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0008_sitesurvey_soporte_materiales_changed_by_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='report',
            name='direccion_status',
            field=models.CharField(
                choices=[
                    ('pendiente', 'Direccion pendiente'),
                    ('validada', 'Direccion validada'),
                    ('rechazada', 'Corregir direccion'),
                ],
                default='pendiente',
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name='report',
            name='direccion_notas',
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='report',
            name='direccion_validated_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='validated_report_addresses',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='report',
            name='direccion_validated_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
