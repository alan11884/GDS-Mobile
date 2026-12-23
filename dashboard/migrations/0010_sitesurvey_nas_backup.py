from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0009_report_direccion_validation'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesurvey',
            name='nas_sync_status',
            field=models.CharField(
                choices=[
                    ('disabled', 'Respaldo NAS desactivado'),
                    ('pending', 'Pendiente de respaldo NAS'),
                    ('synced', 'Respaldado en NAS'),
                    ('error', 'Error de respaldo NAS'),
                ],
                default='disabled',
                max_length=50,
            ),
        ),
        migrations.AddField(
            model_name='sitesurvey',
            name='nas_path',
            field=models.TextField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='sitesurvey',
            name='nas_last_sync_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='sitesurvey',
            name='nas_error',
            field=models.TextField(blank=True, null=True),
        ),
    ]
