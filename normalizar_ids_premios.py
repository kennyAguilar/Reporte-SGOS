"""Utilidad de administración: normaliza los id_unico de Premios con ".0".

Contexto: hasta el 31-12-2026, si la columna "ID Mensaje" del Excel de
Premios traía UNA celda vacía, pandas leía toda la columna como decimal y el
id_unico quedaba "123456.0" en vez de "123456". El mismo registro podía
entonces guardarse dos veces (una por formato). La carga ya genera siempre
"123456" (core/sgos_parse.py, limpiar_id_mensaje); este script corrige lo
que ya está en la base para que no vuelva a duplicarse al recargar un mes.

Uso:
    .\\.venv\\Scripts\\python.exe normalizar_ids_premios.py            # solo informa
    .\\.venv\\Scripts\\python.exe normalizar_ids_premios.py --aplicar  # corrige

Sin --aplicar NO modifica nada: cuenta cuántos id_unico terminan en ".0" y
cuántos de ellos ya tienen su gemelo sin ".0" (registros duplicados).

Con --aplicar, en una sola transacción (todo o nada):
  1. Elimina las filas "123456.0" cuyo gemelo "123456" ya existe: son el
     mismo registro (mismo ID Mensaje) cargado dos veces.
  2. Renombra las demás "123456.0" a "123456".
Pide confirmación escribiendo SI antes de hacer cambios.
"""
import sys

from dotenv import load_dotenv

load_dotenv()

from core.database import get_connection

CON_PUNTO_CERO = r"id_unico ~ '^[0-9]+\.0$'"
GEMELO = "EXISTS (SELECT 1 FROM premios q WHERE q.id_unico = left(p.id_unico, -2))"


def informe(cur):
    cur.execute(
        f"""
        SELECT COUNT(*)                                       AS total,
               COUNT(*) FILTER (WHERE {CON_PUNTO_CERO})              AS con_punto_cero,
               COUNT(*) FILTER (WHERE {CON_PUNTO_CERO} AND {GEMELO}) AS duplicados
        FROM premios p
        """
    )
    datos = cur.fetchone()
    print(f"Registros en premios:            {datos['total']}")
    print(f"id_unico terminados en '.0':     {datos['con_punto_cero']}")
    print(f"  de ellos, duplicados (gemelo): {datos['duplicados']}")

    if datos["duplicados"]:
        cur.execute(
            f"""
            SELECT p.id_unico, p.fecha, p.transferencia_final, p.slot_attendant
            FROM premios p
            WHERE {CON_PUNTO_CERO} AND {GEMELO}
            ORDER BY p.fecha
            LIMIT 5
            """
        )
        print("\nEjemplos de duplicados (se eliminaría la fila con '.0'):")
        for fila in cur.fetchall():
            print(
                f"  {fila['id_unico']:<20} {fila['fecha']}  "
                f"${fila['transferencia_final']}  {fila['slot_attendant']}"
            )
    return datos


def main():
    aplicar = "--aplicar" in sys.argv[1:]
    conn = get_connection()
    try:
        with conn.cursor() as cur:
            datos = informe(cur)
            if not datos["con_punto_cero"]:
                print("\nNo hay nada que corregir.")
                return 0
            if not aplicar:
                print("\nNo se modificó nada. Para corregir, ejecuta con --aplicar.")
                return 0

            respuesta = input(
                f"\nSe eliminarán {datos['duplicados']} duplicado(s) y se "
                f"renombrarán {datos['con_punto_cero'] - datos['duplicados']} "
                "id_unico. Escribe SI para continuar: "
            )
            if respuesta.strip().upper() != "SI":
                print("Cancelado. Nada cambió.")
                return 1

            cur.execute(f"DELETE FROM premios p WHERE {CON_PUNTO_CERO} AND {GEMELO}")
            eliminados = cur.rowcount
            cur.execute(
                f"UPDATE premios SET id_unico = left(id_unico, -2) WHERE {CON_PUNTO_CERO}"
            )
            renombrados = cur.rowcount
        conn.commit()
        print(f"Listo: {eliminados} duplicado(s) eliminados, {renombrados} renombrados.")
        return 0
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
