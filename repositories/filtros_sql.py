"""Fragmentos de SQL comunes a Getnet, Premios, Asistentes y el Home.

Antes había cuatro copias de FILTRO_ACTIVOS y no eran iguales: Getnet,
Asistentes y el Home usaban ``slot_attendant NOT IN (...)`` y Premios
``COALESCE(slot_attendant, '') NOT IN (...)``. Con SQL de tres valores,
``NULL NOT IN (...)`` da NULL y la fila se descarta, así que una operación
con asistente NULL contaba en Premios pero desaparecía de Getnet, del
combinado de Asistentes y del Home. En la base real (2026-12-31) no había
ninguna fila así —la carga guarda la celda vacía como ''—, por lo que
unificar no cambió ninguna cifra; la regla única evita que aparezca.
"""
from datetime import date

# Excluye de las estadísticas a los slot attendants marcados como inactivos en
# Configuración. Los que no están en `slot_attendants` cuentan como activos.
# Las filas sin asistente (NULL o '') NO se excluyen: siguen contando en los
# totales (ver FUNCTIONAL_RULES.md). `slot_attendants.nombre` es PRIMARY KEY,
# así que la subconsulta nunca devuelve NULL (que vaciaría todo el NOT IN).
FILTRO_ACTIVOS = (
    "COALESCE(slot_attendant, '') NOT IN "
    "(SELECT nombre FROM slot_attendants WHERE activo = false)"
)

# Operaciones con asistente asignado. Se usa solo en las métricas POR
# asistente (Record, Rendimiento, Asistentes); los totales no lo aplican.
FILTRO_CON_ASISTENTE = "NULLIF(TRIM(slot_attendant), '') IS NOT NULL"

# Hora (0-23) de la operación en Punta Arenas. `fecha` guarda la hora tal como
# viene en el Excel, que es la de Santiago: en invierno marca una hora menos
# (Punta Arenas no cambia la hora). PostgreSQL aplica las fechas de cambio de
# cada año, así que no hay nada que actualizar a mano. Solo para mostrar: los
# datos guardados y la jornada no cambian. Comps no lo usa (su Excel ya trae la
# hora local). Medido 2026-12-31: convertidas, ninguna de las 47.586
# operaciones cae con el casino cerrado (08:00-09:59); sin convertir, 51.
HORA_LOCAL = (
    "EXTRACT(HOUR FROM (fecha AT TIME ZONE 'America/Santiago') "
    "AT TIME ZONE 'America/Punta_Arenas')::int"
)

# Orden de las horas dentro de una Jornada (10:00 -> 08:00).
HORAS_JORNADA = list(range(10, 24)) + list(range(0, 9))


def horas_jornada(horas_con_datos=()):
    """Horas a mostrar, en orden de Jornada.

    Las 09 h (casino cerrado) solo se agregan si tienen operaciones: así los
    totales por hora siempre cuadran con los del periodo.
    """
    return ([9] if 9 in set(horas_con_datos) else []) + HORAS_JORNADA


def agregar_periodo(filtros, params, columna, anio=None, mes=None):
    """Agrega a `filtros`/`params` el filtro de año y mes sobre `columna`.

    Equivale a ``EXTRACT(YEAR FROM col) = anio AND EXTRACT(MONTH FROM col) =
    mes``, pero como rango (``col >= inicio AND col < fin``) para que
    PostgreSQL use el índice de la fecha en vez de calcular EXTRACT fila por
    fila (medido 2026-12-31: Coin In 23 ms -> 0,2 ms por consulta). Sirve para
    columnas date y timestamp. Con mes sin año (ese mes de todos los años) no
    hay rango posible y se mantiene EXTRACT(MONTH).
    """
    if anio:
        anio = int(anio)
        if mes:
            mes = int(mes)
            inicio = date(anio, mes, 1)
            fin = date(anio + 1, 1, 1) if mes == 12 else date(anio, mes + 1, 1)
        else:
            inicio, fin = date(anio, 1, 1), date(anio + 1, 1, 1)
        filtros.append(f"{columna} >= %s AND {columna} < %s")
        params.extend([inicio, fin])
    elif mes:
        filtros.append(f"EXTRACT(MONTH FROM {columna}) = %s")
        params.append(int(mes))
