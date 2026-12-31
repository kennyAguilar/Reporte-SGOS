"""Consultas de "Exportar a Excel": los registros de un módulo con los filtros activos.

Cada módulo reutiliza el `_where` de su propio repositorio, así que el Excel
contiene exactamente lo que cuentan sus pantallas (mismos filtros de año, mes,
nombre y nivel, y en Getnet/Premios la exclusión de asistentes inactivos).
"""
from core.database import get_connection
from repositories import (
    coinin_repository,
    comps_repository,
    getnet_repository,
    mesas_repository,
    premios_repository,
)

# clave de la URL -> definición. `columnas`: (expresión SQL, encabezado).
# `transformar`: encabezado -> función aplicada al valor al escribir el Excel.
MODULOS = {
    "getnet": {
        "titulo": "Getnet",
        "tabla": "getnet",
        "where": lambda f: getnet_repository._where(f["anio"], f["mes"], f["nombre"]),
        "columnas": [
            ("jornada", "Jornada"),
            ("fecha", "Fecha y hora"),
            ("monto", "Monto"),
            ("slot_attendant", "Slot Attendant"),
            ("forma_pago", "Forma de pago"),
        ],
        "orden": "fecha, id",
        "transformar": {"Forma de pago": getnet_repository.etiqueta_forma},
    },
    "premios": {
        "titulo": "Premios",
        "tabla": "premios",
        "where": lambda f: premios_repository._where(f["anio"], f["mes"], f["nombre"]),
        "columnas": [
            ("jornada", "Jornada"),
            ("fecha", "Fecha y hora"),
            ("maquina", "Máquina"),
            ("cliente", "Cliente"),
            ("transferencia_final", "Transferencia final"),
            ("slot_attendant", "Slot Attendant"),
            ("tipo_de_pago", "Tipo de pago"),
        ],
        "orden": "fecha, id",
    },
    "comps": {
        "titulo": "Comps",
        "tabla": "comps",
        "where": lambda f: comps_repository._where(f["anio"], f["mes"], f["nombre"]),
        "columnas": [
            ("fecha_jornada", "Jornada"),
            ("fecha_real", "Fecha y hora"),
            ("cliente_id", "Id Cliente"),
            ("nombre_cliente", "Cliente"),
            ("descripcion_cat", "Categoría"),
            ("descripcion_prod", "Producto"),
            ("micros", "Micros"),
            ("estado", "Estado"),
            ("usuario_id", "Usuario"),
            ("nombre", "Entregado por"),
        ],
        "orden": "fecha_real, id",
    },
    "coinin": {
        "titulo": "Coin In MDA",
        "tabla": "coinin",
        "where": lambda f: coinin_repository._where(
            "MDA", f["anio"], f["mes"], f["nombre"], f.get("nivel")
        ),
        "columnas": [
            ("jornada", "Jornada"),
            ("player_id", "Player ID"),
            ("full_name", "Nombre"),
            ("player_level", "Nivel"),
            ("coin_in", "Coin In"),
            ("prom_jugado", "Promedio jugado"),
            ("total_games", "Total games"),
        ],
        "orden": "jornada, id",
    },
    "mesas": {
        "titulo": "Coin In MDJ",
        "tabla": "mesas",
        "where": lambda f: mesas_repository._where(f["anio"], f["mes"], f["nombre"], f.get("nivel")),
        "columnas": [
            ("fecha_operacion", "Fecha"),
            ("id_sesion", "Id sesión"),
            ("id_cliente", "Id Cliente"),
            ("nombre", "Nombre"),
            ("categoria", "Categoría"),
            ("mesa", "Mesa"),
            ("juego", "Juego"),
            ("puntos_obtenidos", "Puntos"),
            ("coin_in", "Coin In"),
        ],
        "orden": "fecha_operacion, id",
    },
}


def contar(modulo, filtros):
    """Cantidad de filas que tendría la exportación."""
    definicion = MODULOS[modulo]
    where, params = definicion["where"](filtros)
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(f"SELECT COUNT(*) AS n FROM {definicion['tabla']} {where}", params)
            return cur.fetchone()["n"]
    finally:
        conn.close()


def filas(modulo, filtros):
    """(encabezados, lista de tuplas) con los registros filtrados, en orden cronológico."""
    definicion = MODULOS[modulo]
    where, params = definicion["where"](filtros)
    columnas = ", ".join(expr for expr, _ in definicion["columnas"])
    encabezados = [titulo for _, titulo in definicion["columnas"]]
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                f"SELECT {columnas} FROM {definicion['tabla']} {where} "
                f"ORDER BY {definicion['orden']}",
                params,
            )
            registros = [tuple(r.values()) for r in cur.fetchall()]
    finally:
        conn.close()

    transformar = definicion.get("transformar") or {}
    if transformar:
        indices = {encabezados.index(t): fn for t, fn in transformar.items()}
        registros = [
            tuple(indices[i](v) if i in indices else v for i, v in enumerate(r))
            for r in registros
        ]
    return encabezados, registros
