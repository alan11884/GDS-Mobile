from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def backfill_validation_audit(apps, schema_editor):
    Cotizacion = apps.get_model('dashboard', 'Cotizacion')

    proyectista_statuses = ['validada_proyectista', 'rechazada_proyectista']
    admin_statuses = ['validada_admin', 'rechazada_admin']

    Cotizacion.objects.filter(
        status__in=proyectista_statuses,
        proyectista_reviewed_by__isnull=True,
    ).update(
        proyectista_reviewed_by=models.F('status_changed_by'),
        proyectista_reviewed_at=models.F('status_updated_at'),
    )

    Cotizacion.objects.filter(
        status__in=admin_statuses,
        admin_reviewed_by__isnull=True,
    ).update(
        admin_reviewed_by=models.F('status_changed_by'),
        admin_reviewed_at=models.F('status_updated_at'),
    )


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0019_sitesurveydiagram'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='cotizacion',
            name='admin_reviewed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='cotizacion',
            name='admin_reviewed_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='cotizaciones_revisadas_admin', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='cotizacion',
            name='proyectista_reviewed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='cotizacion',
            name='proyectista_reviewed_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='cotizaciones_revisadas_proyectista', to=settings.AUTH_USER_MODEL),
        ),
        migrations.RunPython(backfill_validation_audit, migrations.RunPython.noop),
    ]
