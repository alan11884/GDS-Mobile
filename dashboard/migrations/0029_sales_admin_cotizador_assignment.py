from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('dashboard', '0028_reporttechnicalmemory_active_sections'),
    ]

    operations = [
        migrations.AddField(
            model_name='sitesurvey',
            name='cotizador_asignado',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='site_surveys_as_cotizador',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.CreateModel(
            name='SiteSurveyCotizadorAssignment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('assigned_by', models.ForeignKey(
                    blank=True,
                    null=True,
                    on_delete=django.db.models.deletion.SET_NULL,
                    related_name='created_cotizador_assignments',
                    to=settings.AUTH_USER_MODEL,
                )),
                ('cotizador', models.ForeignKey(
                    on_delete=django.db.models.deletion.PROTECT,
                    related_name='cotizador_assignments',
                    to=settings.AUTH_USER_MODEL,
                )),
                ('site_survey', models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='cotizador_assignments',
                    to='dashboard.sitesurvey',
                )),
            ],
            options={
                'db_table': 'site_survey_cotizador_assignments',
                'ordering': ['-created_at', '-id'],
            },
        ),
    ]
