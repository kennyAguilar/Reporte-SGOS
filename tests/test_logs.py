"""Pruebas del logging: qué queda registrado y que nunca aparezcan contraseñas."""
import logging
import time
import unittest
from unittest import mock

from tests.test_upload import USUARIO, CargaBase, GETNET_COLS, ID_REAL, excel  # app sin BD real

from datetime import datetime  # noqa: E402

from core.consultas import consulta_segura  # noqa: E402
from core.logs import configurar_logging  # noqa: E402
from modules import auth as mod_auth, config as mod_config  # noqa: E402
from repositories import upload_repository  # noqa: E402


def _texto(captura):
    return "\n".join(captura.output)


class ConsultaSegura(unittest.TestCase):
    def test_error_se_registra_y_devuelve_none(self):
        def consulta_rota():
            raise RuntimeError("BD caída")

        with self.assertLogs("core.consultas", level="ERROR") as captura:
            self.assertIsNone(consulta_segura(consulta_rota))
        self.assertIn("consulta_rota", _texto(captura))
        self.assertIn("RuntimeError", "\n".join(str(r.exc_info) for r in captura.records))

    def test_sin_error_devuelve_el_resultado(self):
        self.assertEqual(consulta_segura(lambda a, b=0: a + b, 2, b=3), 5)


class ConfigurarLogging(unittest.TestCase):
    def test_un_solo_handler_aunque_se_llame_varias_veces(self):
        configurar_logging()
        configurar_logging()
        propios = [h for h in logging.getLogger().handlers if getattr(h, "_sgos", False)]
        self.assertEqual(len(propios), 1)


class EventosRegistrados(CargaBase):
    def _login(self, password):
        self.client.get("/logout")
        token = "tok2"
        with self.client.session_transaction() as s:
            s["_csrf_token"] = token
        return self.client.post("/login", data={"username": "prueba", "password": password, "_csrf_token": token})

    def test_login_ok_y_fallido_sin_contrasena(self):
        with mock.patch.object(mod_auth, "get_user_by_username", return_value=dict(USUARIO)), \
             mock.patch.object(mod_auth, "update_last_login"), \
             self.assertLogs(self.app.logger, level="INFO") as captura:
            self._login("clave-secreta-mala")
            self._login("x")
        texto = _texto(captura)
        self.assertIn("Login fallido: usuario 'prueba' (contraseña incorrecta)", texto)
        self.assertIn("Login: 'prueba' inició sesión", texto)
        self.assertNotIn("clave-secreta-mala", texto)
        self.assertNotIn(USUARIO["password_hash"], texto)

    def test_carga_deja_resumen_y_fallo_de_upload_log_no_rompe(self):
        contenido = excel([
            GETNET_COLS,
            [datetime(2026, 1, 1), datetime(2026, 1, 1, 18, 19), ID_REAL, 20000, 973, "Ana", "Débito"],
        ], filas_previas=1)
        with mock.patch.object(upload_repository, "registrar_carga", side_effect=RuntimeError("tabla")), \
             self.assertLogs(self.app.logger, level="INFO") as captura:
            mensaje = self.subir("/upload", contenido)
        texto = _texto(captura)
        self.assertIn("Carga completada", mensaje)  # la carga sigue
        self.assertIn("Carga getnet: archivo='datos.xlsx' usuario='prueba' procesados=1 insertados=1", texto)
        self.assertIn("no se pudo registrar en upload_log", texto)

    def test_carga_rechazada_queda_en_el_log(self):
        contenido = excel([["Otra", "Cosa"], [1, 2]], filas_previas=1)
        with self.assertLogs(self.app.logger, level="WARNING") as captura:
            self.subir("/upload", contenido)
        self.assertIn("Carga /upload rechazada: Faltan columnas requeridas", _texto(captura))

    def test_configuracion_registra_quien_hizo_que(self):
        with self.client.session_transaction() as s:
            s.update(is_admin=True, verificado=int(time.time()))
        admin = dict(USUARIO, is_admin=True)
        with mock.patch.object(mod_config.config_repository, "get_user", return_value=dict(admin, id=2, username="pedro")), \
             mock.patch.object(mod_config.config_repository, "reset_password_by_id"), \
             mock.patch("repositories.usuarios_repository.get_user_by_id", return_value=admin), \
             self.assertLogs("modules.config", level="INFO") as captura:
            self.client.post("/configuracion/usuarios/password",
                             data={"id": "2", "password": "Nueva12345678", "_csrf_token": "tok"})
        texto = _texto(captura)
        self.assertIn("Configuración: 'prueba' — Contraseña actualizada para «pedro».", texto)
        self.assertNotIn("Nueva12345678", texto)


if __name__ == "__main__":
    unittest.main()
