from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0016_guiatecnica_labels'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesurvey',
            name='personal_ejecucion',
            field=models.TextField(blank=True, null=True),
        ),
    ]
