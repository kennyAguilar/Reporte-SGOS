"""Rutas de autenticación: login, logout y cambio de la propia contraseña."""
import math

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from core import limite_login
from core.auth import current_user, iniciar_sesion, login_required, renovar_huella
from repositories.usuarios_repository import (
    get_password_hash,
    get_user_by_username,
    update_last_login,
    update_password,
)

auth_bp = Blueprint("auth", __name__)

# Largo mínimo de contraseña para altas y cambios (aquí y en Configuración).
PASSWORD_MIN = 8


def validar_password(password, password2=None):
    """Devuelve un mensaje de error o None si la contraseña es aceptable."""
    if not password:
        return "La contraseña es obligatoria."
    if len(password) < PASSWORD_MIN:
        return f"La contraseña debe tener al menos {PASSWORD_MIN} caracteres."
    if password2 is not None and password != password2:
        return "Las contraseñas no coinciden."
    return None


def _autenticar(username, password):
    """Valida las credenciales y abre la sesión. Devuelve un error o None."""
    try:
        user = get_user_by_username(username)
    except Exception:
        current_app.logger.exception("Login: no se pudo consultar el usuario")
        return (
            "No fue posible conectar con la base de datos. "
            "Intente nuevamente o contacte al administrador."
        )

    if not user or not check_password_hash(user["password_hash"], password):
        current_app.logger.warning(
            "Login fallido: usuario %r (%s)",
            username,
            "contraseña incorrecta" if user else "no existe",
        )
        if limite_login.registrar_fallo(username):
            current_app.logger.warning(
                "Login: usuario %r bloqueado por %s intentos fallidos",
                username,
                limite_login.MAX_FALLOS,
            )
        return "Credenciales inválidas."

    limite_login.limpiar(username)
    if not user.get("activo", True):
        current_app.logger.warning("Login rechazado: usuario %r desactivado", username)
        return "Tu cuenta está desactivada. Contacta al administrador."

    iniciar_sesion(user)
    current_app.logger.info("Login: %r inició sesión", user["username"])
    try:
        update_last_login(user["id"])
    except Exception:  # no impide el ingreso
        current_app.logger.exception("Login: no se pudo guardar last_login_at de %r", username)
    return None


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("home.index"))

    error = None
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        password = request.form.get("password") or ""
        espera = limite_login.segundos_bloqueado(username) if username else 0

        if not username or not password:
            error = "Usuario y contraseña son obligatorios."
        elif espera:
            minutos = math.ceil(espera / 60)
            error = (
                f"Demasiados intentos fallidos. Espera {minutos} minuto(s) "
                "e intenta de nuevo."
            )
        else:
            error = _autenticar(username, password)
            if error is None:
                return redirect(url_for("home.index"))

    return render_template("login.html", error=error)


@auth_bp.route("/logout")
def logout():
    if session.get("username"):
        current_app.logger.info("Logout: %r cerró sesión", session.get("username"))
    session.clear()
    return redirect(url_for("auth.login"))


@auth_bp.route("/mi-contrasena", methods=["GET", "POST"])
@login_required
def mi_password():
    """Permite a cualquier usuario cambiar su propia contraseña."""
    user = current_user()
    if request.method == "POST":
        actual = request.form.get("actual") or ""
        nueva = request.form.get("password") or ""
        nueva2 = request.form.get("password2") or ""

        error = validar_password(nueva, nueva2)
        if error is None:
            try:
                hash_actual = get_password_hash(user["id"])
                if not hash_actual or not check_password_hash(hash_actual, actual):
                    error = "La contraseña actual no es correcta."
                elif actual == nueva:
                    error = "La nueva contraseña debe ser distinta de la actual."
                else:
                    nuevo_hash = generate_password_hash(nueva)
                    update_password(user["id"], nuevo_hash)
                    current_app.logger.info("Mi contraseña: %r cambió su contraseña", user["username"])
                    # Esta sesión sigue abierta; las de otros equipos se cierran.
                    renovar_huella(nuevo_hash)
                    flash(
                        "Contraseña actualizada. Tus sesiones abiertas en otros "
                        "equipos se cerrarán.",
                        "success",
                    )
                    return redirect(url_for("home.index"))
            except Exception:
                current_app.logger.exception("No se pudo cambiar la contraseña propia")
                error = "No se pudo actualizar la contraseña. Intenta nuevamente."
        flash(error, "error")

    return render_template("mi_password.html", user=user, active="", password_min=PASSWORD_MIN)
