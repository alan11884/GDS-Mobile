from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0021_report_created_by'),
    ]

    operations = [
        migrations.AddField(
            model_name='reportevisita',
            name='personal',
            field=models.TextField(blank=True, null=True),
        ),
    ]
