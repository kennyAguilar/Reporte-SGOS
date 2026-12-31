"""Límite de intentos fallidos de inicio de sesión.

Tras MAX_FALLOS intentos fallidos con un mismo usuario dentro de VENTANA_SEG,
ese usuario queda bloqueado BLOQUEO_SEG: mientras dure, el login se rechaza
sin revisar la contraseña. Así adivinar contraseñas por fuerza bruta deja de
ser viable (unos pocos intentos cada 15 minutos).

Decisiones:
- La clave es el nombre de usuario (en minúsculas), no la IP: detrás de
  Cloudflare y del proxy del hosting (Seenode / Render) la IP del cliente no
  es confiable (llega la del proxy o se puede falsear con cabeceras).
- Se aplica igual a usuarios que no existen, así el bloqueo no delata qué
  nombres de usuario son reales.
- Vive en la memoria de cada proceso: con N workers de gunicorn el límite
  efectivo se multiplica por N, y se reinicia en cada deploy. Basta para frenar la
  fuerza bruta sin agregar tablas ni dependencias.
"""
import threading
import time

MAX_FALLOS = 5
VENTANA_SEG = 15 * 60
BLOQUEO_SEG = 15 * 60
# Tope de entradas en memoria (ante intentos con miles de usuarios distintos).
_MAX_ENTRADAS = 5000

_lock = threading.Lock()
_registro = {}  # usuario -> {"fallos": [timestamps], "hasta": timestamp}


def _clave(username):
    return (username or "").strip().lower()


def segundos_bloqueado(username, ahora=None):
    """Segundos que faltan para que el usuario pueda reintentar (0 = libre)."""
    ahora = time.time() if ahora is None else ahora
    with _lock:
        entrada = _registro.get(_clave(username))
        if not entrada:
            return 0
        return max(0, int(entrada["hasta"] - ahora))


def registrar_fallo(username, ahora=None):
    """Anota un intento fallido. Devuelve True si con él quedó bloqueado."""
    ahora = time.time() if ahora is None else ahora
    clave = _clave(username)
    with _lock:
        if clave not in _registro and len(_registro) >= _MAX_ENTRADAS:
            _purgar(ahora)
        entrada = _registro.setdefault(clave, {"fallos": [], "hasta": 0})
        entrada["fallos"] = [t for t in entrada["fallos"] if ahora - t < VENTANA_SEG]
        entrada["fallos"].append(ahora)
        if len(entrada["fallos"]) >= MAX_FALLOS:
            entrada["hasta"] = ahora + BLOQUEO_SEG
            entrada["fallos"] = []
            return True
        return False


def limpiar(username):
    """Olvida los fallos del usuario (tras un login correcto)."""
    with _lock:
        _registro.pop(_clave(username), None)


def _purgar(ahora):
    """Libera memoria: descarta todo lo que no esté bloqueado en este momento."""
    for clave in [c for c, e in _registro.items() if e["hasta"] <= ahora]:
        del _registro[clave]
