from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('dashboard', '0003_notification'),
    ]

    operations = [
        migrations.CreateModel(
            name='ReportTechnicalMemory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('service_categories', models.JSONField(blank=True, default=list)),
                ('project_name', models.CharField(blank=True, max_length=255, null=True)),
                ('client_context', models.TextField(blank=True, null=True)),
                ('objective', models.TextField(blank=True, null=True)),
                ('audience', models.TextField(blank=True, null=True)),
                ('limitations', models.TextField(blank=True, null=True)),
                ('solution_overview', models.TextField(blank=True, null=True)),
                ('architecture', models.TextField(blank=True, null=True)),
                ('physical_connectivity', models.TextField(blank=True, null=True)),
                ('technologies', models.TextField(blank=True, null=True)),
                ('network_services', models.TextField(blank=True, null=True)),
                ('security_notes', models.TextField(blank=True, null=True)),
                ('equipment_inventory', models.TextField(blank=True, null=True)),
                ('credentials_notes', models.TextField(blank=True, null=True)),
                ('annexes', models.TextField(blank=True, null=True)),
                ('technical_tables', models.JSONField(blank=True, default=dict)),
                ('prepared_by', models.CharField(blank=True, max_length=255, null=True)),
                ('reviewed_by', models.CharField(blank=True, max_length=255, null=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('report', models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name='technical_memory', to='dashboard.report')),
            ],
            options={
                'db_table': 'report_technical_memories',
            },
        ),
    ]
