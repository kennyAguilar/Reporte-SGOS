"""Autenticación y control de sesión de SGOS.

La sesión vive en una cookie firmada (no hay sesiones guardadas en el
servidor). Para que los cambios hechos en Configuración afecten también a las
sesiones YA abiertas, las vistas protegidas vuelven a consultar al usuario en
la base de datos:

- Si fue eliminado o desactivado, su sesión se cierra.
- Si su contraseña cambió (él mismo o un admin la restableció), su sesión se
  cierra: la cookie guarda una huella del hash de la contraseña, que deja de
  coincidir. Quien cambia su propia contraseña renueva la huella y sigue
  conectado; sus sesiones en otros equipos se cierran.
- El rol de administrador se toma de la base, no de lo que diga la cookie.

Las vistas normales verifican como máximo cada REVALIDAR_CADA_SEG segundos,
para no sumar una consulta a cada página; las de administración, siempre.
"""
import hashlib
import hmac
import time
from functools import wraps

from flask import abort, current_app, flash, redirect, session, url_for

from repositories import usuarios_repository

# Segundos entre verificaciones contra la base para las vistas normales.
REVALIDAR_CADA_SEG = 60


def huella_password(password_hash):
    """Huella del hash de contraseña (HMAC con la SECRET_KEY) para la cookie.

    La cookie de sesión está firmada pero NO cifrada: cualquiera que la tenga
    puede leerla. Por eso no se guarda el hash, sino una huella que sin la
    SECRET_KEY no sirve para nada.
    """
    clave = current_app.secret_key
    if isinstance(clave, str):
        clave = clave.encode()
    return hmac.new(clave, (password_hash or "").encode(), hashlib.sha256).hexdigest()[:32]


def iniciar_sesion(user):
    """Abre la sesión de un usuario recién autenticado."""
    csrf = session.get("_csrf_token")  # el token CSRF sobrevive al login
    session.clear()
    if csrf:
        session["_csrf_token"] = csrf
    # Permanente = expira tras PERMANENT_SESSION_LIFETIME sin actividad.
    session.permanent = True
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["is_admin"] = bool(user["is_admin"])
    session["pwd"] = huella_password(user["password_hash"])
    session["verificado"] = int(time.time())


def renovar_huella(password_hash=None):
    """Mantiene abierta la sesión actual tras cambiar la PROPIA contraseña.

    Sin `password_hash` lo lee de la base. Si esa lectura falla, la sesión se
    cerrará en la próxima verificación (falla hacia el lado seguro).
    """
    if password_hash is None:
        try:
            user = usuarios_repository.get_user_by_id(session.get("user_id"))
        except Exception:
            current_app.logger.exception("No se pudo renovar la huella de la sesión")
            return
        password_hash = user["password_hash"] if user else None
    if password_hash:
        session["pwd"] = huella_password(password_hash)
        session["verificado"] = int(time.time())


def _sesion_vigente(forzar=False):
    """Devuelve None si la sesión sigue válida, o la respuesta que la cierra.

    Si la base no responde se corta con 503: sin poder verificar al usuario
    no se entrega la página.
    """
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("auth.login"))

    ahora = int(time.time())
    if not forzar and ahora - session.get("verificado", 0) < REVALIDAR_CADA_SEG:
        return None

    try:
        user = usuarios_repository.get_user_by_id(user_id)
    except Exception:
        current_app.logger.exception("No se pudo verificar la sesión del usuario %s", user_id)
        abort(503)

    if not user or not user.get("activo", True):
        motivo = "Tu cuenta ya no está activa. Contacta al administrador."
    elif not hmac.compare_digest(
        session.get("pwd") or "", huella_password(user["password_hash"])
    ):
        motivo = "Tu sesión expiró o tu contraseña cambió. Inicia sesión nuevamente."
    else:
        motivo = None

    if motivo:
        session.clear()
        flash(motivo, "error")
        return redirect(url_for("auth.login"))

    # Rol y nombre vigentes: un admin pudo cambiarlos desde Configuración.
    if session.get("is_admin") != bool(user["is_admin"]):
        session["is_admin"] = bool(user["is_admin"])
    if session.get("username") != user["username"]:
        session["username"] = user["username"]
    session["verificado"] = ahora
    return None


def login_required(view):
    """Protege una vista exigiendo una sesión activa y vigente."""

    @wraps(view)
    def wrapped(*args, **kwargs):
        respuesta = _sesion_vigente()
        if respuesta is not None:
            return respuesta
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    """Protege una vista exigiendo sesión vigente con rol administrador.

    Siempre consulta la base: quitarle el rol a alguien surte efecto en su
    siguiente acción, aunque tenga la sesión abierta.
    """

    @wraps(view)
    def wrapped(*args, **kwargs):
        respuesta = _sesion_vigente(forzar=True)
        if respuesta is not None:
            return respuesta
        if not session.get("is_admin"):
            return redirect(url_for("home.index"))
        return view(*args, **kwargs)

    return wrapped


def current_user():
    """Devuelve los datos del usuario en sesión, o None."""
    if not session.get("user_id"):
        return None
    return {
        "id": session.get("user_id"),
        "username": session.get("username"),
        "is_admin": session.get("is_admin", False),
    }
