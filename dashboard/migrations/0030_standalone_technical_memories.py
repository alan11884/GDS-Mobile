from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('dashboard', '0029_sales_admin_cotizador_assignment'),
    ]

    operations = [
        migrations.AlterField(
            model_name='reporttechnicalmemory',
            name='report',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='technical_memory',
                to='dashboard.report',
            ),
        ),
        migrations.AddField(
            model_name='reporttechnicalmemory',
            name='created_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='technical_memories',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(model_name='reporttechnicalmemory', name='client_name', field=models.CharField(blank=True, max_length=255, null=True)),
        migrations.AddField(model_name='reporttechnicalmemory', name='client_address', field=models.TextField(blank=True, null=True)),
        migrations.AddField(model_name='reporttechnicalmemory', name='client_phone', field=models.CharField(blank=True, max_length=255, null=True)),
        migrations.AddField(model_name='reporttechnicalmemory', name='client_contact', field=models.CharField(blank=True, max_length=255, null=True)),
        migrations.AddField(model_name='reporttechnicalmemory', name='client_city', field=models.CharField(blank=True, max_length=255, null=True)),
        migrations.AddField(model_name='reporttechnicalmemory', name='service_date', field=models.DateField(blank=True, null=True)),
        migrations.AddField(model_name='reporttechnicalmemory', name='service_type', field=models.CharField(blank=True, max_length=255, null=True)),
    ]
