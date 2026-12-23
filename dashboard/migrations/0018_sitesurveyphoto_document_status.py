from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0017_sitesurvey_personal_ejecucion'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesurveyphoto',
            name='incluir_documento',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='sitesurveyphoto',
            name='descartada',
            field=models.BooleanField(default=False),
        ),
    ]
