"""Pruebas de core/sgos_parse.py: la limpieza de cada columna de los Excel."""
import unittest
from datetime import date, datetime

import numpy as np
import pandas as pd

from core import sgos_parse as sp
from repositories import getnet_repository, premios_repository

# ID real de 21 dígitos (de la base) y lo que queda de él si en el Excel se
# convierte la columna a número: Excel guarda 15 dígitos e inventa el resto.
ID_REAL = "301520020100798342607"
ID_COMO_NUMERO = int(float(ID_REAL))  # 301520020100798283776


class EsVacio(unittest.TestCase):
    def test_vacios(self):
        for valor in (None, float("nan"), np.nan, pd.NaT, pd.NA, "", "   "):
            with self.subTest(valor=valor):
                self.assertTrue(sp.es_vacio(valor))

    def test_no_vacios(self):
        for valor in (0, 0.0, "0", "x", datetime(2026, 1, 1), False, [1, 2]):
            with self.subTest(valor=valor):
                self.assertFalse(sp.es_vacio(valor))


class NumeroSinPrecision(unittest.TestCase):
    def test_numeros_grandes(self):
        for valor in (ID_COMO_NUMERO, float(ID_REAL), 10**15, np.int64(10**16), np.float64(3e20), -(10**15)):
            with self.subTest(valor=valor):
                self.assertTrue(sp.numero_sin_precision(valor))

    def test_numeros_exactos_y_no_numeros(self):
        for valor in (10**15 - 1, 123456, 1.5, ID_REAL, None, float("nan"), True, pd.NaT):
            with self.subTest(valor=valor):
                self.assertFalse(sp.numero_sin_precision(valor))


class IdsGrandes(unittest.TestCase):
    """limpiar_id_cliente y limpiar_player_id (usan _texto_id_grande)."""

    def test_texto_se_conserva_exacto(self):
        self.assertEqual(sp.limpiar_id_cliente(ID_REAL), ID_REAL)
        self.assertEqual(sp.limpiar_id_cliente(f"  '{ID_REAL} "), ID_REAL)
        self.assertEqual(sp.limpiar_player_id(ID_REAL), ID_REAL)

    def test_numero_grande_se_rechaza(self):
        for valor in (ID_COMO_NUMERO, float(ID_REAL), np.int64(10**17)):
            with self.subTest(valor=valor):
                with self.assertRaisesRegex(ValueError, "perdió dígitos"):
                    sp.limpiar_id_cliente(valor)
                with self.assertRaises(ValueError):
                    sp.limpiar_player_id(valor)

    def test_numero_pequeno_es_exacto(self):
        self.assertEqual(sp.limpiar_player_id(12345), "12345")
        self.assertEqual(sp.limpiar_player_id(12345.0), "12345")
        self.assertEqual(sp.limpiar_player_id(np.int64(12345)), "12345")

    def test_decimal_y_notacion_cientifica_se_rechazan(self):
        with self.assertRaises(ValueError):
            sp.limpiar_id_cliente(12.5)
        with self.assertRaisesRegex(ValueError, "notación científica"):
            sp.limpiar_id_cliente("3.0152E+20")

    def test_vacio(self):
        self.assertEqual(sp.limpiar_id_cliente(None), "")
        self.assertEqual(sp.limpiar_id_cliente(float("nan")), "")


class Textos(unittest.TestCase):
    def test_limpiar_texto(self):
        self.assertEqual(sp.limpiar_texto("  Juan  "), "Juan")
        self.assertEqual(sp.limpiar_texto(None), "")
        self.assertEqual(sp.limpiar_texto(float("nan")), "")
        self.assertEqual(sp.limpiar_texto(12), "12")

    def test_voucher_maquina_sesion_sin_punto_cero(self):
        for funcion in (sp.normalizar_voucher, sp.normalizar_maquina, sp.limpiar_id_sesion):
            with self.subTest(funcion=funcion.__name__):
                self.assertEqual(funcion(973.0), "973")
                self.assertEqual(funcion(973), "973")
                self.assertEqual(funcion(" A-12 "), "A-12")
                self.assertEqual(funcion(None), "")

    def test_usuario_id(self):
        self.assertEqual(sp.limpiar_usuario_id(45.0), "45")
        self.assertEqual(sp.limpiar_usuario_id("'12 34"), "1234")
        self.assertEqual(sp.limpiar_usuario_id(None), "")

    def test_consumo_id(self):
        self.assertEqual(sp.limpiar_consumo_id(229810.0), "229810")
        self.assertEqual(sp.limpiar_consumo_id("229810.0"), "229810")
        self.assertEqual(sp.limpiar_consumo_id("'229810"), "229810")
        self.assertEqual(sp.limpiar_consumo_id(None), "")


class IdMensajePremios(unittest.TestCase):
    """El mismo registro debe dar el mismo id_unico venga como venga."""

    def test_mismo_id_en_todos_los_formatos(self):
        for valor in (123456, 123456.0, np.int64(123456), np.float64(123456.0),
                      "123456", "123456.0", "'123456", " 123456 "):
            with self.subTest(valor=valor):
                self.assertEqual(sp.limpiar_id_mensaje(valor), "123456")

    def test_columna_con_una_celda_vacia(self):
        # pandas lee la columna como float64 por la celda vacía.
        columna = pd.Series([123456, None, 123457])
        self.assertEqual(columna.dtype, "float64")
        self.assertEqual([sp.limpiar_id_mensaje(v) for v in columna], ["123456", "", "123457"])

    def test_texto_no_numerico_se_conserva(self):
        self.assertEqual(sp.limpiar_id_mensaje("ABC-1.0"), "ABC-1.0")

    def test_numero_grande_se_rechaza(self):
        with self.assertRaises(ValueError):
            sp.limpiar_id_mensaje(ID_COMO_NUMERO)


class Numeros(unittest.TestCase):
    def test_monto(self):
        self.assertEqual(sp.limpiar_monto(20000), 20000)
        self.assertEqual(sp.limpiar_monto(19999.6), 20000)
        self.assertEqual(sp.limpiar_monto("$20.000"), 20000)
        for valor in (None, float("nan"), "", "$", "-"):
            with self.subTest(valor=valor):
                with self.assertRaises(ValueError):
                    sp.limpiar_monto(valor)

    def test_micros(self):
        self.assertEqual(sp.limpiar_micros(45.0), 45)
        self.assertEqual(sp.limpiar_micros("1.500"), 1500)
        with self.assertRaises(ValueError):
            sp.limpiar_micros(None)

    def test_entero_opcional(self):
        self.assertEqual(sp.limpiar_entero_opcional(None), 0)
        self.assertEqual(sp.limpiar_entero_opcional(1652845.0), 1652845)
        self.assertEqual(sp.limpiar_entero_opcional("$1.652.845"), 1652845)
        self.assertEqual(sp.limpiar_entero_opcional("-142.500"), -142500)
        self.assertEqual(sp.limpiar_entero_opcional("(1.500)"), -1500)
        self.assertEqual(sp.limpiar_entero_opcional("$"), 0)

    def test_puntos_obtenidos(self):
        self.assertEqual(sp.limpiar_puntos_obtenidos(None), 0)
        self.assertEqual(sp.limpiar_puntos_obtenidos(12.0), 12)
        self.assertEqual(sp.limpiar_puntos_obtenidos("1.200"), 1200)
        self.assertEqual(sp.limpiar_puntos_obtenidos("x"), 0)


class Fechas(unittest.TestCase):
    def test_fecha_vacia_es_error_de_la_fila(self):
        """Antes NaT pasaba como fecha válida y rompía la carga completa."""
        for funcion in (sp.parsear_fecha, sp.normalizar_jornada, sp.normalizar_fecha_operacion):
            for valor in (pd.NaT, None, float("nan"), ""):
                with self.subTest(funcion=funcion.__name__, valor=valor):
                    with self.assertRaisesRegex(ValueError, "vacía"):
                        funcion(valor)
        with self.assertRaisesRegex(ValueError, "vacía"):
            sp.calcular_jornada_premios(pd.NaT)

    def test_parsear_fecha(self):
        self.assertEqual(sp.parsear_fecha("01-02-2026 18:19"), datetime(2026, 2, 1, 18, 19))
        ts = pd.Timestamp("2026-01-01 10:30")
        self.assertEqual(sp.parsear_fecha(ts), ts)
        with self.assertRaisesRegex(ValueError, "inválida"):
            sp.parsear_fecha("no es fecha")

    def test_normalizar_jornada(self):
        self.assertEqual(sp.normalizar_jornada(datetime(2026, 1, 1, 9)), date(2026, 1, 1))
        self.assertEqual(sp.normalizar_jornada(date(2026, 1, 1)), date(2026, 1, 1))
        self.assertEqual(sp.normalizar_jornada("2026-01-01"), date(2026, 1, 1))
        self.assertEqual(sp.normalizar_jornada(pd.Timestamp("2026-01-01")), date(2026, 1, 1))

    def test_fecha_operacion_dia_primero(self):
        self.assertEqual(sp.normalizar_fecha_operacion("05-01-2026"), date(2026, 1, 5))

    def test_jornada_premios_10_a_8(self):
        casos = {
            datetime(2026, 1, 1, 10, 30): date(2026, 1, 1),
            datetime(2026, 1, 1, 23, 45): date(2026, 1, 1),
            datetime(2026, 1, 2, 0, 30): date(2026, 1, 1),
            datetime(2026, 1, 2, 7, 59): date(2026, 1, 1),
            # 09 h: cambio de hora de invierno, la jornada ya está abierta.
            datetime(2026, 1, 2, 9, 0): date(2026, 1, 2),
            datetime(2026, 1, 2, 9, 59): date(2026, 1, 2),
            datetime(2026, 1, 2, 10, 0): date(2026, 1, 2),
            datetime(2026, 1, 1, 5): date(2025, 12, 31),  # cruce de año
        }
        for fecha, jornada in casos.items():
            with self.subTest(fecha=fecha):
                self.assertEqual(sp.calcular_jornada_premios(fecha), jornada)
        with self.assertRaises(ValueError):
            sp.calcular_jornada_premios(date(2026, 1, 1))

    def test_tablas_por_hora_incluyen_las_24_horas_en_orden(self):
        for repo in (getnet_repository, premios_repository):
            with self.subTest(repo=repo.__name__):
                self.assertEqual(repo.HORAS_JORNADA[0], 9)
                self.assertEqual(repo.HORAS_JORNADA[-1], 8)
                self.assertEqual(sorted(repo.HORAS_JORNADA), list(range(24)))


class IdUnicos(unittest.TestCase):
    def test_getnet(self):
        self.assertEqual(
            sp.construir_id_unico(date(2026, 1, 1), datetime(2026, 1, 1, 18, 19), ID_REAL, 20000, "973"),
            f"2026-01-01_2026-01-01T18:19:00_{ID_REAL}_20000_973",
        )

    def test_premios_prefiere_id_mensaje_y_si_no_combina(self):
        args = (datetime(2026, 1, 2, 1), date(2026, 1, 1), "12", "Juan", 5000, "HP")
        self.assertEqual(sp.construir_id_unico_premios(123456.0, *args), "123456")
        self.assertEqual(sp.construir_id_unico_premios(None, *args), "2026-01-02_2026-01-01_12_Juan_5000_HP")

    def test_comps(self):
        self.assertEqual(sp.construir_id_unico_comps(229810.0, None, "", "", 0, ""), "229810")
        self.assertEqual(
            sp.construir_id_unico_comps(None, datetime(2026, 1, 1, 12), ID_REAL, "Bebida", 45, "7"),
            f"2026-01-01T12:00:00_{ID_REAL}_Bebida_45_7",
        )

    def test_coinin(self):
        self.assertEqual(sp.construir_id_unico_coinin("MDA", date(2026, 1, 1), ID_REAL), f"MDA_2026-01-01_{ID_REAL}")

    def test_mesas(self):
        self.assertEqual(sp.construir_id_unico_mesas(98765.0, date(2026, 1, 1), ID_REAL, "M1", "BJ", 3), "98765")
        self.assertEqual(
            sp.construir_id_unico_mesas(None, date(2026, 1, 1), ID_REAL, "M1", "BJ", 3),
            f"2026-01-01_{ID_REAL}_M1_BJ_3",
        )


if __name__ == "__main__":
    unittest.main()
