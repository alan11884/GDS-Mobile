from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0023_report_client_contact_fields'),
    ]

    operations = [
        migrations.AddField(
            model_name='reportphoto',
            name='incluir_documento',
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name='reportphoto',
            name='descartada',
            field=models.BooleanField(default=False),
        ),
    ]
