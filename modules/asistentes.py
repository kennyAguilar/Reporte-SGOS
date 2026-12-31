"""Módulo Asistentes — rendimiento combinado Getnet + Premios.

Una sola vista: por cada slot attendant suma sus operaciones de ambos módulos
y evalúa su desempeño con el mismo modelo que Getnet y Premios (promedio por
jornada, índice vs equipo, cobertura, constancia, tendencia). Solo cuenta
cantidades de operaciones; los montos quedan en cada módulo.
"""
from flask import Blueprint, render_template

from core.auth import current_user, login_required
from core.consultas import consulta_segura as _safe
from core.filtros import MESES, leer_filtros
from repositories import asistentes_repository, upload_repository

asistentes_bp = Blueprint("asistentes", __name__, url_prefix="/asistentes")


def _contexto_filtros():
    return leer_filtros(asistentes_repository.get_anios_disponibles)


@asistentes_bp.route("/")
@login_required
def rendimiento():
    """Rendimiento combinado de asistentes (Getnet + Premios)."""
    anio, mes, nombre, filtros, anios = _contexto_filtros()

    rendimiento = _safe(asistentes_repository.get_rendimiento_combinado, anio, mes, nombre)
    ultimo_archivo = _safe(upload_repository.get_ultimo_archivo)

    return render_template(
        "asistentes/rendimiento.html",
        user=current_user(),
        active="asistentes",
        rendimiento=rendimiento,
        ultimo_archivo=ultimo_archivo,
        filtros=filtros,
        anios=anios,
        meses=MESES,
    )
