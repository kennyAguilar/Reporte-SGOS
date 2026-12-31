"""Exportar a Excel (modules/exportar.py) e interruptor "Filas totales".

Sin base real: los repositorios se reemplazan por dobles.
"""
import io
import time
import unittest
from datetime import date, datetime
from unittest import mock

from openpyxl import load_workbook

from tests.test_upload import USUARIO, app_mod  # noqa: F401  (bloquea la BD real)
from core.auth import huella_password
from modules import exportar
from repositories import exportar_repository, getnet_repository, usuarios_repository

ID_21 = "301520020100798342607"


class ConSesion(unittest.TestCase):
    def setUp(self):
        self.app = app_mod.app
        self.client = self.app.test_client()
        with self.app.test_request_context():
            huella = huella_password(USUARIO["password_hash"])
        with self.client.session_transaction() as s:
            s.update(user_id=1, username="prueba", is_admin=False, pwd=huella,
                     verificado=int(time.time()))
        parche = mock.patch.object(usuarios_repository, "get_user_by_id", return_value=dict(USUARIO))
        parche.start()
        self.addCleanup(parche.stop)

    def mensajes(self):
        with self.client.session_transaction() as s:
            return " ".join(m for _, m in s.get("_flashes", []))


class Exportar(ConSesion):
    def test_excel_con_filtros_nombre_e_ids_como_texto(self):
        filas = [(date(2026, 3, 1), datetime(2026, 3, 1, 10, 53), ID_21, "ANA", 3500)]
        with mock.patch.object(exportar_repository, "contar", return_value=1) as contar, \
                mock.patch.object(exportar_repository, "filas",
                                  return_value=(["Jornada", "Fecha", "Id", "Cliente", "Micros"], filas)):
            r = self.client.get("/exportar/comps?anio=2026&mes=3&nombre=ana&mes=x")
        self.assertEqual(r.status_code, 200)
        self.assertIn("SGOS_comps_2026_03_", r.headers["Content-Disposition"])
        filtros = contar.call_args.args[1]
        self.assertEqual((filtros["anio"], filtros["mes"], filtros["nombre"]), ("2026", "3", "ana"))
        hoja = load_workbook(io.BytesIO(r.data)).active
        self.assertEqual(hoja["A1"].value, "Jornada")
        self.assertEqual(hoja["C2"].value, ID_21)  # 21 dígitos intactos, como texto
        self.assertEqual(hoja["C2"].data_type, "s")
        self.assertEqual(hoja["E2"].value, 3500)

    def test_sobre_el_maximo_vuelve_con_aviso(self):
        with mock.patch.object(exportar_repository, "contar", return_value=exportar.MAX_FILAS + 1), \
                mock.patch.object(exportar_repository, "filas") as filas:
            r = self.client.get("/exportar/coinin?anio=2026")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/coinin/mda?anio=2026", r.headers["Location"])
        self.assertIn("máximo", self.mensajes())
        filas.assert_not_called()

    def test_error_de_base_vuelve_con_aviso(self):
        with mock.patch.object(exportar_repository, "contar", side_effect=RuntimeError("caída")):
            r = self.client.get("/exportar/getnet")
        self.assertEqual(r.status_code, 302)
        self.assertIn("No se pudo", self.mensajes())

    def test_modulo_desconocido(self):
        self.assertEqual(self.client.get("/exportar/users").status_code, 404)

    def test_getnet_usa_el_where_del_modulo_con_inactivos(self):
        where, _ = exportar_repository.MODULOS["getnet"]["where"](
            {"anio": None, "mes": None, "nombre": None})
        self.assertEqual(where, getnet_repository._where()[0])


class BotonDelHeader(ConSesion):
    def test_url_por_vista(self):
        with self.app.test_request_context():
            self.assertEqual(exportar.url_exportacion("getnet", None, {"anio": "2026", "nombre": ""}),
                             "/exportar/getnet?anio=2026")
            self.assertEqual(exportar.url_exportacion("coinin", "MDJ", {}), "/exportar/mesas")
            self.assertEqual(exportar.url_exportacion("coinin", "MDA", {}), "/exportar/coinin")
            self.assertIsNone(exportar.url_exportacion("asistentes", None, {}))
            self.assertIsNone(exportar.url_exportacion(None, None, {}))

    def test_boton_y_confirmacion(self):
        html = self.client.get("/getnet/").get_data(as_text=True)
        self.assertIn('id="btn-exportar"', html)
        self.assertIn("data-confirmar", html)  # sin año ni mes: pide confirmar
        html = self.client.get("/getnet/?anio=2026").get_data(as_text=True)
        self.assertNotIn("data-confirmar", html)
        self.assertNotIn('id="btn-exportar"', self.client.get("/").get_data(as_text=True))


class FilasTotales(ConSesion):
    def test_encendido_por_defecto_y_apagado_oculta_totales(self):
        self.assertNotIn("sin-filas-totales", self.client.get("/getnet/historico").get_data(as_text=True))
        # Formulario con el interruptor encendido: manda "off" y "on".
        html = self.client.get("/getnet/historico?filas_totales=off&filas_totales=on").get_data(as_text=True)
        self.assertNotIn("sin-filas-totales", html)
        html = self.client.get("/getnet/historico?filas_totales=off").get_data(as_text=True)
        self.assertIn('class="sin-filas-totales"', html)


if __name__ == "__main__":
    unittest.main()
