"""Configuración general de SGOS."""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


def _env_bool(nombre, por_defecto):
    """Lee una variable de entorno de sí/no ("true"/"false", "1"/"0")."""
    valor = (os.getenv(nombre) or "").strip().lower()
    if not valor:
        return por_defecto
    return valor in ("1", "true", "si", "sí", "yes", "on")


class Config:
    APP_NAME = os.getenv("APP_NAME", "SGOS")
    SECRET_KEY = os.getenv("SECRET_KEY")

    if not SECRET_KEY:
        raise RuntimeError("SECRET_KEY no está configurada")

    DATABASE_URL = os.getenv("DATABASE_URL")
    FLASK_ENV = os.getenv("FLASK_ENV", "production")
    DEBUG = FLASK_ENV == "development"

    # --- Sesión ---------------------------------------------------------------
    # La sesión se cierra tras estas horas SIN actividad (cada visita la
    # renueva). Antes la cookie firmada seguía siendo válida hasta 31 días.
    PERMANENT_SESSION_LIFETIME = timedelta(
        hours=int(os.getenv("SESSION_LIFETIME_HOURS", "12"))
    )
    SESSION_COOKIE_HTTPONLY = True   # el JavaScript de la página no puede leerla
    SESSION_COOKIE_SAMESITE = "Lax"  # otros sitios no pueden hacer POST con tu sesión
    # Solo se envía por HTTPS. En desarrollo (http://127.0.0.1 o la LAN) queda
    # desactivada; si corres en modo producción sin HTTPS, define
    # SESSION_COOKIE_SECURE=false o el login no funcionará.
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", not DEBUG)

    # --- Límites --------------------------------------------------------------
    # Tamaño máximo de una petición (en la práctica, del Excel subido). Se
    # rechaza ANTES de leer el cuerpo, así un POST gigante no agota la memoria.
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_CONTENT_LENGTH_MB", "20")) * 1024 * 1024

    # --- Content-Security-Policy (ver core/seguridad.py) ----------------------
    # "enforce" bloquea, "report" solo avisa en la consola del navegador y
    # "off" no envía la cabecera. Sirve para desactivarla sin tocar código.
    CSP_MODO = (os.getenv("CSP_MODO") or "enforce").strip().lower()
