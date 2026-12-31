"""Home / Resumen principal — panel de control de todos los módulos.

Muestra, de un vistazo: alertas (módulos rezagados, jefaturas sin área),
una tarjeta por módulo con la métrica del último mes y su variación, la
tendencia de operaciones Getnet + Premios y el estado de la última carga de
cada módulo. Las consultas viven en repositories/home_repository.py.
"""
from flask import Blueprint, render_template

from core.auth import current_user, login_required
from core.consultas import consulta_segura as _safe
from core.filtros import MESES, leer_filtros
from repositories import home_repository, upload_repository

home_bp = Blueprint("home", __name__)


@home_bp.route("/")
@login_required
def index():
    anio, mes, nombre, filtros, anios = leer_filtros(home_repository.get_anios_disponibles)

    panel = _safe(home_repository.get_panel, anio, mes, nombre)
    cargas = _safe(home_repository.get_estado_cargas) or []
    ultimo_archivo = _safe(upload_repository.get_ultimo_archivo)

    return render_template(
        "home.html",
        user=current_user(),
        panel=panel,
        cargas=cargas,
        ultimo_archivo=ultimo_archivo,
        filtros=filtros,
        anios=anios,
        meses=MESES,
    )
