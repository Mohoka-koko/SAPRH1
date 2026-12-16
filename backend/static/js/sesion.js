/*
 * sesion.js — Cierre de sesión por inactividad (lado navegador).
 *
 * Hace tres cosas:
 *   1. Detecta actividad real del usuario (mouse, teclado, scroll, toque) y se lo
 *      avisa al servidor con un latido (máx. 1 por minuto). Sin esto, quien pasa
 *      mucho rato completando un formulario sin guardar perdería la sesión aunque
 *      esté trabajando.
 *   2. Si no hay actividad durante SESION_INACTIVIDAD_SEGUNDOS, cierra la sesión
 *      (sin cartel previo).
 *   3. Si el servidor responde que la sesión ya no existe (401 con
 *      sesion_expirada), lleva al login en vez de dejar la pantalla rota.
 *
 * El servidor (middleware.py) es quien decide en última instancia; este script
 * se encarga de la experiencia en pantalla. Con varias pestañas abiertas la
 * actividad se comparte (localStorage): trabajar en una mantiene viva a las demás.
 *
 * Configuración: atributos data-* del <script> (ver accounts/_sesion_script.html).
 */
(function () {
    "use strict";

    var script = document.currentScript;
    if (!script) return;

    var INACTIVIDAD_MS = Number(script.dataset.inactividad) * 1000;
    var PING_URL = script.dataset.pingUrl;
    var EXPIRADA_URL = script.dataset.expiradaUrl;
    var LOGIN_URL = script.dataset.loginUrl || "/login/";

    if (!(INACTIVIDAD_MS > 0) || !PING_URL || !EXPIRADA_URL) return;

    var LATIDO_CADA_MS = 60 * 1000;

    // ── Estado compartido entre pestañas (con respaldo en memoria) ───────────
    var K_ACTIVIDAD = "sesion:ultima_actividad";
    var K_LATIDO = "sesion:ultimo_latido";
    var memActividad = Date.now();
    var memLatido = Date.now();

    function leer(clave, respaldo) {
        try {
            var v = Number(window.localStorage.getItem(clave));
            return v > 0 ? v : respaldo;
        } catch (e) {
            return respaldo;
        }
    }

    function guardar(clave, valor) {
        try { window.localStorage.setItem(clave, String(valor)); } catch (e) { /* sin storage: queda en memoria */ }
    }

    function marcarActividad(t) {
        memActividad = t;
        guardar(K_ACTIVIDAD, t);
    }

    function marcarLatido(t) {
        memLatido = t;
        guardar(K_LATIDO, t);
    }

    // Cargar esta página ya es actividad (el servidor también la cuenta).
    var inicio = Date.now();
    marcarActividad(inicio);
    marcarLatido(inicio);

    // ── Redirecciones ────────────────────────────────────────────────────────
    var redirigiendo = false;
    var cierreDisparado = false;

    function irA(url) {
        if (redirigiendo) return;
        redirigiendo = true;
        window.location.replace(url);
        // Si el navegador mostró "¿Salir de la página?" por cambios sin guardar y el
        // usuario se quedó, se habilita un nuevo intento más adelante.
        window.setTimeout(function () { redirigiendo = false; }, 5000);
    }

    function cerrarPorInactividad() {
        if (cierreDisparado) return;
        cierreDisparado = true;
        irA(EXPIRADA_URL);
    }

    // ── Interceptar fetch: si el servidor dice "sesión vencida", ir al login ─
    var fetchOriginal = window.fetch ? window.fetch.bind(window) : null;
    if (fetchOriginal) {
        window.fetch = function () {
            return fetchOriginal.apply(null, arguments).then(function (resp) {
                if (resp.status === 401) {
                    resp.clone().json().then(function (datos) {
                        if (datos && datos.sesion_expirada) {
                            irA(datos.login_url || (LOGIN_URL + "?motivo=inactividad"));
                        }
                    }).catch(function () { /* no era JSON: no es asunto nuestro */ });
                }
                return resp;
            });
        };
    }

    // ── Latido al servidor ───────────────────────────────────────────────────
    function csrf() {
        var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
        return m ? decodeURIComponent(m[1]) : "";
    }

    var latidoEnCurso = false;

    function enviarLatido() {
        if (latidoEnCurso || !fetchOriginal) return;
        latidoEnCurso = true;
        var anterior = memLatido;
        // Se marca antes de enviar para que otra pestaña no mande uno duplicado.
        marcarLatido(Date.now());
        window.fetch(PING_URL, {
            method: "POST",
            credentials: "same-origin",
            cache: "no-store",
            headers: { "X-CSRFToken": csrf(), "X-Requested-With": "XMLHttpRequest" }
        }).catch(function () {
            // Sin red: reintentar en ~10 s en lugar de esperar otro minuto.
            marcarLatido(Math.min(anterior, Date.now() - LATIDO_CADA_MS + 10000));
        }).then(function () {
            latidoEnCurso = false;
        });
    }

    // ── Detección de actividad del usuario ───────────────────────────────────
    var ultimoRegistro = 0;

    function alHaberActividad() {
        var ahora = Date.now();
        if (ahora - ultimoRegistro < 1000) return;   // no escribir storage en cada mousemove
        ultimoRegistro = ahora;
        cierreDisparado = false;
        marcarActividad(ahora);
    }

    ["mousedown", "mousemove", "keydown", "wheel", "touchstart", "scroll", "input", "click"]
        .forEach(function (evento) {
            document.addEventListener(evento, alHaberActividad, { capture: true, passive: true });
        });

    // ── Reloj ────────────────────────────────────────────────────────────────
    // Se compara contra Date.now() (no se cuentan ticks) para que sea correcto
    // aunque el navegador frene los timers de una pestaña en segundo plano o la
    // computadora haya estado suspendida.
    function tick() {
        var ahora = Date.now();
        var actividad = Math.max(memActividad, leer(K_ACTIVIDAD, memActividad));
        var inactivo = ahora - actividad;

        if (inactivo >= INACTIVIDAD_MS) {
            cerrarPorInactividad();
            return;
        }

        var ultimoLatido = Math.max(memLatido, leer(K_LATIDO, memLatido));
        if (actividad > ultimoLatido && ahora - ultimoLatido >= LATIDO_CADA_MS) {
            enviarLatido();
        }
    }

    window.setInterval(tick, 1000);
    document.addEventListener("visibilitychange", function () {
        if (document.visibilityState === "visible") tick();
    });
})();