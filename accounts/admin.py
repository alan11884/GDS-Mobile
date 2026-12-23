from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import CustomUser


@admin.register(CustomUser)
class CustomUserAdmin(UserAdmin):
    model = CustomUser
    list_display  = ('email', 'name', 'username', 'role', 'is_staff', 'is_active')
    list_filter   = ('role', 'is_staff', 'is_active')
    search_fields = ('email', 'name', 'username')
    ordering      = ('email',)

    fieldsets = (
        (None,          {'fields': ('email', 'password')}),
        ('Información', {'fields': ('name', 'username', 'role', 'photo')}),
        ('Permisos',    {'fields': ('is_staff', 'is_active', 'is_superuser', 'groups', 'user_permissions')}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields':  ('email', 'name', 'username', 'role', 'password1', 'password2', 'is_staff', 'is_active'),
        }),
    )
