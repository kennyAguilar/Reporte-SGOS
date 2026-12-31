"""Configuración del logging de SGOS.

Todo se escribe en la salida de errores (stderr), que es lo que Seenode y
Render muestran en el panel de logs del servicio (también la terminal en
desarrollo). No se guardan archivos: el disco de esos servicios se borra en
cada deploy.

Formato: `2026-12-31 10:00:37 INFO [modules.upload] Carga getnet: ...`

Nivel con la variable LOG_LEVEL (por defecto INFO):
- INFO: eventos normales (inicios de sesión, cargas, cambios en Configuración).
- WARNING: algo raro pero manejado (login fallido, archivo rechazado).
- ERROR: fallos con su traza completa (consulta o guardado que falló).

Qué NO se registra nunca: contraseñas, hashes, la SECRET_KEY ni la
DATABASE_URL.

Cada módulo usa `logging.getLogger(__name__)`; las vistas también pueden usar
`current_app.logger`. Ambos terminan en el mismo handler.
"""
import logging
import os
import sys

FORMATO = "%(asctime)s %(levelname)s [%(name)s] %(message)s"
FORMATO_FECHA = "%Y-%m-%d %H:%M:%S"


def configurar_logging(nombre_app=None):
    """Instala el handler de SGOS en el logger raíz (una sola vez por proceso).

    `nombre_app` es el nombre con que se crea la app Flask (su `__name__`).
    Debe llamarse ANTES de usar `app.logger` por primera vez: así ese logger
    nace con nuestro nivel y Flask, al ver un handler que lo atiende, no
    agrega el suyo (cada línea sale una sola vez, en ambos modos). Sin esto,
    en desarrollo Flask lo pone en DEBUG y suma su propio handler.
    """
    nivel_texto = (os.getenv("LOG_LEVEL") or "INFO").strip().upper()
    nivel = logging.getLevelName(nivel_texto)
    if not isinstance(nivel, int):
        nivel = logging.INFO
    if nombre_app:
        logging.getLogger(nombre_app).setLevel(nivel)

    raiz = logging.getLogger()
    if any(getattr(h, "_sgos", False) for h in raiz.handlers):
        return

    handler = logging.StreamHandler(sys.stderr)
    # El nivel va también en el handler: Flask pone app.logger en DEBUG en
    # desarrollo, y lo que sube de un logger hijo no se filtra por el nivel
    # del raíz, solo por el de sus handlers.
    handler.setLevel(nivel)
    handler.setFormatter(logging.Formatter(FORMATO, FORMATO_FECHA))
    handler._sgos = True
    raiz.addHandler(handler)
    raiz.setLevel(nivel)

    if not isinstance(logging.getLevelName(nivel_texto), int):
        logging.getLogger(__name__).warning(
            "LOG_LEVEL=%r no es válido; se usa INFO.", nivel_texto
        )
