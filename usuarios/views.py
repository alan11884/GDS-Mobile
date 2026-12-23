from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from accounts.models import CustomUser
from dashboard.notifications import admins_and, notify_roles, notify_users
from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction
import json


def admin_required(view_func):
    """Decorator that requires the user to be an admin."""
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.role != 'admin':
            messages.error(request, 'No tienes permisos para esta sección.')
            return redirect('dashboard')
        return view_func(request, *args, **kwargs)
    return wrapper


@admin_required
def index(request):
    usuarios = CustomUser.objects.order_by('name')
    return render(request, 'usuarios/index.html', {'usuarios': usuarios})


@admin_required
def create(request):
    return render(request, 'usuarios/create.html', {'old': {}})


def _render_create_with_error(request, message):
    messages.error(request, message)
    return render(request, 'usuarios/create.html', {'old': request.POST})


@admin_required
def store(request):
    if request.method != 'POST':
        return redirect('usuarios.create')

    username = request.POST.get('username', '').strip()
    name = request.POST.get('name', '').strip()
    email = request.POST.get('email', '').strip()
    role = request.POST.get('role', 'proyectistas')
    password = request.POST.get('password', '')
    valid_roles = {choice[0] for choice in CustomUser.ROLE_CHOICES}

    if not username or not name or not email or not password:
        return _render_create_with_error(request, 'Nombre, usuario, correo y contraseña son obligatorios.')

    if role not in valid_roles:
        return _render_create_with_error(request, 'Selecciona un rol válido para el usuario.')

    if len(password) < 8:
        return _render_create_with_error(request, 'La contraseña debe tener al menos 8 caracteres.')

    if CustomUser.objects.filter(username=username).exists():
        return _render_create_with_error(request, f'El nombre de usuario "{username}" ya está en uso.')

    if CustomUser.objects.filter(email=email).exists():
        return _render_create_with_error(request, f'El correo electrónico "{email}" ya está registrado por otro usuario.')

    try:
        with transaction.atomic():
            user = CustomUser.objects.create_user(
                username=username,
                name=name,
                email=email,
                role=role,
                password=password,
                is_staff=(role == 'admin'),
            )

            # Handle profile photo upload
            if request.FILES.get('photo'):
                photo = request.FILES['photo']
                path = default_storage.save(f'personal/{photo.name}', photo)
                user.photo = path
                user.save(update_fields=['photo', 'updated_at'])
    except IntegrityError:
        return _render_create_with_error(request, 'No se pudo crear el usuario. Verifique que el usuario y correo no estén duplicados.')
    except ValueError as e:
        return _render_create_with_error(request, str(e))
    except Exception as e:
        return _render_create_with_error(request, f'No se pudo crear el usuario: {e}')

    try:
        notify_users(
            admins_and([user, request.user]),
            title=f'Usuario creado: {name}',
            body=f'{request.user.name} creo una cuenta con rol {role}.',
            link_url='/usuarios/',
            level='success',
            category='usuarios',
            target_type='usuario',
            target_id=user.id,
            actor=request.user,
        )
    except Exception:
        pass
    messages.success(request, f'Usuario "{name}" creado con éxito.')
    return redirect('usuarios.index')


@admin_required
def edit(request, pk):
    usuario = get_object_or_404(CustomUser, pk=pk)
    return render(request, 'usuarios/edit.html', {'usuario': usuario})


@admin_required
def update(request, pk):
    if request.method != 'POST':
        return redirect('usuarios.index')

    usuario = get_object_or_404(CustomUser, pk=pk)
    name = request.POST.get('name', '').strip()
    email = request.POST.get('email', '').strip()
    role = request.POST.get('role', usuario.role)

    if not name:
        messages.error(request, 'El nombre es obligatorio.')
        return redirect('usuarios.edit', pk=pk)

    if not email:
        messages.error(request, 'El correo electrónico es obligatorio.')
        return redirect('usuarios.edit', pk=pk)

    if CustomUser.objects.filter(email=email).exclude(pk=pk).exists():
        messages.error(request, f'El correo electrónico "{email}" ya está registrado por otro usuario.')
        return redirect('usuarios.edit', pk=pk)

    usuario.name = name
    usuario.email = email
    usuario.role = role

    new_password = request.POST.get('password', '')
    if new_password:
        if len(new_password) < 8:
            messages.error(request, 'La contraseña debe tener al menos 8 caracteres.')
            return redirect('usuarios.edit', pk=pk)
        usuario.set_password(new_password)

    if request.FILES.get('photo'):
        from django.core.files.storage import default_storage
        photo = request.FILES['photo']
        path = default_storage.save(f'personal/{photo.name}', photo)
        usuario.photo = path

    try:
        usuario.save()
    except IntegrityError:
        messages.error(request, 'No se pudo actualizar el usuario. El correo electrónico podría estar duplicado.')
        return redirect('usuarios.edit', pk=pk)
    notify_users(
        admins_and([usuario, request.user]),
        title=f'Usuario actualizado: {usuario.name}',
        body=f'{request.user.name} actualizo datos o permisos de esta cuenta.',
        link_url='/usuarios/',
        level='info',
        category='usuarios',
        target_type='usuario',
        target_id=usuario.id,
        actor=request.user,
    )
    messages.success(request, f'Usuario "{usuario.name}" actualizado.')
    return redirect('usuarios.index')


@admin_required
def destroy(request, pk):
    if request.method != 'POST':
        return redirect('usuarios.index')

    usuario = get_object_or_404(CustomUser, pk=pk)
    if usuario == request.user:
        messages.error(request, 'No puedes eliminar tu propia cuenta.')
        return redirect('usuarios.index')

    nombre = usuario.name
    usuario_id = usuario.id
    usuario.delete()
    notify_roles(
        ['admin'],
        title=f'Usuario eliminado: {nombre}',
        body=f'{request.user.name} elimino una cuenta del sistema.',
        link_url='/usuarios/',
        level='danger',
        category='usuarios',
        target_type='usuario',
        target_id=usuario_id,
        actor=request.user,
    )
    messages.success(request, f'Usuario "{nombre}" eliminado.')
    return redirect('usuarios.index')


@login_required
def get_personnel_api(request):
    """Returns list of personnel as JSON for the report/survey form selects."""
    usuarios = []
    for user in CustomUser.objects.order_by('name'):
        usuarios.append({
            'id': user.id,
            'name': user.name,
            'role': user.role,
            'photo': user.get_photo_url() if user.photo else '',
        })
    return JsonResponse(usuarios, safe=False)
