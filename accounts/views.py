from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.urls import reverse

def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    
    error_message = None
    username = ""
    
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            messages.success(request, f"¡Bienvenido de nuevo, {user.name}!")
            next_url = request.GET.get('next')
            if next_url:
                return redirect(next_url)
            return redirect('dashboard')
        else:
            error_message = "Las credenciales proporcionadas no coinciden con nuestros registros."
            messages.error(request, error_message)
            
    return render(request, 'auth/login.html', {
        'error_message': error_message,
        'username': username
    })

def logout_view(request):
    logout(request)
    messages.info(request, "Has cerrado sesión correctamente.")
    response = redirect('login')
    response['Cache-Control'] = 'no-cache, no-store, must-revalidate, private, max-age=0'
    response['Pragma'] = 'no-cache'
    response['Expires'] = '0'
    return response
