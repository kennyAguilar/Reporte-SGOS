"""Punto de entrada de SGOS."""
import os

from flask import Flask, render_template

from config import Config
from core.csrf import init_csrf
from core.database import init_database
from core.logs import configurar_logging
from core.seguridad import init_seguridad
from modules.analisis import analisis_bp
from modules.asistentes import asistentes_bp
from modules.auth import auth_bp
from modules.coinin import coinin_bp
from modules.coinin_cero import coinin_cero_bp
from modules.comps import comps_bp
from modules.config import config_bp
from modules.exportar import exportar_bp, url_exportacion
from modules.getnet import getnet_bp
from modules.home import home_bp
from modules.premios import premios_bp
from modules.upload import upload_bp
from repositories import coinin_repository, config_repository, mesas_repository, premios_repository


def create_app():
    app = Flask(__name__)
    # Antes de usar app.logger por primera vez (ver core/logs.py). app.name
    # es el nombre del logger de Flask: "app" también con `python app.py`.
    configurar_logging(app.name)
    app.config.from_object(Config)
    init_csrf(app)
    init_seguridad(app)
    init_database(app)

    @app.url_defaults
    def _versionar_estaticos(endpoint, values):
        """Agrega ?v=<fecha de modificación> a los archivos estáticos.

        Sin esto, Cloudflare (o el navegador) puede seguir sirviendo una copia
        cacheada de un .js/.css viejo tras un deploy, porque la URL no cambia
        aunque el contenido sí. Al variar la URL en cada cambio real de
        archivo, se fuerza a pedir la versión nueva.
        """
        if endpoint != "static" or "filename" not in values:
            return
        ruta = os.path.join(app.static_folder, values["filename"])
        try:
            values["v"] = int(os.path.getmtime(ruta))
        except OSError:
            pass

    app.register_blueprint(auth_bp)
    app.register_blueprint(home_bp)
    app.register_blueprint(getnet_bp)
    app.register_blueprint(premios_bp)
    app.register_blueprint(asistentes_bp)
    app.register_blueprint(comps_bp)
    app.register_blueprint(coinin_bp)
    app.register_blueprint(coinin_cero_bp)
    app.register_blueprint(analisis_bp)
    app.register_blueprint(upload_bp)
    app.register_blueprint(config_bp)
    app.register_blueprint(exportar_bp)
    app.jinja_env.globals["url_exportacion"] = url_exportacion

    # Asegura los esquemas que cada módulo necesita (tablas auxiliares).
    # Si la BD no está disponible al arrancar, no impedimos el inicio, pero
    # queda en el log (antes el error se descartaba sin aviso).
    for asegurar in (
        config_repository.ensure_schema,
        premios_repository.ensure_premios_schema,
        coinin_repository.ensure_coinin_schema,
        mesas_repository.ensure_mesas_schema,
    ):
        try:
            asegurar()
        except Exception:
            app.logger.exception(
                "Arranque: no se pudo asegurar el esquema (%s.%s)",
                asegurar.__module__,
                asegurar.__name__,
            )
    app.logger.info(
        "SGOS iniciado (FLASK_ENV=%s, CSP_MODO=%s)",
        app.config.get("FLASK_ENV"),
        app.config.get("CSP_MODO"),
    )

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        return render_template("errors/500.html"), 500

    return app


app = create_app()

if __name__ == "__main__":
    # Servidor de desarrollo. En producción (Seenode; Render como respaldo,
    # ver render.yaml) se arranca con gunicorn.
    # Por defecto escucha en la red local (acceso desde otros equipos, ver
    # README). El depurador interactivo de Werkzeug permite ejecutar código
    # Python desde el navegador, así que solo se activa si el servidor escucha
    # únicamente en este equipo (HOST=127.0.0.1). La recarga automática y los
    # errores en la terminal funcionan igual en ambos casos.
    host = os.getenv("HOST", "0.0.0.0")
    debug = app.config.get("DEBUG", False)
    app.run(
        host=host,
        port=5000,
        debug=debug,
        use_debugger=debug and host in ("127.0.0.1", "localhost"),
    )
