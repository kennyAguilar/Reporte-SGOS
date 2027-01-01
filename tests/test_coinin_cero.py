"""Coin In Cero: las jornadas sin Coin In cargado no cuentan como "no jugó"."""
import unittest
from datetime import date
from unittest import mock

from tests.test_exportar import ConSesion
from repositories import coinin_cero_repository as repo


def _dias(faltan, hasta=6):
    return [{"jornada": date(2026, 9, d), "falta": d in faltan} for d in range(1, hasta + 1)]


class RangosFaltantes(unittest.TestCase):
    def test_une_dias_seguidos_y_separa_los_cortados(self):
        self.assertEqual(
            repo._rangos_faltantes(_dias({1, 2, 3, 5}), "falta"),
            ["01/09/2026 al 03/09/2026", "05/09/2026"],
        )

    def test_sin_faltantes(self):
        self.assertEqual(repo._rangos_faltantes(_dias(set()), "falta"), [])


class ConsultaBase(unittest.TestCase):
    def test_exige_ambas_fuentes_y_un_parametro_por_marca(self):
        casos = [(), ("2026",), ("2026", "9"), (None, "9"), ("2026", "9", "ana", "MDA")]
        for args in casos:
            with self.subTest(args=args):
                sql, params = repo._cte(*args)
                self.assertEqual(sql.count("%s"), len(params))
                self.assertIn("c.fecha_jornada IN (SELECT jornada FROM coinin", sql)
                self.assertIn("c.fecha_jornada IN (SELECT fecha_operacion FROM mesas", sql)


class Aviso(ConSesion):
    DATOS = {"mda": ["01/09/2026 al 30/09/2026"], "mesas": [], "jornadas": "30",
             "cortesias": "100", "monto": "$5.000"}

    def _pagina(self, ruta, datos):
        with mock.patch.object(repo, "get_jornadas_sin_juego", return_value=datos):
            return self.client.get(ruta).get_data(as_text=True)

    def test_avisa_solo_lo_que_falta(self):
        for ruta in ("/coinin-cero/", "/coinin-cero/detalle"):
            with self.subTest(ruta=ruta):
                html = self._pagina(ruta, self.DATOS)
                self.assertIn("01/09/2026 al 30/09/2026", html)
                self.assertIn("/upload/coinin/mda", html)
                self.assertNotIn("Mesas (MDJ):", html)

    def test_sin_faltantes_no_hay_aviso(self):
        self.assertNotIn("Falta cargar Coin In", self._pagina("/coinin-cero/", None))


if __name__ == "__main__":
    unittest.main()
