"""Filtros del panel (año, mes, nombre...) leídos de la URL.

Todas las vistas con el panel de filtros (partials/_filters.html) usan esto.
Antes cada módulo tenía su propia copia de MESES y de `_contexto_filtros`.

Validación: un valor que no tiene sentido (``?anio=abc``, ``?mes=13``) se
ignora y equivale a "Todos", que es lo que el selector muestra en ese caso.
Antes llegaba a los repositorios, cada consulta fallaba en ``int(anio)`` y la
página salía vacía con una traza en el log por sección.

Los valores se devuelven como texto normalizado ("03" -> "3") porque la
plantilla compara ``filtros.anio == a|string`` para marcar la opción elegida.
"""
from datetime import datetime

from flask import request

from core.consultas import consulta_segura

MESES = [
    (1, "Enero"), (2, "Febrero"), (3, "Marzo"), (4, "Abril"),
    (5, "Mayo"), (6, "Junio"), (7, "Julio"), (8, "Agosto"),
    (9, "Septiembre"), (10, "Octubre"), (11, "Noviembre"), (12, "Diciembre"),
]

ANIO_MIN, ANIO_MAX = 2000, 2100
# Los nombres reales (asistentes, clientes, jefes) son mucho más cortos; el
# tope evita mandar a ILIKE un texto de miles de caracteres.
NOMBRE_MAX = 100
# Años que ofrece el selector cuando no se pueden leer de la base.
_ANIOS_POR_DEFECTO = 6


def _entero_en_rango(valor, minimo, maximo):
    """'2025' -> '2025', '03' -> '3'; None si no es un entero en [minimo, maximo]."""
    texto = (valor or "").strip()
    if not texto.isdecimal() or len(texto) > 4:
        return None
    numero = int(texto)
    return str(numero) if minimo <= numero <= maximo else None


def validar_anio(valor):
    return _entero_en_rango(valor, ANIO_MIN, ANIO_MAX)


def validar_mes(valor):
    return _entero_en_rango(valor, 1, 12)


def validar_texto(valor, maximo=NOMBRE_MAX):
    """Texto libre recortado; None si queda vacío."""
    texto = (valor or "").strip()[:maximo].strip()
    return texto or None


def leer_filas_totales():
    """Interruptor "Filas totales": encendido salvo que el usuario lo apague.

    El formulario manda un campo oculto ``filas_totales=off`` seguido del
    checkbox (``on``): un checkbox apagado no se envía, así que sin el campo
    oculto no se distinguiría "apagado" de "primera visita". Gana el último.
    """
    valores = request.args.getlist("filas_totales")
    return not valores or valores[-1] == "on"


def _anios_selector(anio, anios_disponibles):
    """Años del selector: los que tienen datos (si se pasa la función) o los últimos 6."""
    anios = (consulta_segura(anios_disponibles) if anios_disponibles else None) or []
    if not anios:
        actual = datetime.now().year
        anios = list(range(actual, actual - _ANIOS_POR_DEFECTO, -1))
    # Mantiene visible un año pedido por URL aunque no tenga datos.
    if anio and int(anio) not in anios:
        anios = sorted(anios + [int(anio)], reverse=True)
    return anios


def leer_filtros(anios_disponibles=None, extras=()):
    """Lee y valida los filtros de la URL.

    `anios_disponibles`: función del repositorio que devuelve los años con
    datos; sin ella el selector ofrece los últimos 6 años.
    `extras`: nombres de filtros de texto adicionales del módulo ("nivel",
    "area"); se validan como el nombre y quedan en `filtros`.

    Devuelve (anio, mes, nombre, filtros, anios). anio, mes y nombre son None
    cuando no se filtran; `filtros` es el dict que usa la plantilla (con ""
    en lugar de None en los textos).
    """
    anio = validar_anio(request.args.get("anio"))
    mes = validar_mes(request.args.get("mes"))
    nombre = validar_texto(request.args.get("nombre"))

    filtros = {
        "anio": anio,
        "mes": mes,
        "nombre": nombre or "",
        "filas_totales": leer_filas_totales(),
    }
    for clave in extras:
        filtros[clave] = validar_texto(request.args.get(clave)) or ""

    return anio, mes, nombre, filtros, _anios_selector(anio, anios_disponibles)
