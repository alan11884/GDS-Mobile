from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0022_reportevisita_personal'),
    ]

    operations = [
        migrations.AddField(
            model_name='report',
            name='cliente_telefono',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name='report',
            name='cliente_contacto',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
        migrations.AddField(
            model_name='report',
            name='ciudad',
            field=models.CharField(blank=True, max_length=255, null=True),
        ),
    ]
