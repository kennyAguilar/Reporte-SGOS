"""Cabeceras de seguridad HTTP y páginas de error de seguridad de SGOS.

Cabeceras que se agregan a todas las respuestas:

- Content-Security-Policy (CSP): el navegador solo ejecuta scripts servidos
  por el propio sitio. Las plantillas no tienen scripts en línea (los datos de
  los gráficos viajan en <script type="application/json">, que no se ejecuta),
  así que, si un texto malicioso lograra colarse en una página, no correría.
  Además se permiten los orígenes que Cloudflare documenta para lo que inyecta
  en las páginas:
    * Rocket Loader:  script-src 'self' ajax.cloudflare.com
    * Web Analytics:  script-src static.cloudflareinsights.com;
                      connect-src cloudflareinsights.com
  y se incluye un `nonce` aleatorio por respuesta: Cloudflare lo lee de esta
  cabecera y se lo agrega a los scripts en línea que inyecta (detección de
  bots / Precursor). Fuente:
  developers.cloudflare.com/fundamentals/reference/policies-compliances/content-security-policies/
  La variable CSP_MODO permite pasar a "report" (solo avisa en la consola del
  navegador) u "off" si algo dejara de funcionar, sin tocar código.
- X-Content-Type-Options, X-Frame-Options (no se puede incrustar en iframes),
  Referrer-Policy y, fuera de desarrollo, Strict-Transport-Security (HTTPS).

Páginas de error: 400 (formulario expirado / token CSRF), 413 (archivo
demasiado grande) y 503 (no se pudo verificar la sesión).
"""
import secrets
from urllib.parse import urlparse

from flask import render_template, request, url_for

from core.csrf import CSRFInvalido

_MODOS_CSP = ("enforce", "report", "off")

_CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self' 'nonce-{nonce}' ajax.cloudflare.com static.cloudflareinsights.com",
        "connect-src 'self' cloudflareinsights.com",
        "style-src 'self' 'unsafe-inline'",  # las plantillas usan atributos style=""
        "img-src 'self' data:",
        "font-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


def politica_csp():
    """La CSP con un nonce nuevo (debe ser distinto en cada respuesta)."""
    return _CSP.format(nonce=secrets.token_urlsafe(16))


def _url_volver():
    """Enlace de regreso: la página anterior si es de este sitio; si no, el inicio."""
    anterior = request.referrer
    if anterior and urlparse(anterior).netloc == request.host:
        return anterior
    return url_for("home.index")


def _pagina_error(codigo, titulo, mensaje, reintentar=False):
    if reintentar and request.method == "GET":
        volver_url, volver_texto = request.full_path.rstrip("?"), "Reintentar"
    else:
        volver_url, volver_texto = _url_volver(), "Volver"
    return (
        render_template(
            "errors/error.html",
            codigo=codigo,
            titulo=titulo,
            mensaje=mensaje,
            volver_url=volver_url,
            volver_texto=volver_texto,
        ),
        codigo,
    )


def init_seguridad(app):
    """Registra las cabeceras de seguridad y las páginas de error 400/413/503."""
    modo = app.config.get("CSP_MODO", "enforce")
    if modo not in _MODOS_CSP:
        app.logger.warning("CSP_MODO=%r no es válido (%s); se usa 'enforce'.", modo, _MODOS_CSP)
        modo = "enforce"

    @app.after_request
    def _cabeceras(respuesta):
        cabeceras = respuesta.headers
        cabeceras.setdefault("X-Content-Type-Options", "nosniff")
        cabeceras.setdefault("X-Frame-Options", "DENY")
        cabeceras.setdefault("Referrer-Policy", "same-origin")
        if modo == "enforce":
            cabeceras.setdefault("Content-Security-Policy", politica_csp())
        elif modo == "report":
            cabeceras.setdefault("Content-Security-Policy-Report-Only", politica_csp())
        if not app.debug:
            # El navegador recordará usar siempre HTTPS con este sitio (1 año).
            cabeceras.setdefault("Strict-Transport-Security", "max-age=31536000")
        return respuesta

    @app.errorhandler(400)
    def _solicitud_invalida(error):
        if isinstance(error, CSRFInvalido):
            return _pagina_error(400, "Formulario expirado", error.description)
        return _pagina_error(
            400,
            "Solicitud no válida",
            "La solicitud no es válida. Recarga la página e intenta de nuevo.",
        )

    @app.errorhandler(413)
    def _demasiado_grande(error):
        maximo_mb = (app.config.get("MAX_CONTENT_LENGTH") or 0) // (1024 * 1024)
        return _pagina_error(
            413,
            "Archivo demasiado grande",
            f"El archivo supera el tamaño máximo permitido ({maximo_mb} MB). "
            "Si necesitas cargar archivos más grandes, el administrador puede "
            "subir el límite con la variable MAX_CONTENT_LENGTH_MB.",
        )

    @app.errorhandler(503)
    def _no_disponible(error):
        return _pagina_error(
            503,
            "Servicio no disponible",
            "No fue posible verificar tu sesión porque la base de datos no "
            "responde. Intenta nuevamente en unos minutos.",
            reintentar=True,
        )
