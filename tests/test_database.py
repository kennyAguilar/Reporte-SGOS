"""Reutilización de conexiones (core/database.py), filtro de periodo y lotes.

Sin base real: _nueva() se reemplaza por conexiones falsas.
"""
import unittest
from datetime import date
from unittest import mock

from tests.test_upload import app_mod  # noqa: F401  (bloquea la BD real)
from core import database
from psycopg2.extensions import TRANSACTION_STATUS_IDLE, TRANSACTION_STATUS_INTRANS
from repositories import comps_repository
from repositories.filtros_sql import agregar_periodo


class ConexionFalsa:
    def __init__(self):
        self.closed = 0
        self.estado = TRANSACTION_STATUS_IDLE
        self.rollbacks = 0
        self.consultas = []

    def get_transaction_status(self):
        return self.estado

    def rollback(self):
        self.rollbacks += 1
        self.estado = TRANSACTION_STATUS_IDLE

    def commit(self):
        self.estado = TRANSACTION_STATUS_IDLE

    def close(self):
        self.closed = 1

    def cursor(self):
        conn = self

        class Cursor:
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def execute(self, sql, params=None):
                conn.consultas.append(sql)
                conn.estado = TRANSACTION_STATUS_INTRANS

        return Cursor()


class Pool(unittest.TestCase):
    def setUp(self):
        self.creadas = []

        def nueva():
            conn = ConexionFalsa()
            self.creadas.append(conn)
            return conn

        parche = mock.patch.object(database, "_nueva", side_effect=nueva)
        parche.start()
        self.addCleanup(parche.stop)
        database._pool.clear()
        self.addCleanup(database._pool.clear)
        self.app = app_mod.app

    def test_una_conexion_por_peticion_y_reutilizada_entre_peticiones(self):
        for _ in range(2):
            with self.app.app_context():
                for _ in range(5):
                    conn = database.get_connection()
                    with conn.cursor() as cur:
                        cur.execute("SELECT 1")
                    conn.close()
        self.assertEqual(len(self.creadas), 1)
        self.assertFalse(self.creadas[0].closed)
        # close() de cada función descarta lo no confirmado, como antes.
        self.assertEqual(self.creadas[0].rollbacks, 10)

    def test_llamada_anidada_recibe_conexion_propia(self):
        with self.app.app_context():
            externa = database.get_connection()
            interna = database.get_connection()
            self.assertIsInstance(interna, ConexionFalsa)  # conexión directa
            interna.close()
            externa.close()
        self.assertEqual(len(self.creadas), 2)

    def test_conexion_cerrada_por_neon_se_reemplaza(self):
        with self.app.app_context():
            database.get_connection().close()
        self.creadas[0].closed = 2  # Neon la cortó mientras estaba en el pool
        with self.app.app_context():
            database.get_connection().close()
        self.assertEqual(len(self.creadas), 2)

    def test_inactiva_mucho_tiempo_se_verifica(self):
        with self.app.app_context():
            database.get_connection().close()
        conn, creada, devuelta = database._pool[0]
        database._pool[0] = (conn, creada, devuelta - database._VERIFICAR_TRAS - 1)
        with self.app.app_context():
            database.get_connection().close()
        self.assertIn("SELECT 1", conn.consultas)
        self.assertEqual(len(self.creadas), 1)

    def test_sin_close_no_vuelve_al_pool(self):
        with self.app.app_context():
            database.get_connection()  # la función "olvidó" cerrar
        self.assertTrue(self.creadas[0].closed)
        self.assertEqual(database._pool, [])

    def test_fuera_de_una_peticion_conexion_directa(self):
        conn = database.get_connection()
        self.assertIsInstance(conn, ConexionFalsa)


class Periodo(unittest.TestCase):
    def periodo(self, anio, mes):
        filtros, params = [], []
        agregar_periodo(filtros, params, "jornada", anio, mes)
        return filtros, params

    def test_anio(self):
        self.assertEqual(self.periodo("2025", None),
                         (["jornada >= %s AND jornada < %s"], [date(2025, 1, 1), date(2026, 1, 1)]))

    def test_anio_y_mes_incluye_diciembre(self):
        self.assertEqual(self.periodo("2025", "6")[1], [date(2025, 6, 1), date(2025, 7, 1)])
        self.assertEqual(self.periodo("2025", "12")[1], [date(2025, 12, 1), date(2026, 1, 1)])

    def test_solo_mes_y_sin_filtro(self):
        self.assertEqual(self.periodo(None, "3"), (["EXTRACT(MONTH FROM jornada) = %s"], [3]))
        self.assertEqual(self.periodo(None, None), ([], []))


class InsercionComps(unittest.TestCase):
    def test_id_repetido_en_el_archivo_se_envia_una_vez_y_en_lotes_grandes(self):
        fila = {"id_unico": "A", "fecha_real": None, "fecha_jornada": None, "cliente_id": "1",
                "nombre_cliente": "x", "descripcion_cat": "", "descripcion_prod": "",
                "micros": 1, "estado": "", "usuario_id": "u", "nombre": "n"}
        filas = [fila, dict(fila, micros=2), dict(fila, id_unico="B")]
        with mock.patch.object(comps_repository, "get_connection", return_value=ConexionFalsa()), \
                mock.patch.object(comps_repository, "execute_values",
                                  return_value=[{"nueva": True}, {"nueva": True}]) as ev:
            resultado = comps_repository.insertar_filas(filas)
        valores = ev.call_args.args[2]
        self.assertEqual([v[0] for v in valores], ["A", "B"])
        self.assertEqual(valores[0][7], 2)  # queda la última aparición
        self.assertEqual(ev.call_args.kwargs["page_size"], database.LOTE_INSERCION)
        self.assertEqual(resultado, {"inserted": 2, "skipped": 1})


if __name__ == "__main__":
    unittest.main()
