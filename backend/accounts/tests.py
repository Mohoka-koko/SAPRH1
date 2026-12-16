# accounts/tests.py
#
# Pruebas del cierre de sesión por inactividad (middleware.py + vistas de sesión).
# Ejecutar con:  python manage.py test accounts

import time

from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.test import TestCase, override_settings
from django.urls import include, path

from middleware import CLAVE_SESION

# Tiempos chicos y fijos para que los tests no dependan del .env
TIEMPOS = dict(SESION_INACTIVIDAD_SEGUNDOS=600, SESION_GRACIA_SEGUNDOS=120)
LIMITE = 600 + 120


@login_required
def _pagina_protegida(request):
    return HttpResponse('protegida')


@login_required
def _api_protegida(request):
    return HttpResponse('{"ok": true}', content_type='application/json')


# URLconf mínimo: las URLs reales de accounts + dos vistas protegidas de juguete,
# así estos tests no dependen de la base ni de las plantillas de los paneles.
urlpatterns = [
    path('', include('accounts.urls')),
    path('pagina/', _pagina_protegida, name='pagina_protegida'),
    path('api/dato/', _api_protegida, name='api_protegida'),
]


@override_settings(ROOT_URLCONF='accounts.tests', **TIEMPOS)
class InactividadTests(TestCase):

    def setUp(self):
        self.user = get_user_model().objects.create_user(
            email='a@b.com', password='x', nombre='Ana', rol='admin')
        self.client.force_login(self.user)

    def _envejecer(self, segundos):
        """Simula que la última actividad fue hace `segundos`."""
        s = self.client.session
        s[CLAVE_SESION] = time.time() - segundos
        s.save()

    def _ts(self):
        return self.client.session[CLAVE_SESION]

    # ── 1. El reclamo original: trabajar no debe cortar la sesión ──────────
    def test_actividad_renueva_la_sesion_aunque_pase_mas_que_el_limite_desde_el_login(self):
        # Pasaron 11 min desde la última actividad (< 12 min de límite): sigue viva
        # y se renueva. Repetido, la sesión dura más que el límite total desde el login.
        for _ in range(3):
            self._envejecer(LIMITE - 60)
            r = self.client.get('/pagina/')
            self.assertEqual(r.status_code, 200)
            self.assertLess(time.time() - self._ts(), 5)   # se renovó

    # ── 2. Lo que faltaba: la inactividad cierra la sesión ─────────────────
    def test_inactividad_cierra_la_sesion_y_redirige_al_login(self):
        self._envejecer(LIMITE + 5)
        r = self.client.get('/pagina/')
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.headers['Location'], '/login/?motivo=inactividad')
        # La sesión quedó cerrada de verdad
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.get('/pagina/').status_code, 302)

    def test_inactividad_en_fetch_responde_401_json(self):
        self._envejecer(LIMITE + 5)
        r = self.client.get('/api/dato/', headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(r.status_code, 401)
        self.assertTrue(r.json()['sesion_expirada'])
        self.assertEqual(r.json()['login_url'], '/login/?motivo=inactividad')

    def test_fetch_detectado_por_sec_fetch_mode(self):
        self._envejecer(LIMITE + 5)
        r = self.client.get('/api/dato/', headers={'Sec-Fetch-Mode': 'cors'})
        self.assertEqual(r.status_code, 401)

    def test_navegacion_normal_no_se_confunde_con_fetch(self):
        self._envejecer(LIMITE + 5)
        r = self.client.get('/pagina/', headers={'Sec-Fetch-Mode': 'navigate'})
        self.assertEqual(r.status_code, 302)

    # ── 3. El polling automático NO mantiene viva la sesión ────────────────
    def test_peticion_pasiva_no_renueva(self):
        self._envejecer(300)
        antes = self._ts()
        r = self.client.get('/api/dato/', headers={'X-Actividad-Pasiva': '1'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._ts(), antes)

    def test_peticion_pasiva_no_salva_una_sesion_vencida(self):
        self._envejecer(LIMITE + 5)
        r = self.client.get('/api/dato/', headers={'X-Actividad-Pasiva': '1',
                                                   'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(r.status_code, 401)

    def test_peticion_pasiva_no_actualiza_ultima_actividad_en_bd(self):
        self.user.refresh_from_db()
        self.assertIsNone(self.user.ultima_actividad)
        self.client.get('/api/dato/', headers={'X-Actividad-Pasiva': '1'})
        self.user.refresh_from_db()
        self.assertIsNone(self.user.ultima_actividad)

    def test_peticion_activa_si_actualiza_ultima_actividad_en_bd(self):
        self.client.get('/pagina/')
        self.user.refresh_from_db()
        self.assertIsNotNone(self.user.ultima_actividad)

    # ── 4. El latido ───────────────────────────────────────────────────────
    def test_latido_renueva_la_sesion(self):
        self._envejecer(LIMITE - 30)
        r = self.client.post('/sesion/ping/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {'ok': True})
        self.assertLess(time.time() - self._ts(), 5)

    def test_latido_con_sesion_vencida_da_401(self):
        self._envejecer(LIMITE + 5)
        r = self.client.post('/sesion/ping/', headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(r.status_code, 401)
        self.assertTrue(r.json()['sesion_expirada'])

    def test_latido_solo_acepta_post(self):
        self.assertEqual(self.client.get('/sesion/ping/').status_code, 405)

    # ── 5. Sesiones y rutas especiales ─────────────────────────────────────
    def test_sesion_anterior_al_cambio_arranca_el_reloj_sin_cerrarse(self):
        s = self.client.session
        s.pop(CLAVE_SESION, None)
        s.save()
        self.assertEqual(self.client.get('/pagina/').status_code, 200)
        self.assertIn(CLAVE_SESION, self.client.session)

    def test_sesion_expirada_cierra_y_muestra_el_login_con_aviso(self):
        r = self.client.get('/sesion/expirada/')
        self.assertRedirects(r, '/login/?motivo=inactividad', fetch_redirect_response=False)
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_sesion_expirada_sin_sesion_no_falla(self):
        self.client.logout()
        r = self.client.get('/sesion/expirada/')
        self.assertEqual(r.status_code, 302)

    def test_logout_tarde_no_cuenta_como_expiracion(self):
        self._envejecer(LIMITE + 5)
        r = self.client.get('/logout/')
        self.assertEqual(r.headers['Location'], '/login/')   # logout normal, sin "inactividad"

    def test_usuario_sin_sesion_en_fetch_recibe_401_en_vez_de_html_de_login(self):
        self.client.logout()
        r = self.client.get('/api/dato/', headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(r.status_code, 401)
        self.assertTrue(r.json()['sesion_expirada'])

    def test_usuario_sin_sesion_navegando_sigue_yendo_al_login(self):
        self.client.logout()
        r = self.client.get('/pagina/')
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers['Location'].startswith('/login/'))

    def test_la_pagina_de_login_no_se_convierte_en_401(self):
        self.client.logout()
        r = self.client.get('/login/', headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(r.status_code, 200)

    def test_login_muestra_aviso_solo_con_motivo_conocido(self):
        self.client.logout()
        con = self.client.get('/login/?motivo=inactividad')
        self.assertContains(con, 'se cerró por inactividad')
        raro = self.client.get('/login/?motivo=<script>alert(1)</script>')
        self.assertNotContains(raro, 'alert(1)')
        self.assertNotContains(raro, 'inactividad')