from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):
    dependencies = [('mobile_api','0001_initial'),migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [migrations.CreateModel(name='AdminActionReceipt11',fields=[
        ('event_id',models.UUIDField(primary_key=True,serialize=False)),
        ('module',models.CharField(max_length=40)),('target_id',models.PositiveBigIntegerField()),('action',models.CharField(max_length=100)),
        ('result',models.JSONField()),('created_at',models.DateTimeField(auto_now_add=True)),
        ('actor',models.ForeignKey(null=True,on_delete=django.db.models.deletion.SET_NULL,to=settings.AUTH_USER_MODEL)),
    ])]
