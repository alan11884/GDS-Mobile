from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0010_sitesurvey_nas_backup'),
    ]

    operations = [
        migrations.AddField(
            model_name='report',
            name='site_survey',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='reportes',
                to='dashboard.sitesurvey',
            ),
        ),
    ]
