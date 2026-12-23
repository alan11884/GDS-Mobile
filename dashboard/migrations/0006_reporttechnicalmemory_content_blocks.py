from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0005_reporttechnicalmemory_image_placements'),
    ]

    operations = [
        migrations.AddField(
            model_name='reporttechnicalmemory',
            name='content_blocks',
            field=models.JSONField(blank=True, default=list),
        ),
    ]
