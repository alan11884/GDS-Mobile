from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('dashboard', '0034_reportgpsping'),
    ]

    operations = [
        migrations.AddField(
            model_name='report',
            name='firma_cliente',
            field=models.TextField(blank=True, null=True),
        ),
    ]
