# accounts/views.py

from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.http import require_POST


def login_view(request):
    """
    Vista del formulario de login.
    - GET:  muestra el formulario
    - POST: valida credenciales y redirige según el rol
    """

    # Si el usuario ya está logueado, redirigirlo directamente a su dashboard
    if request.user.is_authenticated:
        return redirect(request.user.get_dashboard_url())

    if request.method == 'POST':
        email    = request.POST.get('email', '').strip().lower()
        password = request.POST.get('password', '')

        # Validar que los campos no estén vacíos
        if not email or not password:
            messages.error(request, 'Por favor ingrese su correo y contraseña.')
            return render(request, 'accounts/login.html')

        # Autenticar al usuario con Django (verifica email + hash de contraseña)
        user = authenticate(request, username=email, password=password)

        if user is not None:
            if user.is_active:
                # Iniciar sesión (crea la cookie de sesión)
                login(request, user)

                # Registrar la fecha/hora del último acceso
                user.ultimo_acceso = timezone.now()
                user.save(update_fields=['ultimo_acceso'])

                # ─── REDIRECCIÓN POR ROL ───
                return redirect(user.get_dashboard_url())
            else:
                messages.error(request, 'Tu cuenta está desactivada. Contacta al administrador.')
        else:
            # Credenciales incorrectas — mensaje genérico por seguridad
            messages.error(request, 'Correo o contraseña incorrectos.')

        # Aviso cuando se llega acá porque la sesión se cerró por inactividad
    # (el texto sale de una lista fija: no se refleja nada que venga en la URL).
    aviso = None
    if request.method == 'GET' and request.GET.get('motivo') == 'inactividad':
        aviso = 'Tu sesión se cerró por inactividad. Ingresá nuevamente para continuar.'

    return render(request, 'accounts/login.html', {'aviso': aviso})


@login_required
def logout_view(request):
    """Cierra la sesión del usuario y redirige al login."""
    logout(request)
    messages.success(request, 'Has cerrado sesión correctamente.')
    return redirect('login')


def sesion_expirada(request):
    """
    Destino al que lleva static/js/sesion.js cuando el navegador detecta que se
    cumplió el tiempo de inactividad: cierra la sesión en el servidor (si seguía
    abierta) y muestra el login con el aviso correspondiente.
    """
    if request.user.is_authenticated:
        logout(request)
    return redirect(f"{reverse('login')}?motivo=inactividad")


@require_POST
def sesion_ping(request):
    """
    Latido: lo envía sesion.js (como máximo 1 vez por minuto) mientras detecta
    que el usuario está usando la pantalla, para que el servidor renueve la sesión
    aunque esa pantalla no esté haciendo otras peticiones (p. ej. completando un
    formulario largo). El middleware ya registró la actividad; acá solo se responde.
    """
    if not request.user.is_authenticated:
        return JsonResponse(
            {'sesion_expirada': True, 'login_url': f"{reverse('login')}?motivo=inactividad"},
            status=401,
        )
    return JsonResponse({'ok': True})