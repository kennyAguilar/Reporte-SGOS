"""Generación de archivos Excel (.xlsx) para "Exportar a Excel".

Usa openpyxl en modo `write_only` (escribe fila a fila sin armar la hoja
completa en memoria). Medido: ~25.000 filas en ~6 s; por eso la exportación
tiene un máximo de filas (modules/exportar.py).

Los textos se escriben como texto: los IDs de 21 dígitos (Id Cliente, Player
ID) no pierden dígitos al abrir el archivo en Excel.
"""
import io
from datetime import date, datetime

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Font

FORMATO_FECHA = "dd-mm-yyyy"
FORMATO_FECHA_HORA = "dd-mm-yyyy hh:mm"
FORMATO_MILES = "#,##0"


def _celda(hoja, valor):
    """Valor con el formato de visualización de SGOS (fechas dd-mm-aaaa, miles)."""
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        celda = WriteOnlyCell(hoja, value=valor)
        celda.number_format = FORMATO_MILES
        return celda
    if isinstance(valor, datetime):
        celda = WriteOnlyCell(hoja, value=valor)
        celda.number_format = FORMATO_FECHA_HORA
        return celda
    if isinstance(valor, date):
        celda = WriteOnlyCell(hoja, value=valor)
        celda.number_format = FORMATO_FECHA
        return celda
    return valor


def generar_xlsx(titulo_hoja, encabezados, filas):
    """Devuelve un BytesIO con el .xlsx: encabezado en negrita y luego las filas."""
    libro = Workbook(write_only=True)
    hoja = libro.create_sheet(titulo_hoja[:31])  # Excel limita el nombre a 31
    hoja.freeze_panes = "A2"
    negrita = Font(bold=True)
    fila_encabezado = []
    for texto in encabezados:
        celda = WriteOnlyCell(hoja, value=texto)
        celda.font = negrita
        fila_encabezado.append(celda)
    hoja.append(fila_encabezado)
    for fila in filas:
        hoja.append([_celda(hoja, v) for v in fila])
    salida = io.BytesIO()
    libro.save(salida)
    salida.seek(0)
    return salida
