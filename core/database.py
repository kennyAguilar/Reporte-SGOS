"""Conexión a Neon.tech / PostgreSQL.

Abrir una conexión a Neon cuesta mucho más que una consulta (TLS +
autenticación: ~850 ms medidos desde Chile contra ~100 ms de una consulta) y
antes cada función de repositorio abría la suya: un dashboard abría 7. Ahora:

- Dentro de una petición de Flask, todas las funciones comparten UNA conexión.
  `get_connection()` entrega una `_ConexionPrestada`; su `close()` hace
  rollback de lo no confirmado (lo mismo que pasaba al cerrar la conexión) y
  la deja libre para la siguiente función. Al terminar la petición vuelve al
  pool del proceso.
- El pool guarda hasta DB_POOL_MAX conexiones inactivas. Una que estuvo
  inactiva más de `_VERIFICAR_TRAS` segundos se comprueba con SELECT 1 antes
  de entregarla (Neon corta las conexiones ociosas); una con más de
  `_EDAD_MAXIMA` segundos se descarta.
- Si una función pide conexión mientras otra de la misma petición aún usa la
  compartida (anidadas), recibe una conexión propia, como antes.
- Fuera de una petición (arranque, scripts como set_password.py) se devuelve
  una conexión nueva, igual que siempre.

Los repositorios no cambian: siguen con `conn = get_connection()` ...
`finally: conn.close()`.
"""
import logging
import os
import threading
import time

import psycopg2
from flask import g, has_app_context
from psycopg2.extensions import TRANSACTION_STATUS_IDLE
from psycopg2.extras import RealDictCursor

logger = logging.getLogger(__name__)

# Filas por INSERT en execute_values (por defecto 100). Cada lote es un viaje
# de ida y vuelta a Neon (~100 ms): un Excel de 15.000 filas pasaba de 150 a 15.
LOTE_INSERCION = 1000

_VERIFICAR_TRAS = 30  # s inactiva antes de comprobarla con SELECT 1
_EDAD_MAXIMA = 30 * 60  # s de vida máxima de una conexión


def _max_inactivas():
    try:
        return max(0, int(os.getenv("DB_POOL_MAX", "4")))
    except ValueError:
        return 4


_pool = []  # [(conexión, creada, devuelta)] inactivas de este proceso
_pool_lock = threading.Lock()


def _nueva():
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL no está configurada")
    return psycopg2.connect(database_url, cursor_factory=RealDictCursor)


def _cerrar(conn):
    try:
        conn.close()
    except Exception:
        pass


def _viva(conn, devuelta):
    """True si la conexión sirve. Solo consulta a la base si estuvo inactiva un rato."""
    if conn.closed:
        return False
    if time.monotonic() - devuelta < _VERIFICAR_TRAS:
        return True
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.rollback()
        return True
    except Exception:
        logger.info("Conexión del pool descartada: Neon la había cerrado")
        return False


def _tomar():
    """(conexión, creada) del pool o recién abierta."""
    ahora = time.monotonic()
    while True:
        with _pool_lock:
            if not _pool:
                break
            conn, creada, devuelta = _pool.pop()
        if ahora - creada < _EDAD_MAXIMA and _viva(conn, devuelta):
            return conn, creada
        _cerrar(conn)
    return _nueva(), time.monotonic()


def _devolver(conn, creada):
    """Devuelve la conexión al pool si está sana y hay lugar; si no, la cierra."""
    sana = (
        not conn.closed
        and conn.get_transaction_status() == TRANSACTION_STATUS_IDLE
        and time.monotonic() - creada < _EDAD_MAXIMA
    )
    if sana:
        with _pool_lock:
            if len(_pool) < _max_inactivas():
                _pool.append((conn, creada, time.monotonic()))
                return
    _cerrar(conn)


class _Compartida:
    """La conexión de la petición actual (guardada en flask.g)."""

    __slots__ = ("conn", "creada", "en_uso")

    def __init__(self, conn, creada):
        self.conn, self.creada, self.en_uso = conn, creada, False


class _ConexionPrestada:
    """Se comporta como la conexión; `close()` la suelta en vez de cerrarla."""

    def __init__(self, compartida):
        self._compartida = compartida
        self._soltada = False

    def __getattr__(self, nombre):
        return getattr(self._compartida.conn, nombre)

    def close(self):
        if self._soltada:
            return
        self._soltada = True
        compartida = self._compartida
        compartida.en_uso = False
        if not compartida.conn.closed:
            try:
                compartida.conn.rollback()  # lo no confirmado se descarta, como al cerrar
            except Exception:
                _cerrar(compartida.conn)


def get_connection():
    """Devuelve una conexión a PostgreSQL usando DATABASE_URL."""
    if not has_app_context():
        return _nueva()

    compartida = g.get("_sgos_db")
    if compartida is not None and compartida.conn.closed:
        g.pop("_sgos_db")
        compartida = None
    if compartida is None:
        compartida = _Compartida(*_tomar())
        g._sgos_db = compartida
    elif compartida.en_uso:
        return _nueva()  # llamada anidada: conexión propia, como antes
    compartida.en_uso = True
    return _ConexionPrestada(compartida)


def liberar_conexion(error=None):
    """teardown_appcontext: devuelve al pool la conexión de la petición."""
    compartida = g.pop("_sgos_db", None) if has_app_context() else None
    if compartida is None:
        return
    if compartida.en_uso:  # alguien no llamó a close(): no se reutiliza
        _cerrar(compartida.conn)
        return
    _devolver(compartida.conn, compartida.creada)


def init_database(app):
    app.teardown_appcontext(liberar_conexion)
