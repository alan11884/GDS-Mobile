from django.conf import settings
from django.db import models


class MobileSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='mobile_sessions')
    access_hash = models.CharField(max_length=64, unique=True)
    refresh_hash = models.CharField(max_length=64, unique=True)
    credential_hash = models.CharField(max_length=64)
    device_name = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    access_expires_at = models.DateTimeField()
    refresh_expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

class AdminActionReceipt11(models.Model):
    event_id = models.UUIDField(primary_key=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    module = models.CharField(max_length=40)
    target_id = models.PositiveBigIntegerField()
    action = models.CharField(max_length=100)
    result = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

from django.core.files.storage import FileSystemStorage
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from pathlib import Path
import hashlib
import uuid
import zipfile


def update_storage():
    return FileSystemStorage(location=getattr(settings, 'APK_ROOT', Path(settings.BASE_DIR) / 'private_apks'))


def update_path(instance, filename):
    return f'{uuid.uuid4().hex}.apk'


class AppRelease(models.Model):
    code = models.PositiveIntegerField('Código de versión (versionCode)', unique=True, validators=[MinValueValidator(1)])
    version = models.CharField('Versión visible', max_length=40)
    notes = models.TextField('Novedades', max_length=1500, blank=True)
    apk = models.FileField('APK firmado', storage=update_storage, upload_to=update_path)
    mandatory = models.BooleanField('Obligatoria', default=False, help_text='Sin marcar, el usuario puede elegir Más tarde.')
    published = models.BooleanField('Publicada', default=False, help_text='Se ofrece el código publicado más alto. Una versión obligatoria anterior también obliga a quienes aún no la instalaron.')
    sha256 = models.CharField(max_length=64, editable=False)
    size = models.PositiveIntegerField(editable=False)

    class Meta:
        ordering = ['-code']
        verbose_name = 'actualización de GDS Móvil'
        verbose_name_plural = 'Actualizaciones de GDS Móvil'

    def __str__(self):
        return f'{self.version} ({self.code})'

    def clean(self):
        if not self.apk or self.apk._committed:
            return
        if not self.apk.name.lower().endswith('.apk') or self.apk.size > 100 * 1024**2:
            raise ValidationError({'apk': 'Selecciona un APK de hasta 100 MB.'})
        try:
            with zipfile.ZipFile(self.apk) as archive:
                archive.getinfo('AndroidManifest.xml')
                archive.getinfo('classes.dex')
        except (KeyError, zipfile.BadZipFile):
            raise ValidationError({'apk': 'El archivo no tiene estructura de APK.'})
        self.apk.seek(0)
        digest = hashlib.sha256()
        for chunk in self.apk.chunks():
            digest.update(chunk)
        self.sha256 = digest.hexdigest()
        self.size = self.apk.size
        self.apk.seek(0)


def material_storage():
    return FileSystemStorage(location=getattr(settings, 'MATERIAL_ROOT', Path(settings.BASE_DIR) / 'private_materials'))


def material_path(instance, filename):
    return f'{instance.report_id}/{uuid.uuid4().hex}.{instance.extension}'


class MaterialList(models.Model):
    report = models.ForeignKey('dashboard.Report', related_name='material_lists', on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    created = models.DateTimeField(auto_now_add=True)
    extension = models.CharField(max_length=4)
    attachment = models.FileField(storage=material_storage, upload_to=material_path)

    class Meta:
        ordering = ['-pk']


class MaterialReceipt(models.Model):
    document = models.ForeignKey(MaterialList, related_name='receipts', on_delete=models.CASCADE)
    technician = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    name = models.CharField(max_length=255)
    received = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['document', 'technician'], name='unique_material_receipt')]


class MaterialReturn(models.Model):
    receipt = models.ForeignKey(MaterialReceipt, related_name='returns', on_delete=models.CASCADE)
    event = models.UUIDField(unique=True)
    material = models.CharField(max_length=160)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.CharField(max_length=30)
    created = models.DateTimeField(auto_now_add=True)


class WarehouseConfirmation(models.Model):
    entry = models.OneToOneField(MaterialReturn, related_name='confirmation', on_delete=models.CASCADE)
    receiver = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    name = models.CharField(max_length=255)
    confirmed_at = models.DateTimeField(auto_now_add=True)
