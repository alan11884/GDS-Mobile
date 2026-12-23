from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0011_report_site_survey'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesurvey',
            name='asistentes_levantamiento',
            field=models.TextField(blank=True, null=True),
        ),
    ]
