"""Helpers para limpiar y transformar las filas del Excel Getnet.

La idea de este módulo es separar TODA la lógica de "limpieza de datos" del
resto de la aplicación. Así el blueprint de carga (modules/upload.py) queda
simple y estas funciones se pueden probar una por una.

Reglas de negocio (acordadas con el usuario):
- La jornada se toma de la columna "Jornada" del Excel (ya viene lista).
- La fecha (con hora) se guarda como TIMESTAMP para análisis por hora.
- El id_unico evita duplicados y debe ser ESTABLE: si se sube el mismo Excel
  otra vez, debe generar exactamente el mismo id_unico.
"""
import numbers
from datetime import date, datetime, timedelta

import pandas as pd

# Excel guarda los números con 15 dígitos significativos exactos. Un número
# más grande (como los ID de tarjeta de 21 dígitos) pierde los últimos dígitos
# AL GUARDARSE en el propio Excel, antes de llegar a SGOS: no hay forma de
# recuperarlos, solo de rechazarlos.
LIMITE_NUMERO_EXACTO_EXCEL = 10**15


def es_vacio(valor):
    """True si la celda está vacía.

    Cubre todo lo que pandas usa como "vacío": None, NaN, NaT (fecha vacía en
    una columna de fechas) y pd.NA, además de un texto en blanco. Antes NaT no
    se reconocía: pasaba como una fecha válida y rompía la carga completa al
    insertar en la base.
    """
    if valor is None:
        return True
    if isinstance(valor, str):
        return not valor.strip()
    try:
        return bool(pd.isna(valor))
    except (TypeError, ValueError):  # listas u objetos raros: no es una celda vacía
        return False


def numero_sin_precision(valor):
    """True si `valor` es un NÚMERO demasiado grande para que Excel lo guarde exacto.

    Es lo que ocurre cuando una columna de ID que viene como texto se convierte
    a número: Excel conserva 15 dígitos y "inventa" el resto. El resultado
    parece un ID real (ej: 301520020100798342607 -> 301520020100798283776), por
    eso hay que rechazarlo y no convertirlo a texto.
    """
    if isinstance(valor, bool) or not isinstance(valor, numbers.Real) or es_vacio(valor):
        return False
    return abs(valor) >= LIMITE_NUMERO_EXACTO_EXCEL


def limpiar_texto(valor):
    """Convierte cualquier valor a texto sin espacios sobrantes.

    Una celda vacía se devuelve como cadena vacía ("").
    """
    if es_vacio(valor):
        return ""
    return str(valor).strip()


def limpiar_id_cliente(valor):
    """Limpia el Id Cliente.

    En el Excel viene con una comilla simple inicial (ej: '301720020100077042767)
    porque Excel la usa para forzar que el número se trate como texto.
    Quitamos esa comilla inicial y los espacios.

    Ver `_texto_id_grande`: si el Id Cliente llegó como número grande, Excel
    ya perdió dígitos y la fila se rechaza antes que guardar un ID corrupto.
    """
    return _texto_id_grande(valor, "Id Cliente")


def _texto_id_grande(valor, campo):
    """Convierte un ID de tarjeta/jugador a texto sin arriesgar pérdida de dígitos.

    Estos ID tienen ~21 dígitos y solo llegan exactos si el Excel trae la
    columna como TEXTO. Si llega como número de más de 15 dígitos
    (`numero_sin_precision`), los últimos dígitos ya son inventados y
    seguir adelante guardaría un ID falso para siempre. Por eso esta función
    RECHAZA el valor (ValueError) en vez de "limpiarlo". Las cargas además
    rechazan el archivo completo antes de llegar aquí (modules/upload.py,
    `_rechazar_ids_numericos`); esto es la segunda barrera.

    Un número pequeño (<= 15 dígitos) sí es exacto y se acepta sin el ".0".
    """
    if es_vacio(valor):
        return ""
    if numero_sin_precision(valor):
        raise ValueError(
            f"{campo} llegó como número y Excel perdió dígitos ({valor!r}); "
            "el Excel debe traer esta columna como texto."
        )
    if isinstance(valor, numbers.Integral) and not isinstance(valor, bool):
        return str(int(valor))
    if isinstance(valor, float):
        if not valor.is_integer():
            raise ValueError(f"{campo} no es un número entero: {valor!r}")
        return str(int(valor))
    texto = str(valor).strip()
    if texto.startswith("'"):
        texto = texto[1:]
    texto = texto.strip()
    if "e+" in texto.lower() or "e-" in texto.lower():
        raise ValueError(f"{campo} vino en notación científica: {texto!r}")
    return texto


def limpiar_monto(valor):
    """Convierte el Monto a entero.

    En este Excel el Monto ya viene como número entero (ej: 20000), pero
    limpiamos de forma defensiva por si en otro archivo llega como texto con
    símbolo "$" o puntos de miles (ej: "$20.000").
    """
    if es_vacio(valor):
        raise ValueError("Monto vacío")

    # Si ya es un número, lo pasamos directo a entero.
    if isinstance(valor, (int, float)):
        return int(round(float(valor)))

    # Si es texto, quitamos todo lo que no sea dígito o signo menos.
    texto = str(valor).strip()
    limpio = "".join(c for c in texto if c.isdigit() or c == "-")
    if not limpio or limpio == "-":
        raise ValueError(f"Monto inválido: {valor!r}")
    return int(limpio)


def normalizar_voucher(valor):
    """Devuelve el Voucher como texto estable.

    Llega como número entero (ej: 973). Lo pasamos a texto sin la parte
    decimal que a veces agrega pandas (973.0 -> "973").
    """
    if es_vacio(valor):
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, int):
        return str(valor)
    return str(valor).strip()


def normalizar_jornada(valor):
    """Convierte la columna Jornada a un objeto date (para guardar como DATE).

    Acepta date/datetime de pandas o texto ISO (2026-01-01).
    """
    if es_vacio(valor):
        raise ValueError("Jornada vacía")
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    # Texto: dejamos que pandas lo interprete (la jornada viene en formato ISO).
    convertido = pd.to_datetime(valor, errors="coerce")
    if pd.isna(convertido):
        raise ValueError(f"Jornada inválida: {valor!r}")
    return convertido.date()


def parsear_fecha(valor):
    """Convierte la columna Fecha (con hora) a datetime para guardar TIMESTAMP.

    El formato del Excel es día-mes-año hora:minuto (ej: 01-01-2026 18:19),
    por eso usamos dayfirst=True.
    """
    if es_vacio(valor):
        raise ValueError("Fecha vacía")
    if isinstance(valor, datetime):
        return valor
    convertido = pd.to_datetime(valor, dayfirst=True, errors="coerce")
    if pd.isna(convertido):
        raise ValueError(f"Fecha inválida: {valor!r}")
    return convertido.to_pydatetime()


def construir_id_unico(jornada, fecha, id_cliente, monto, voucher):
    """Crea un identificador único y estable para evitar duplicados.

    Incluimos la HORA (columna Fecha) porque el voucher se repite entre las
    distintas máquinas Getnet: dos operaciones reales pueden tener el mismo
    jornada + id_cliente + monto + voucher y solo se distinguen por la hora.

    Combinación: jornada (YYYY-MM-DD) + fecha-hora (ISO) + Id Cliente + Monto + Voucher.
    Ejemplo: 2026-01-01_2026-01-01T18:19:00_301720020100077042767_20000_973

    Es estable: al subir el mismo Excel otra vez, la misma fila genera el mismo
    id_unico (la hora no cambia), por lo que se detecta como duplicado.
    """
    jornada_iso = jornada.isoformat()          # date  -> "2026-01-01"
    fecha_iso = fecha.strftime("%Y-%m-%dT%H:%M:%S")  # datetime -> "2026-01-01T18:19:00"
    return f"{jornada_iso}_{fecha_iso}_{id_cliente}_{monto}_{voucher}"


# ---------------------------------------------------------------------------
# Helpers específicos del Excel de Premios
# ---------------------------------------------------------------------------
# El Excel de Premios es distinto al de Getnet:
#   - La columna "Fecha" trae fecha Y hora reales del registro.
#   - NO trae una columna "Jornada" lista: hay que CALCULARLA desde la hora.
#   - El identificador único preferido es la columna "ID Mensaje".


def normalizar_maquina(valor):
    """Devuelve la Máquina como texto limpio (sin perder datos).

    Puede llegar como número (ej: 12.0) o como texto. La dejamos como texto
    sin la parte decimal que a veces agrega pandas (12.0 -> "12"). Una celda
    vacía se devuelve como cadena vacía.
    """
    if es_vacio(valor):
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, int):
        return str(valor)
    return str(valor).strip()


def limpiar_id_mensaje(valor):
    """Limpia el "ID Mensaje" para usarlo como id_unico.

    - Lo convertimos a texto.
    - Quitamos espacios sobrantes.
    - Quitamos la comilla simple inicial que Excel agrega para forzar texto
      (ej: '123456 -> 123456).
    - Quitamos el ".0" que agrega pandas: si la columna tiene UNA celda vacía,
      pandas la lee entera como decimal y todos los ID salen "123456.0". Sin
      esto, el mismo registro generaba "123456" en un archivo y "123456.0" en
      otro, y se insertaba dos veces.

    Si viene vacío, devolvemos "" (el llamador decidirá la clave alternativa).
    """
    if es_vacio(valor):
        return ""
    if numero_sin_precision(valor):
        raise ValueError(
            f"ID Mensaje llegó como número y Excel perdió dígitos ({valor!r})."
        )
    if isinstance(valor, numbers.Integral) and not isinstance(valor, bool):
        return str(int(valor))
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    texto = limpiar_texto(valor)
    if texto.startswith("'"):
        texto = texto[1:]
    texto = texto.strip()
    if texto.endswith(".0") and texto[:-2].isdigit():
        texto = texto[:-2]
    return texto


def calcular_jornada_premios(fecha):
    """Calcula la jornada operativa a partir de la Fecha (con hora) del registro.

    Regla de negocio (FUNCTIONAL_RULES.md §3.2): la jornada va de las 10:00 a
    las 08:00 del día siguiente; de 08:00 a 09:59 el casino está cerrado.
      - Hora entre 09:00 y 23:59 -> la jornada es el MISMO día de la fecha.
      - Hora entre 00:00 y 08:59 -> la jornada es el día ANTERIOR.

    Por qué las 09 h son del mismo día: en invierno el sistema registra la
    hora del resto de Chile, una menos que Punta Arenas, así que un registro
    de las 09:30 ocurrió a las 10:30 locales, con la jornada ya abierta.

    Ejemplos:
      01/01/2026 10:30 -> 01/01/2026
      01/01/2026 23:45 -> 01/01/2026
      02/01/2026 00:30 -> 01/01/2026
      02/01/2026 07:59 -> 01/01/2026
      02/01/2026 09:00 -> 02/01/2026
      02/01/2026 10:00 -> 02/01/2026

    Devuelve un objeto date (para guardar como DATE en la base).
    """
    if es_vacio(fecha):  # NaT también es un datetime: revisarlo antes
        raise ValueError("Fecha vacía")
    if not isinstance(fecha, datetime):
        raise ValueError("La fecha para calcular la jornada debe incluir la hora")
    if fecha.hour >= 9:
        return fecha.date()
    # 00:00 a 08:59 -> pertenece a la jornada del día anterior.
    return (fecha - timedelta(days=1)).date()


def construir_id_unico_premios(
    id_mensaje, fecha, jornada, maquina, cliente, transferencia_final, tipo_de_pago
):
    """Crea un id_unico ESTABLE para evitar registros de Premios duplicados.

    Preferimos la columna "ID Mensaje" (ya limpia), que identifica el registro.
    Si "ID Mensaje" viene vacío, construimos una clave combinando los datos del
    registro. Normalizamos las fechas a formato ISO (YYYY-MM-DD) para que el
    id_unico no cambie por diferencias de formato visual.

    Es estable: al subir el mismo Excel otra vez, la misma fila genera el mismo
    id_unico y se detecta como duplicado.
    """
    base = limpiar_id_mensaje(id_mensaje)
    if base:
        return base

    # Fallback: combinación normalizada de los campos del registro.
    fecha_iso = (fecha.date() if isinstance(fecha, datetime) else fecha).isoformat()
    jornada_iso = jornada.isoformat()
    return (
        f"{fecha_iso}_{jornada_iso}_{maquina}_{cliente}_"
        f"{transferencia_final}_{tipo_de_pago}"
    )


# ---------------------------------------------------------------------------
# Helpers específicos del Excel de COMPS
# ---------------------------------------------------------------------------
# El Excel de COMPS (hoja "RrtIformeGeneral") trae:
#   - "Fecha Real" con fecha Y hora reales del consumo (se guarda TIMESTAMP).
#   - NO trae una jornada confiable: se RECALCULA desde la hora con la misma
#     regla que Premios (10:00 a 08:00) -> reutilizamos
#     calcular_jornada_premios.
#   - El identificador único preferido es "Consumo Id".


def limpiar_consumo_id(valor):
    """Limpia el "Consumo Id" para usarlo como base del id_unico.

    - Lo convierte a texto y quita espacios.
    - Quita la comilla simple inicial que Excel agrega para forzar texto.
    - Quita la parte decimal innecesaria que a veces agrega pandas
      (229810.0 -> "229810").

    Si viene vacío, devuelve "" (el llamador usará la clave alternativa).
    """
    if es_vacio(valor):
        return ""
    # Si es un número entero "disfrazado" de float, quitamos el .0.
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, int):
        return str(valor)
    texto = str(valor).strip()
    if texto.startswith("'"):
        texto = texto[1:]
    texto = texto.strip()
    # Caso "229810.0" llegado como texto: quitamos el .0 final.
    if texto.endswith(".0") and texto[:-2].isdigit():
        texto = texto[:-2]
    return texto


def limpiar_usuario_id(valor):
    """Devuelve el "Usuario Id" como texto sin espacios.

    Puede llegar como número (ej: 45.0) o texto. Lo dejamos como texto sin la
    parte decimal (45.0 -> "45") y sin espacios internos. Una celda vacía
    devuelve cadena vacía.
    """
    if es_vacio(valor):
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, int):
        return str(valor)
    texto = str(valor).strip()
    if texto.startswith("'"):
        texto = texto[1:]
    # Sin espacios (ni internos): "12 34" -> "1234".
    return "".join(texto.split())


def limpiar_micros(valor):
    """Convierte la columna "Micros" a entero.

    Acepta número (45.0 -> 45) o texto con puntos de miles. Lanza ValueError
    si está vacío o no se puede convertir, para reportarlo por fila.
    """
    if es_vacio(valor):
        raise ValueError("Micros vacío")
    if isinstance(valor, (int, float)):
        return int(round(float(valor)))
    texto = str(valor).strip()
    limpio = "".join(c for c in texto if c.isdigit() or c == "-")
    if not limpio or limpio == "-":
        raise ValueError(f"Micros inválido: {valor!r}")
    return int(limpio)


# ---------------------------------------------------------------------------
# Helpers específicos del Excel de Coin In (MDA y MDJ)
# ---------------------------------------------------------------------------
# El reporte de Coin In ya viene AGREGADO: una fila por jugador y por
# "Gaming Date". Por eso:
#   - "Gaming Date" es directamente la jornada (no hay que recalcularla).
#   - Los montos pueden venir con formato "$1.652.845".
#   - No hay un identificador de fila; el id_unico se arma con la clave
#     natural del reporte: sistema + jornada + Player ID.


def limpiar_entero_opcional(valor):
    """Convierte a entero un valor que puede venir vacío o con formato de moneda.

    Acepta números (1652845.0 -> 1652845) y textos tipo "$1.652.845" o
    "-142.500". Una celda vacía devuelve 0, porque en este reporte un valor
    ausente significa "sin actividad" y no un error de la fila.
    """
    if es_vacio(valor):
        return 0
    if isinstance(valor, (int, float)):
        return int(round(float(valor)))
    texto = str(valor).strip()
    negativo = texto.startswith("-") or (texto.startswith("(") and texto.endswith(")"))
    limpio = "".join(c for c in texto if c.isdigit())
    if not limpio:
        return 0
    numero = int(limpio)
    return -numero if negativo else numero


def limpiar_player_id(valor):
    """Devuelve el "Player ID" como texto sin arriesgar pérdida de dígitos.

    Ver `_texto_id_grande`: si llega como float (Excel lo entregó como
    número) se rechaza en vez de guardarlo truncado.
    """
    return _texto_id_grande(valor, "Player ID")


def construir_id_unico_coinin(sistema, jornada, player_id):
    """Crea el id_unico de Coin In con la clave natural del reporte.

    El Excel trae una sola fila por jugador y Gaming Date, así que
    sistema + jornada + Player ID identifica el registro sin ambigüedad y es
    estable: volver a subir el mismo archivo genera el mismo id_unico y las
    filas se detectan como duplicadas.
    """
    return f"{sistema}_{jornada.isoformat()}_{player_id}"



def construir_id_unico_comps(
    consumo_id, fecha_real, cliente_id, descripcion_prod, micros, usuario_id
):
    """Crea un id_unico ESTABLE para evitar comps duplicados.

    Preferimos "Consumo Id" (ya limpio). Si viene vacío, construimos una clave
    combinando los datos del registro, normalizando la fecha a ISO para que el
    id_unico no cambie por diferencias de formato visual.

    Es estable: al subir el mismo Excel otra vez, la misma fila genera el mismo
    id_unico y se detecta como duplicado.
    """
    base = limpiar_consumo_id(consumo_id)
    if base:
        return base

    # Fallback: fecha_real normalizada + datos identificadores del registro.
    fecha_iso = (
        fecha_real.strftime("%Y-%m-%dT%H:%M:%S")
        if isinstance(fecha_real, datetime)
        else str(fecha_real)
    )
    return f"{fecha_iso}_{cliente_id}_{descripcion_prod}_{micros}_{usuario_id}"


# ---------------------------------------------------------------------------
# Helpers específicos del Excel de Mesas (juegos de mesa / "Traking SGOS")
# ---------------------------------------------------------------------------
# El Excel de Mesas trae una fila POR SESIÓN de un cliente en una mesa (no
# viene agregado por jugador y día como Coin In). Cada sesión aporta PUNTOS
# OBTENIDOS, que el negocio convierte a un "seudo Coin In" multiplicando por
# 1000, para poder comparar el juego de mesas con el Coin In de MDA/MDJ.


def limpiar_id_sesion(valor):
    """Devuelve ID_SESION como texto limpio (sin la parte decimal de pandas)."""
    if es_vacio(valor):
        return ""
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    if isinstance(valor, int):
        return str(valor)
    return str(valor).strip()


def normalizar_fecha_operacion(valor):
    """Convierte FECHA_OPERACION (solo fecha, sin hora, dd-mm-aaaa) a date."""
    if es_vacio(valor):
        raise ValueError("Fecha de operación vacía")
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    convertido = pd.to_datetime(valor, dayfirst=True, errors="coerce")
    if pd.isna(convertido):
        raise ValueError(f"Fecha de operación inválida: {valor!r}")
    return convertido.date()


def limpiar_puntos_obtenidos(valor):
    """Convierte PUNTOS_OBTENIDOS a entero (base del seudo Coin In).

    Vacío significa "sesión sin métricas de juego capturadas" (también vienen
    vacíos HORA_ENTRADA/HANDLE/etc. en esas filas), no un error de la fila:
    se guarda como 0, igual que `limpiar_entero_opcional` en Coin In.
    """
    if es_vacio(valor):
        return 0
    if isinstance(valor, (int, float)):
        return int(round(float(valor)))
    texto = str(valor).strip()
    limpio = "".join(c for c in texto if c.isdigit() or c == "-")
    if not limpio or limpio == "-":
        return 0
    return int(limpio)


def construir_id_unico_mesas(
    id_sesion, fecha_operacion, id_cliente, mesa, juego, puntos_obtenidos
):
    """Crea un id_unico ESTABLE para evitar sesiones de Mesas duplicadas.

    Preferimos ID_SESION (único por sesión en el sistema de mesas). Si viene
    vacío, combinamos los datos de la fila normalizando la fecha a ISO.

    Es estable: al subir el mismo Excel otra vez, la misma fila genera el
    mismo id_unico y se detecta como duplicado.
    """
    base = limpiar_id_sesion(id_sesion)
    if base:
        return base
    fecha_iso = fecha_operacion.isoformat()
    return f"{fecha_iso}_{id_cliente}_{mesa}_{juego}_{puntos_obtenidos}"
