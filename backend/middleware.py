# middleware.py
#
# Control de sesión por INACTIVIDAD.
#
#   · Mientras el usuario trabaja, la sesión se renueva sola (no hay un tope
#     de "1 hora desde que ingresó").
#   · Si pasa SESION_INACTIVIDAD_SEGUNDOS sin actividad, se cierra.
#
# Qué cuenta como "actividad": cualquier petición del usuario (navegar, guardar,
# autoguardado de borradores, el latido que envía static/js/sesion.js mientras hay
# movimiento en pantalla). NO cuenta lo que el navegador pide solo, sin que el
# usuario haga nada (p. ej. el refresco de saldos de la imputación): esas
# peticiones llevan la cabecera X-Actividad-Pasiva: 1 y se ignoran, porque si no
# una pantalla abandonada mantendría la sesión abierta para siempre.

import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import logout
from django.http import JsonResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

# Clave dentro de request.session donde se guarda el instante (epoch, segundos)
# de la última actividad real.
CLAVE_SESION = 'ultima_actividad_ts'

# Cabecera que ponen los scripts en las peticiones automáticas (no del usuario).
CABECERA_PASIVA = 'X-Actividad-Pasiva'

# Cada cuánto, como máximo, se refleja la actividad en la tabla de usuarios
# (alimenta el "activo / inactivo" del panel de usuarios). Evita un UPDATE por petición.
INTERVALO_REGISTRO_BD = timedelta(seconds=60)

_REDIRECCIONES = (301, 302, 303, 307, 308)


class ActualizarActividadMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        autenticado = request.user.is_authenticated

        if autenticado and not self._es_ruta_de_salida(request):
            ahora = time.time()
            ultima = request.session.get(CLAVE_SESION)
            limite = settings.SESION_INACTIVIDAD_SEGUNDOS + settings.SESION_GRACIA_SEGUNDOS

            # ── ¿Se pasó del tiempo de inactividad? → cerrar la sesión ──
            if ultima is not None and ahora - ultima > limite:
                logout(request)
                return self._respuesta_sesion_expirada(request)

            # ── Sigue vigente: renovar solo si fue actividad real del usuario ──
            if not self._es_pasiva(request):
                request.session[CLAVE_SESION] = ahora
                self._registrar_en_bd(request.user)
            elif ultima is None:
                # Sesión anterior a este control: arrancar el reloj desde ahora.
                request.session[CLAVE_SESION] = ahora

        response = self.get_response(request)

        # Sin sesión y la vista mandó al login: si pidió un fetch/AJAX, un
        # redirect HTML no sirve (el script recibiría la página de login y fallaría
        # en silencio). Se responde 401 con un JSON que sesion.js sabe interpretar.
        if not autenticado:
            return self._convertir_redireccion_a_login(request, response)

        return response

    # ─────────────────────────────────────────────────────────────────────
    @staticmethod
    def _es_pasiva(request):
        return request.headers.get(CABECERA_PASIVA) == '1'

    @staticmethod
    def _es_ruta_de_salida(request):
        """/logout/ y /sesion/expirada/ cierran la sesión por su cuenta."""
        return request.path in (reverse('logout'), reverse('sesion_expirada'))

    @staticmethod
    def _espera_json(request):
        """True si la petición viene de fetch/XHR y no de una navegación."""
        h = request.headers
        if h.get('X-Requested-With') == 'XMLHttpRequest':
            return True
        if 'application/json' in h.get('Accept', ''):
            return True
        modo = h.get('Sec-Fetch-Mode')          # lo envían los navegadores actuales
        return bool(modo) and modo != 'navigate'

    @staticmethod
    def _url_login_expirada():
        return f"{reverse('login')}?motivo=inactividad"

    def _respuesta_sesion_expirada(self, request):
        url = self._url_login_expirada()
        if self._espera_json(request):
            return JsonResponse({'sesion_expirada': True, 'login_url': url}, status=401)
        return redirect(url)

    def _convertir_redireccion_a_login(self, request, response):
        if response.status_code not in _REDIRECCIONES or not self._espera_json(request):
            return response
        login_url = reverse('login')
        destino = response.headers.get('Location', '')
        if request.path != login_url and destino.startswith(login_url):
            return JsonResponse(
                {'sesion_expirada': True, 'login_url': self._url_login_expirada()},
                status=401,
            )
        return response

    @staticmethod
    def _registrar_en_bd(user):
        ahora = timezone.now()
        previa = user.ultima_actividad
        if previa is None or ahora - previa >= INTERVALO_REGISTRO_BD:
            user.__class__._default_manager.filter(pk=user.pk).update(ultima_actividad=ahora)
            user.ultima_actividad = ahora