from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(
        name='MobileSession',
        fields=[
            ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
            ('access_hash', models.CharField(max_length=64, unique=True)),
            ('refresh_hash', models.CharField(max_length=64, unique=True)),
            ('credential_hash', models.CharField(max_length=64)),
            ('device_name', models.CharField(blank=True, max_length=120)),
            ('created_at', models.DateTimeField(auto_now_add=True)),
            ('access_expires_at', models.DateTimeField()),
            ('refresh_expires_at', models.DateTimeField(db_index=True)),
            ('revoked_at', models.DateTimeField(blank=True, null=True)),
            ('user', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='mobile_sessions', to=settings.AUTH_USER_MODEL)),
        ],
    )]
