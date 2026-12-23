from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ('accounts', '0003_alter_customuser_role'),
    ]

    operations = [
        migrations.AlterField(
            model_name='customuser',
            name='role',
            field=models.CharField(
                choices=[
                    ('admin', 'Administrador'),
                    ('admin_ventas', 'Administrador de ventas'),
                    ('proyectistas', 'Proyectista'),
                    ('cotizadores', 'Cotizador'),
                    ('tecnicos', 'Tecnico'),
                    ('soporte_tecnico', 'Soporte tecnico'),
                    ('cliente', 'Cliente'),
                ],
                default='tecnicos',
                max_length=50,
            ),
        ),
    ]
