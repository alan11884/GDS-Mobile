from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0004_reporttechnicalmemory'),
    ]

    operations = [
        migrations.AddField(
            model_name='reporttechnicalmemory',
            name='image_placements',
            field=models.JSONField(blank=True, default=dict),
        ),
    ]
