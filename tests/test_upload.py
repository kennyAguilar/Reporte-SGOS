"""Pruebas de extremo a extremo de las cargas de Excel (modules/upload.py).

Generan Excel en memoria con openpyxl, los suben con el test client de Flask
y revisan qué filas llegarían a la base. NO tocan la base real:
- DATABASE_URL se vacía antes de importar la app (load_dotenv no sobrescribe
  variables ya definidas) y psycopg2.connect queda bloqueado;
- las funciones de los repositorios se reemplazan por dobles que guardan las
  filas recibidas.
"""
import io
import os
import time
import unittest
from datetime import datetime
from unittest import mock

os.environ["DATABASE_URL"] = ""
os.environ.setdefault("SECRET_KEY", "clave-de-prueba")

import psycopg2  # noqa: E402

psycopg2.connect = mock.Mock(side_effect=AssertionError("Una prueba intentó conectarse a la base real"))

from openpyxl import Workbook  # noqa: E402
from werkzeug.security import generate_password_hash  # noqa: E402

import app as app_mod  # noqa: E402
from core.auth import huella_password  # noqa: E402
from repositories import (  # noqa: E402
    coinin_repository,
    comps_repository,
    config_repository,
    getnet_repository,
    mesas_repository,
    premios_repository,
    upload_repository,
    usuarios_repository,
)

ID_REAL = "301520020100798342607"
ID_COMO_NUMERO = int(float(ID_REAL))  # lo que deja Excel al convertirlo a número
USUARIO = {"id": 1, "username": "prueba", "password_hash": generate_password_hash("x"),
           "is_admin": False, "activo": True}


def excel(filas, hoja="Sheet1", filas_previas=0):
    """Arma un .xlsx en memoria. `filas_previas` = filas de título antes del encabezado."""
    libro = Workbook()
    hoja_xl = libro.active
    hoja_xl.title = hoja
    for _ in range(filas_previas):
        hoja_xl.append(["Reporte SGOS"])
    for fila in filas:
        hoja_xl.append(fila)
    contenido = io.BytesIO()
    libro.save(contenido)
    contenido.seek(0)
    return contenido


class CargaBase(unittest.TestCase):
    def setUp(self):
        self.app = app_mod.app
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()
        with self.app.test_request_context():
            huella = huella_password(USUARIO["password_hash"])
        with self.client.session_transaction() as s:
            s.update(user_id=1, username="prueba", is_admin=False, pwd=huella,
                     verificado=int(time.time()), _csrf_token="tok")

        self.insertadas = {}

        def insertar(nombre):
            def _insertar(filas):
                self.insertadas[nombre] = filas
                return {"inserted": len(filas), "skipped": 0}
            return _insertar

        parches = [
            mock.patch.object(usuarios_repository, "get_user_by_id", return_value=dict(USUARIO)),
            mock.patch.object(upload_repository, "registrar_carga"),
            mock.patch.object(config_repository, "upsert_jefaturas_desde_comps", return_value=0),
        ]
        for nombre, repo in [("getnet", getnet_repository), ("premios", premios_repository),
                             ("comps", comps_repository), ("coinin", coinin_repository),
                             ("mesas", mesas_repository)]:
            parches.append(mock.patch.object(repo, "insertar_filas", side_effect=insertar(nombre)))
            esquema = f"ensure_{nombre}_schema"
            if hasattr(repo, esquema):
                parches.append(mock.patch.object(repo, esquema))
        for parche in parches:
            parche.start()
            self.addCleanup(parche.stop)

    def subir(self, url, contenido):
        respuesta = self.client.post(
            url,
            data={"_csrf_token": "tok", "archivo": (contenido, "datos.xlsx")},
            content_type="multipart/form-data",
        )
        self.assertEqual(respuesta.status_code, 302, respuesta.get_data(as_text=True)[:500])
        with self.client.session_transaction() as s:
            mensajes = s.get("_flashes", [])
        return " ".join(texto for _, texto in mensajes)


GETNET_COLS = ["Jornada", "Fecha", "Id Cliente", "Monto", "Voucher", "Slot Attendant", "Forma Pago"]


class CargaGetnet(CargaBase):
    def test_id_texto_exacto_y_fecha_vacia_omite_solo_esa_fila(self):
        contenido = excel([
            GETNET_COLS,
            [datetime(2026, 1, 1), datetime(2026, 1, 1, 18, 19), ID_REAL, 20000, 973, "Ana", "Débito"],
            [datetime(2026, 1, 1), None, ID_REAL, 15000, 974, "Ana", "Débito"],
            [None, None, None, None, None, None, None],  # fila vacía en medio: se ignora
            [datetime(2026, 1, 2), datetime(2026, 1, 2, 11, 0), "'" + ID_REAL, 5000, 975, "Luis", "Crédito"],
        ], filas_previas=1)
        mensaje = self.subir("/upload", contenido)
        filas = self.insertadas["getnet"]
        self.assertEqual(len(filas), 2, mensaje)
        self.assertIn(f"_{ID_REAL}_20000_973", filas[0]["id_unico"])
        self.assertIn(f"_{ID_REAL}_5000_975", filas[1]["id_unico"])
        self.assertIn("1 fila(s) con error", mensaje)  # solo la de fecha vacía

    def test_id_como_numero_rechaza_el_archivo(self):
        contenido = excel([
            GETNET_COLS,
            [datetime(2026, 1, 1), datetime(2026, 1, 1, 18, 19), ID_REAL, 20000, 973, "Ana", "Débito"],
            [datetime(2026, 1, 1), datetime(2026, 1, 1, 19, 0), ID_COMO_NUMERO, 15000, 974, "Ana", "Débito"],
        ], filas_previas=1)
        mensaje = self.subir("/upload", contenido)
        self.assertNotIn("getnet", self.insertadas)  # no se guardó NADA
        self.assertIn("perdió dígitos", mensaje)
        self.assertIn("1 fila(s): 4", mensaje)  # fila 4 del Excel
        self.assertIn("Vuelve a descargar", mensaje)


PREMIOS_COLS = ["Fecha", "Máquina", "ID Mensaje", "Cliente", "Transferencia Final", "Slot Attendant", "Tipo de Pago"]


class CargaPremios(CargaBase):
    def test_id_mensaje_sin_punto_cero_aunque_haya_celdas_vacias(self):
        contenido = excel([
            PREMIOS_COLS,
            [datetime(2026, 1, 1, 12), 12, 123456, "Juan", 5000, "Ana", "HP"],
            [datetime(2026, 1, 1, 13), 13, None, "Pedro", 7000, "Ana", "HP"],
            [datetime(2026, 1, 2, 2), 14, 123457, "Rosa", 9000, "Luis", "HP"],
        ], filas_previas=1)
        mensaje = self.subir("/upload/premios", contenido)
        ids = [f["id_unico"] for f in self.insertadas["premios"]]
        self.assertEqual(ids[0], "123456", mensaje)
        self.assertEqual(ids[2], "123457")
        self.assertTrue(ids[1].startswith("2026-01-01_2026-01-01_13_Pedro"))  # clave alternativa
        self.assertEqual(self.insertadas["premios"][2]["jornada"].isoformat(), "2026-01-01")

    def test_fecha_vacia_no_rompe_la_carga(self):
        contenido = excel([
            PREMIOS_COLS,
            [datetime(2026, 1, 1, 12), 12, 123456, "Juan", 5000, "Ana", "HP"],
            [None, 13, 123458, "Pedro", 7000, "Ana", "HP"],
        ], filas_previas=1)
        mensaje = self.subir("/upload/premios", contenido)
        self.assertEqual(len(self.insertadas["premios"]), 1)
        self.assertIn("1 fila(s) con error", mensaje)


COMPS_COLS = ["Consumo Id", "Fecha Real", "Cliente Id", "Nombre Cliente", "Descripcion Cat",
              "Descripcion Prod", "Micros", "Estado", "Usuario Id", "Nombre"]


class CargaComps(CargaBase):
    def _fila(self, cliente_id):
        return [229810, datetime(2026, 1, 1, 12), cliente_id, "Juan", "Bebidas", "Café", 45, "QUEMADO", 7, "Jefa"]

    def test_id_texto(self):
        contenido = excel([COMPS_COLS, self._fila(ID_REAL)], hoja="RrtIformeGeneral", filas_previas=7)
        self.subir("/upload/comps", contenido)
        self.assertEqual(self.insertadas["comps"][0]["cliente_id"], ID_REAL)

    def test_id_como_numero_rechaza_con_fila_correcta(self):
        contenido = excel([COMPS_COLS, self._fila(ID_COMO_NUMERO)], hoja="RrtIformeGeneral", filas_previas=7)
        mensaje = self.subir("/upload/comps", contenido)
        self.assertNotIn("comps", self.insertadas)
        self.assertIn("1 fila(s): 9", mensaje)  # encabezado en la fila 8, datos desde la 9


COININ_COLS = ["Gaming Date", "Player ID", "Full Name", "Player Level", "Coin In Amount",
               "Prom Jugado", "Total Games played"]


class CargaCoinIn(CargaBase):
    def test_id_texto_y_numero_pequeno(self):
        contenido = excel([
            COININ_COLS,
            [datetime(2026, 1, 1), ID_REAL, "Juan", "Oro", "$1.652.845", 100, 50],
            [datetime(2026, 1, 1), 12345, "Rosa", "Plata", 1000, 10, 5],  # número exacto: se acepta
        ], hoja="Hoja1", filas_previas=3)
        self.subir("/upload/coinin/mda", contenido)
        ids = [f["player_id"] for f in self.insertadas["coinin"]]
        self.assertEqual(ids, [ID_REAL, "12345"])

    def test_id_como_numero_rechaza(self):
        contenido = excel([
            COININ_COLS,
            [datetime(2026, 1, 1), ID_COMO_NUMERO, "Juan", "Oro", 1000, 100, 50],
        ], hoja="Hoja1", filas_previas=3)
        mensaje = self.subir("/upload/coinin/mda", contenido)
        self.assertNotIn("coinin", self.insertadas)
        self.assertIn("1 fila(s): 5", mensaje)  # 3 títulos + encabezado en la 4


MESAS_COLS = ["ID_SESION", "ID_CLIENTE", "NOMBRE", "CATEGORIA", "MESA", "JUEGO", "FECHA_OPERACION", "PUNTOS_OBTENIDOS"]


class CargaMesas(CargaBase):
    def test_id_texto(self):
        contenido = excel([MESAS_COLS, [98765, ID_REAL, "Juan", "Oro", "M1", "BJ", "05-01-2026", 3]], hoja="Hoja1")
        self.subir("/upload/mesas", contenido)
        fila = self.insertadas["mesas"][0]
        self.assertEqual((fila["id_unico"], fila["id_cliente"], fila["coin_in"]), ("98765", ID_REAL, 3000))
        self.assertEqual(fila["fecha_operacion"].isoformat(), "2026-01-05")

    def test_id_como_numero_rechaza(self):
        contenido = excel([MESAS_COLS, [98765, ID_COMO_NUMERO, "Juan", "Oro", "M1", "BJ", "05-01-2026", 3]], hoja="Hoja1")
        mensaje = self.subir("/upload/mesas", contenido)
        self.assertNotIn("mesas", self.insertadas)
        self.assertIn("1 fila(s): 2", mensaje)


if __name__ == "__main__":
    unittest.main()
