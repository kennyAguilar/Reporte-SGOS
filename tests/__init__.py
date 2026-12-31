"""Pruebas de SGOS. Ejecutar desde la raíz del proyecto:

    .\\.venv\\Scripts\\python.exe -m unittest discover -s tests -t . -v

No tocan la base de datos real (ver tests/test_upload.py).
"""
import os

# Sin líneas de log en la salida de las pruebas. Las que verifican el
# logging usan assertLogs, que captura los mensajes igual.
os.environ.setdefault("LOG_LEVEL", "CRITICAL")
