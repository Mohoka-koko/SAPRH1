/* ============================================
   USUARIOS.JS — lógica exclusiva de Usuarios
============================================ */

// Lee la cookie CSRF sin romper si no existe
function getCsrfToken() {
    const match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : '';
}

/* ===== SWITCH DE ESTADO (activo / dado de baja) =====
   Reutiliza los endpoints existentes (usuarios-baja / usuarios-reactivar) y el
   modal de confirmación. El interruptor NO se mueve solo: el click se frena,
   se pide confirmación y el estado visual cambia únicamente cuando el
   servidor confirma la operación. */
let cambioEstadoEnCurso = false;

function confirmarBaja(chk) {
    document.getElementById('modal-titulo').textContent = 'Confirmar baja';
    document.getElementById('modal-mensaje').textContent =
        `¿Está seguro de que desea dar de baja a ${chk.dataset.nombre}?`;
    document.getElementById('btn-confirmar-accion').onclick = () => cambiarEstado(chk, 'baja');
    document.getElementById('modal-baja').style.display = 'flex';
}

function confirmarReactivar(chk) {
    document.getElementById('modal-titulo').textContent = 'Confirmar reactivación';
    document.getElementById('modal-mensaje').textContent =
        `¿Está seguro de que desea reactivar a ${chk.dataset.nombre}?`;
    document.getElementById('btn-confirmar-accion').onclick = () => cambiarEstado(chk, 'reactivar');
    document.getElementById('modal-baja').style.display = 'flex';
}

function cerrarModal() {
    document.getElementById('modal-baja').style.display = 'none';
}

// Cerrar el modal con Escape o haciendo clic fuera de la caja
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') cerrarModal();
});
document.getElementById('modal-baja')?.addEventListener('click', (e) => {
    if (e.target.id === 'modal-baja') cerrarModal();
});

// Bloquea/desbloquea todos los switches mientras hay una solicitud en proceso
function bloquearSwitchesEstado(bloquear) {
    document.querySelectorAll('.chk-estado').forEach((c) => {
        c.disabled = bloquear;
        c.closest('.switch-estado')?.classList.toggle('cargando', bloquear);
    });
}

// Refleja en pantalla un estado YA confirmado por el servidor
function aplicarEstado(chk, activo, data) {
    const id = chk.dataset.id;
    chk.checked = activo;
    chk.dataset.activo = activo ? 'true' : 'false';
    const label = chk.closest('.switch-estado');
    if (label) {
        label.title = activo
            ? 'Activo: deslizar para dar de baja'
            : 'Dado de baja: deslizar para reactivar';
    }
    document.getElementById(`fila-usuario-${id}`)?.classList.toggle('usuario-inactivo', !activo);
    const fechaBaja = document.getElementById(`fecha-baja-${id}`);
    if (fechaBaja) fechaBaja.textContent = activo ? '—' : (data.fecha_baja || '—');
}

async function cambiarEstado(chk, accion) {
    cerrarModal();
    if (cambioEstadoEnCurso) return;
    cambioEstadoEnCurso = true;
    bloquearSwitchesEstado(true);

    const url = accion === 'baja'
        ? `/admin-dashboard/usuarios-baja/${chk.dataset.id}/`
        : `/admin-dashboard/usuarios-reactivar/${chk.dataset.id}/`;
    try {
        const resp = await fetch(url, {
            method: 'POST',
            headers: {
                'X-CSRFToken': getCsrfToken(),
                'Content-Type': 'application/json',
            },
        });
        let data = {};
        try { data = await resp.json(); } catch (_) {}
        if (!resp.ok || !data.ok) throw new Error(data.error || `Error ${resp.status}`);

        aplicarEstado(chk, accion === 'reactivar', data);
        const nombre = data.nombre || chk.dataset.nombre;
        avisarPermiso(accion === 'baja'
            ? `${nombre} fue dado de baja.`
            : `${nombre} fue reactivado.`);
    } catch (err) {
        // El switch conserva su estado anterior (nunca se movió)
        avisarPermiso(`No se pudo ${accion === 'baja' ? 'dar de baja' : 'reactivar'}: ${err.message}`, 'error');
    } finally {
        bloquearSwitchesEstado(false);
        cambioEstadoEnCurso = false;
    }
}

document.querySelectorAll('.chk-estado').forEach((chk) => {
    chk.addEventListener('click', (e) => {
        // Se frena el cambio visual: lo decide el servidor tras la confirmación
        e.preventDefault();
        if (cambioEstadoEnCurso) return;
        // Durante el click el navegador ya invirtió chk.checked, así que NO sirve
        // para saber el estado actual. Se usa data-activo (estado real confirmado).
        const estaActivo = chk.dataset.activo === 'true';
        if (estaActivo) confirmarBaja(chk);       // activo  → se solicita BAJA
        else confirmarReactivar(chk);             // de baja → se solicita ALTA
    });
});

/* ===== ROL → ÁREA AUTOMÁTICO ===== */
const selectRol  = document.getElementById('nuevo-rol');
const selectArea = document.getElementById('select-area');
const areaHidden = document.getElementById('area-hidden');

if (selectRol && selectArea) {
    selectRol.addEventListener('change', function () {
        const rolesAdmin = ['admin', 'personal_administrativo', 'usuariovip'];
        if (rolesAdmin.includes(this.value)) {
            // El select deshabilitado no se envía: lo reemplaza el campo oculto
            selectArea.value    = 'todas';
            selectArea.disabled = true;
            areaHidden.value    = 'todas';
            areaHidden.disabled = false;
        } else {
            // El select se envía solo; el oculto se desactiva para no duplicar "area"
            selectArea.disabled = false;
            selectArea.value    = '';
            areaHidden.disabled = true;
        }
    });
}

/* ===== CONTROL DE ALERTA FLOTANTE DE ÉXITO ===== */
function cerrarAlertaFlotante() {
    const alerta = document.getElementById('alerta-flotante-exito');
    if (alerta) {
        alerta.style.transition = 'opacity 0.3s ease, transform 0.3s ease';
        alerta.style.opacity = '0';
        alerta.style.transform = 'translate(-50%, -20px)';
        setTimeout(() => alerta.remove(), 300);
    }
}

// Ocultar automáticamente después de 10 segundos
document.addEventListener('DOMContentLoaded', () => {
    const alerta = document.getElementById('alerta-flotante-exito');
    if (alerta) {
        setTimeout(() => {
            cerrarAlertaFlotante();
        }, 10000); // 10 segundos
    }
});


/* ===== PERMISO "IMPUTAR EN NEGATIVO" (solo Personal administrativo) =====
   El Administrador autoriza o quita, por usuario, la posibilidad de imputar
   sobre líneas sin saldo. La regla real se valida siempre en el backend. */
function avisarPermiso(mensaje, tipo = 'exito') {
    const toast = document.getElementById('toast');
    if (!toast) { alert(mensaje); return; }
    toast.className = 'toast ' + (tipo === 'error' ? 'toast-error' : 'toast-exito');
    toast.textContent = mensaje;
    toast.style.display = 'block';
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => { toast.style.display = 'none'; }, 3500);
}

// Cuenta regresiva: la autorización vence sola (el backend es quien manda;
// esto solo refleja el estado en pantalla). Se usa el tiempo RESTANTE que
// informa el servidor, para no depender del reloj del navegador.
function fijarVencimiento(chk, segundos) {
    if (segundos > 0) chk.dataset.deadline = String(Date.now() + segundos * 1000);
    else delete chk.dataset.deadline;
}

function refrescarPermiso(chk, avisarVencida) {
    const texto = chk.parentElement.querySelector('.chk-saldo-negativo-texto');
    if (!texto) return;
    const deadline = Number(chk.dataset.deadline || 0);
    if (chk.checked && deadline) {
        const rest = Math.ceil((deadline - Date.now()) / 1000);
        if (rest > 0) {
            const mm = String(Math.floor(rest / 60)).padStart(2, '0');
            const ss = String(rest % 60).padStart(2, '0');
            texto.textContent = `Autorizado · vence en ${mm}:${ss}`;
            return;
        }
        // Venció: se desmarca en pantalla (en el servidor ya dejó de valer)
        chk.checked = false;
        delete chk.dataset.deadline;
        if (avisarVencida) avisarPermiso(`La autorización de ${chk.dataset.nombre} venció.`);
    }
    texto.textContent = chk.checked ? 'Autorizado' : 'No autorizado';
}

document.querySelectorAll('.chk-saldo-negativo').forEach((chk) => {
    fijarVencimiento(chk, Number(chk.dataset.restante || 0));
    refrescarPermiso(chk, false);

    chk.addEventListener('change', async () => {
        const permitir = chk.checked;
        chk.disabled = true;
        try {
            const resp = await fetch(`/api/usuarios/${chk.dataset.id}/permiso-saldo-negativo/`, {
                method: 'POST',
                headers: {
                    'X-CSRFToken': getCsrfToken(),
                    'Content-Type': 'application/json',
                },
                body: JSON.stringify({ permitir }),
            });
            let data = {};
            try { data = await resp.json(); } catch (_) {}
            if (!resp.ok || !data.ok) throw new Error(data.error || `Error ${resp.status}`);

            fijarVencimiento(chk, permitir ? Number(data.restante_segundos || 0) : 0);
            refrescarPermiso(chk, false);
            avisarPermiso(permitir
                ? `${data.nombre} puede imputar en negativo durante ${data.duracion_minutos} minutos.`
                : `Se quitó la autorización a ${data.nombre}.`);
        } catch (err) {
            chk.checked = !permitir;   // vuelve al estado anterior
            refrescarPermiso(chk, false);
            avisarPermiso(`No se pudo cambiar el permiso: ${err.message}`, 'error');
        } finally {
            chk.disabled = false;
        }
    });
});

setInterval(() => {
    document.querySelectorAll('.chk-saldo-negativo').forEach((chk) => {
        if (chk.checked && chk.dataset.deadline) refrescarPermiso(chk, true);
    });
}, 1000);