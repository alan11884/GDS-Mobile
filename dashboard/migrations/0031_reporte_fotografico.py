from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ('dashboard', '0030_standalone_technical_memories'),
    ]

    operations = [
        migrations.CreateModel(
            name='ReporteFotografico',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('fecha', models.DateField(blank=True, null=True)),
                ('cliente', models.CharField(blank=True, max_length=255, null=True)),
                ('direccion', models.TextField(blank=True, null=True)),
                ('servicio', models.TextField(blank=True, null=True)),
                ('introduccion', models.TextField(blank=True, null=True)),
                ('preparado_por', models.CharField(blank=True, max_length=255, null=True)),
                ('revisado_por', models.CharField(blank=True, max_length=255, null=True)),
                ('firma_nombre', models.CharField(blank=True, max_length=255, null=True)),
                ('firma_cargo', models.CharField(blank=True, max_length=255, null=True)),
                ('firma_path', models.CharField(blank=True, max_length=255, null=True)),
                ('sections', models.JSONField(blank=True, default=list)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('created_by', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reportes_fotograficos_creados', to=settings.AUTH_USER_MODEL)),
                ('report', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reportes_fotograficos', to='dashboard.report')),
                ('site_survey', models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reportes_fotograficos', to='dashboard.sitesurvey')),
            ],
            options={'db_table': 'reportes_fotograficos', 'ordering': ['-updated_at', '-id']},
        ),
        migrations.CreateModel(
            name='ReporteFotograficoFoto',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('path', models.CharField(max_length=255)),
                ('caption', models.TextField(blank=True, null=True)),
                ('section_index', models.PositiveIntegerField(default=0)),
                ('orden', models.PositiveIntegerField(default=0)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('reporte', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='fotos', to='dashboard.reportefotografico')),
            ],
            options={'db_table': 'reporte_fotografico_fotos', 'ordering': ['section_index', 'orden', 'id']},
        ),
    ]
