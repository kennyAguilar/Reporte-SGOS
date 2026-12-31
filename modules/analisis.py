"""Módulo Análisis general — Comps vs Coin In por área de juego.

Dos niveles de navegación:
  Nivel 1 (área):   MDA (máquinas) | MDJ (mesas) | MRK (marketing) | Todos.
                    MDA y MDJ nunca se mezclan; MRK usa como Coin In la suma
                    MDA + MDJ, y Todos junta las cortesías de todo el personal
                    (MDA + MDJ + MRK) contra ese mismo Coin In.
  Nivel 2 (vista):  Comps vs Coin In | Preferencias de productos.

La cortesía se atribuye al área por la jefatura que la entregó
(comps.usuario_id -> jefaturas.area), así que un área sin jefaturas
configuradas no mostrará datos aunque haya cortesías cargadas.
"""
from flask import Blueprint, redirect, render_template, url_for

from core.auth import current_user, login_required
from core.consultas import consulta_segura as _safe
from core.filtros import MESES, leer_filtros
from repositories import analisis_repository

analisis_bp = Blueprint("analisis", __name__, url_prefix="/analisis")


def _contexto_filtros():
    return leer_filtros()


def _tabs(area_actual, seccion, filtros):
    """Pestañas de área (MDA | MDJ | MRK | Todos) preservando los filtros activos."""
    args = {}
    if filtros["anio"]:
        args["anio"] = filtros["anio"]
    if filtros["mes"]:
        args["mes"] = filtros["mes"]
    if filtros["nombre"]:
        args["nombre"] = filtros["nombre"]

    endpoint = "analisis.productos" if seccion == "productos" else "analisis.comparativa"
    return [
        {
            "area": clave,
            "label": etiqueta,
            "url": url_for(endpoint, area=clave.lower(), **args),
            "activo": clave == area_actual,
        }
        for clave, etiqueta in analisis_repository.AREAS
    ]


def _resolver_area(area):
    """Normaliza el área de la URL; cae a MDA si no es válida."""
    clave = (area or "").upper()
    validas = [a for a, _ in analisis_repository.AREAS]
    return clave if clave in validas else validas[0]


def _nombre_area(clave):
    """Nombre del área para los textos de la vista (Todos -> MDA + MDJ + MRK)."""
    return " + ".join(analisis_repository.areas_jefatura(clave))


@analisis_bp.route("/")
@login_required
def index():
    return redirect(url_for("analisis.comparativa", area="mda"))


@analisis_bp.route("/<area>")
@login_required
def comparativa(area):
    """Comps vs Coin In del área: cuánto se devuelve por cada peso jugado."""
    clave = _resolver_area(area)
    anio, mes, nombre, filtros, anios = _contexto_filtros()
    return render_template(
        "analisis/comparativa.html",
        user=current_user(),
        active="analisis",
        area=clave,
        area_nombre=_nombre_area(clave),
        seccion="comparativa",
        tabs=_tabs(clave, "comparativa", filtros),
        resumen=_safe(analisis_repository.get_resumen, clave, anio, mes, nombre),
        kpis=_safe(analisis_repository.get_kpis, clave, anio, mes, nombre),
        comparativa=_safe(
            analisis_repository.get_comparativa_por_mes, clave, anio, mes, nombre
        ),
        top_clientes=_safe(
            analisis_repository.get_top_clientes, clave, anio, mes, nombre
        ),
        categorias=_safe(analisis_repository.get_categorias, clave, anio, mes, nombre),
        ids_invalidos=_safe(
            analisis_repository.get_ids_invalidos, clave, anio, mes, nombre
        ),
        filtros=filtros,
        anios=anios,
        meses=MESES,
    )


@analisis_bp.route("/<area>/productos")
@login_required
def productos(area):
    """Preferencias de producto por cliente dentro del área."""
    clave = _resolver_area(area)
    anio, mes, nombre, filtros, anios = _contexto_filtros()
    return render_template(
        "analisis/productos.html",
        user=current_user(),
        active="analisis",
        area=clave,
        area_nombre=_nombre_area(clave),
        seccion="productos",
        tabs=_tabs(clave, "productos", filtros),
        resumen=_safe(analisis_repository.get_resumen, clave, anio, mes, nombre),
        preferencias=_safe(
            analisis_repository.get_preferencias, clave, anio, mes, nombre
        ),
        productos_resumen=_safe(
            analisis_repository.get_productos_resumen, clave, anio, mes, nombre
        ),
        top_productos=_safe(
            analisis_repository.get_top_productos, clave, anio, mes, nombre
        ),
        categorias=_safe(analisis_repository.get_categorias, clave, anio, mes, nombre),
        filtros=filtros,
        anios=anios,
        meses=MESES,
    )
