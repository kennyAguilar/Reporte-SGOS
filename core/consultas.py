"""Ejecución "segura" de las consultas que alimentan las vistas.

Las páginas (dashboards, históricos, Configuración...) llaman a muchas
consultas. Si una falla (base caída, esquema incompleto), la página no debe
romperse: esa sección muestra su estado vacío o un aviso. Antes cada módulo
tenía su propia copia de `_safe` que además descartaba el error sin dejar
rastro; ahora hay una sola y el error queda en el log con su traza.
"""
import logging

logger = logging.getLogger(__name__)


def consulta_segura(func, *args, **kwargs):
    """Ejecuta `func(*args, **kwargs)`; ante cualquier error lo registra y devuelve None."""
    try:
        return func(*args, **kwargs)
    except Exception:
        logger.exception(
            "Falló la consulta %s.%s",
            getattr(func, "__module__", "?"),
            getattr(func, "__qualname__", repr(func)),
        )
        return None
