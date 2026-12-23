from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models


class CustomUserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError('El email es obligatorio')
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault('role', 'admin')
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, password, **extra_fields)


class CustomUser(AbstractBaseUser, PermissionsMixin):
    ROLE_CHOICES = [
        ('admin', 'Administrador'),
        ('almacen', 'Almacén'),
        ('admin_ventas', 'Administrador de ventas'),
        ('proyectistas', 'Proyectista'),
        ('cotizadores', 'Cotizador'),
        ('tecnicos', 'Tecnico'),
        ('soporte_tecnico', 'Soporte tecnico'),
        ('cliente', 'Cliente'),
    ]

    name     = models.CharField(max_length=255)
    username = models.CharField(max_length=255, unique=True)
    email    = models.EmailField(unique=True)
    role     = models.CharField(max_length=50, choices=ROLE_CHOICES, default='tecnicos')
    photo    = models.CharField(max_length=255, blank=True, null=True)

    # Django auth fields
    is_active    = models.BooleanField(default=True)
    is_staff     = models.BooleanField(default=False)
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    objects = CustomUserManager()

    USERNAME_FIELD  = 'email'
    REQUIRED_FIELDS = ['name', 'username']

    class Meta:
        db_table = 'users'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'

    def __str__(self):
        return f'{self.name} ({self.email})'

    @property
    def is_admin(self):
        return self.role == 'admin'

    @property
    def is_sales_admin(self):
        return self.role == 'admin_ventas'

    @property
    def is_tecnico(self):
        return self.role in ['tecnico', 'tecnicos']

    def get_photo_url(self):
        if self.photo:
            return f'/media/{self.photo}'
        return '/static/accounts/img/default.jpg'
