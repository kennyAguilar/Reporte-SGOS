"""Filtros de la URL (core/filtros.py) y filtro de asistentes activos.

No tocan la base real: reutilizan el arranque de tests/test_upload.py, que
vacía DATABASE_URL y bloquea psycopg2.connect antes de importar la app.
"""
import time
import unittest
from unittest import mock

from tests.test_upload import USUARIO, app_mod  # noqa: F401  (bloquea la BD real)
from core.auth import huella_password
from core.filtros import MESES, leer_filtros, validar_anio, validar_mes, validar_texto
from repositories import (
    asistentes_repository,
    getnet_repository,
    home_repository,
    premios_repository,
    usuarios_repository,
)
from repositories.filtros_sql import FILTRO_ACTIVOS


class Validadores(unittest.TestCase):
    def test_anio(self):
        self.assertEqual(validar_anio("2025"), "2025")
        self.assertEqual(validar_anio(" 2025 "), "2025")
        for raro in (None, "", "abc", "2025.5", "-2025", "1999", "2101", "99999", "²⁰²⁵", "1e3"):
            self.assertIsNone(validar_anio(raro), raro)

    def test_mes(self):
        self.assertEqual(validar_mes("3"), "3")
        self.assertEqual(validar_mes("03"), "3")
        for raro in (None, "", "0", "13", "marzo", "3.0", "-1"):
            self.assertIsNone(validar_mes(raro), raro)

    def test_texto(self):
        self.assertIsNone(validar_texto("   "))
        self.assertEqual(validar_texto("  Ana "), "Ana")
        self.assertEqual(len(validar_texto("x" * 5000)), 100)

    def test_meses(self):
        self.assertEqual(len(MESES), 12)
        self.assertEqual(MESES[0], (1, "Enero"))


class LeerFiltros(unittest.TestCase):
    def leer(self, query, **kwargs):
        with app_mod.app.test_request_context("/?" + query):
            return leer_filtros(**kwargs)

    def test_valores_raros_equivalen_a_todos(self):
        anio, mes, nombre, filtros, anios = self.leer("anio=abc&mes=13&nombre=%20%20")
        self.assertEqual((anio, mes, nombre), (None, None, None))
        self.assertEqual(filtros["anio"], None)
        self.assertEqual(filtros["nombre"], "")
        self.assertEqual(len(anios), 6)

    def test_anio_pedido_sin_datos_queda_en_el_selector(self):
        anio, mes, _, filtros, anios = self.leer(
            "anio=2019&mes=07", anios_disponibles=lambda: [2026, 2025]
        )
        self.assertEqual((anio, mes), ("2019", "7"))
        self.assertEqual(anios, [2026, 2025, 2019])

    def test_extras(self):
        *_, filtros, _ = self.leer("nivel=%20Oro%20&filas_totales=on", extras=("nivel", "area"))
        self.assertEqual(filtros["nivel"], "Oro")
        self.assertEqual(filtros["area"], "")
        self.assertTrue(filtros["filas_totales"])


class FiltroActivos(unittest.TestCase):
    def test_una_sola_regla_y_conserva_filas_sin_asistente(self):
        # COALESCE: una fila con asistente NULL no se descarta por el NOT IN.
        self.assertIn("COALESCE(slot_attendant, '')", FILTRO_ACTIVOS)
        for repo in (getnet_repository, premios_repository, asistentes_repository):
            where, _ = repo._where()
            self.assertIn(FILTRO_ACTIVOS, where, repo.__name__)
        modulos = {m["clave"]: m for m in home_repository.MODULOS}
        self.assertEqual(modulos["getnet"]["extra_where"], FILTRO_ACTIVOS)
        self.assertEqual(modulos["premios"]["extra_where"], FILTRO_ACTIVOS)


class VistasConFiltrosRaros(unittest.TestCase):
    """Una URL con valores raros carga la página y no llega a los repositorios."""

    def setUp(self):
        self.client = app_mod.app.test_client()
        with app_mod.app.test_request_context():
            huella = huella_password(USUARIO["password_hash"])
        with self.client.session_transaction() as s:
            s.update(user_id=1, username="prueba", is_admin=False, pwd=huella,
                     verificado=int(time.time()))
        parche = mock.patch.object(usuarios_repository, "get_user_by_id", return_value=dict(USUARIO))
        parche.start()
        self.addCleanup(parche.stop)

    def test_getnet_dashboard(self):
        with mock.patch.object(getnet_repository, "get_kpis_dashboard", return_value=None) as kpis, \
                mock.patch.object(getnet_repository, "get_anios_disponibles", return_value=[2026]):
            respuesta = self.client.get("/getnet/?anio=abc&mes=13&nombre=Ana")
        self.assertEqual(respuesta.status_code, 200)
        kpis.assert_called_once_with(None, None, "Ana")


if __name__ == "__main__":
    unittest.main()
