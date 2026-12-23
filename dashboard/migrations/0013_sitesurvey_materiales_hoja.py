from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0012_sitesurvey_asistentes_levantamiento'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesurvey',
            name='materiales_hoja_original_name',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name='sitesurvey',
            name='materiales_hoja_path',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
    ]
