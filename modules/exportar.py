"""Exportar a Excel: los registros del módulo actual con los filtros activos.

Regla (FUNCTIONAL_RULES.md §5): el Excel respeta los filtros de la vista. Si
no hay año ni mes elegido se exporta todo, y el botón pide confirmación
antes (static/js/filters.js).

Generar el .xlsx cuesta ~6 s cada 25.000 filas y gunicorn corta una petición
a los 30 s, así que hay un máximo (`MAX_FILAS`): si se supera, se vuelve a la
vista con un aviso para filtrar por mes. Nombre del archivo:
SGOS_<modulo>_<año>_<mes>_<fecha de exportación>.xlsx.
"""
import logging
from datetime import date

from flask import Blueprint, abort, flash, redirect, send_file, url_for

from core.auth import current_user, login_required
from core.filtros import leer_filtros
from core.excel import generar_xlsx
from repositories import exportar_repository

logger = logging.getLogger(__name__)

exportar_bp = Blueprint("exportar", __name__, url_prefix="/exportar")

MAX_FILAS = 50_000

# Vista a la que se vuelve si la exportación no se puede hacer.
_VISTA = {
    "getnet": "getnet.dashboard",
    "premios": "premios.dashboard",
    "comps": "comps.dashboard",
    "coinin": "coinin.mda_dashboard",
    "mesas": "coinin.mdj_dashboard",
}

# Módulo a exportar según la sección activa del header (`active`).
_MODULO_POR_SECCION = {"getnet": "getnet", "premios": "premios", "comps": "comps"}


def modulo_de_vista(active, sistema=None):
    """Módulo que exporta el botón del header, o None si la vista no exporta."""
    if active == "coinin":
        return "mesas" if sistema == "MDJ" else "coinin"
    return _MODULO_POR_SECCION.get(active)


def url_exportacion(active, sistema=None, filtros=None):
    """URL del botón "Exportar a Excel" con los filtros activos (None si no aplica)."""
    modulo = modulo_de_vista(active, sistema)
    if not modulo:
        return None
    filtros = filtros or {}
    args = {k: filtros[k] for k in ("anio", "mes", "nombre", "nivel") if filtros.get(k)}
    return url_for("exportar.exportar", modulo=modulo, **args)


def _nombre_archivo(modulo, anio, mes):
    partes = ["SGOS", modulo]
    if anio:
        partes.append(anio)
        if mes:
            partes.append(f"{int(mes):02d}")
    elif mes:
        partes.append(f"mes{int(mes):02d}")
    else:
        partes.append("todos")
    partes.append(date.today().isoformat())
    return "_".join(partes) + ".xlsx"


@exportar_bp.route("/<modulo>")
@login_required
def exportar(modulo):
    if modulo not in exportar_repository.MODULOS:
        abort(404)
    anio, mes, nombre, filtros, _ = leer_filtros(extras=("nivel",))
    filtros = {"anio": anio, "mes": mes, "nombre": nombre, "nivel": filtros["nivel"] or None}
    volver = url_for(_VISTA[modulo], **{k: v for k, v in filtros.items() if v})
    usuario = (current_user() or {}).get("username")

    try:
        cantidad = exportar_repository.contar(modulo, filtros)
        if cantidad > MAX_FILAS:
            flash(
                f"La exportación tendría {cantidad:,} filas y el máximo es {MAX_FILAS:,}. "
                "Elige un año y un mes en Filtros para exportar por partes.".replace(",", "."),
                "error",
            )
            return redirect(volver)
        encabezados, filas = exportar_repository.filas(modulo, filtros)
    except Exception:
        logger.exception("Exportación %s falló (usuario=%s, filtros=%s)", modulo, usuario, filtros)
        flash("No se pudo leer la base de datos para exportar. Intenta de nuevo en unos minutos.", "error")
        return redirect(volver)

    titulo = exportar_repository.MODULOS[modulo]["titulo"]
    archivo = generar_xlsx(titulo, encabezados, filas)
    logger.info("Exportación %s: %s filas (usuario=%s, filtros=%s)", modulo, len(filas), usuario, filtros)
    return send_file(
        archivo,
        as_attachment=True,
        download_name=_nombre_archivo(modulo, anio, mes),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
