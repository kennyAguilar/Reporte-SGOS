"""Fragmentos de WHERE comunes a Getnet, Premios, Asistentes y el Home.

Antes había cuatro copias de FILTRO_ACTIVOS y no eran iguales: Getnet,
Asistentes y el Home usaban ``slot_attendant NOT IN (...)`` y Premios
``COALESCE(slot_attendant, '') NOT IN (...)``. Con SQL de tres valores,
``NULL NOT IN (...)`` da NULL y la fila se descarta, así que una operación
con asistente NULL contaba en Premios pero desaparecía de Getnet, del
combinado de Asistentes y del Home. En la base real (2026-12-31) no había
ninguna fila así —la carga guarda la celda vacía como ''—, por lo que
unificar no cambió ninguna cifra; la regla única evita que aparezca.
"""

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
