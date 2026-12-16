# accounts/context_processors.py

from django.conf import settings


def sesion(request):
    """Pasa a los templates los tiempos de inactividad para static/js/sesion.js."""
    return {
        'SESION_INACTIVIDAD_SEGUNDOS': settings.SESION_INACTIVIDAD_SEGUNDOS,
        'SESION_AVISO_SEGUNDOS': settings.SESION_AVISO_SEGUNDOS,
    }