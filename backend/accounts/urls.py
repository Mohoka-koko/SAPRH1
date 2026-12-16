# accounts/urls.py

from django.urls import path
from . import views

urlpatterns = [
    path('login/',  views.login_view,  name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('sesion/ping/', views.sesion_ping, name='sesion_ping'),
    path('sesion/expirada/', views.sesion_expirada, name='sesion_expirada'),
]
