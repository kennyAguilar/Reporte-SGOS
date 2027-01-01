# Bitácora de desarrollo — SGOS

> Este documento explica el proyecto **en lenguaje sencillo**, paso a paso, para
> ir entendiendo *qué se construyó, cómo funciona y por qué se tomó cada decisión*.
> Está pensado como un diario de aprendizaje: se va ampliando a medida que avanza
> el proyecto.

Para detalles más técnicos ver también:
[README.md](README.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [DESIGN.md](DESIGN.md) · [FUNCTIONAL_RULES.md](FUNCTIONAL_RULES.md)

---

## 1. ¿Qué es este proyecto?

**SGOS** es una aplicación web interna para procesar reportes de operaciones de
slots (máquinas de juego) que llegan en archivos **Excel**, guardarlos en una base
de datos y mostrar resúmenes (KPIs) en un panel.

El flujo general es:

```
Archivo Excel  →  Leer y limpiar  →  Guardar en PostgreSQL  →  Mostrar KPIs en el Home
```

Módulos de datos: **Getnet**, **Premios**, **Comps**, **Coin In MDA** y
**Coin In MDJ** (Mesas), todos con su carga de Excel. Sobre ellos se
construyen las vistas combinadas: **Asistentes**, **Coin In Cero** y
**Análisis general**. Todos siguen el mismo patrón (carga → repositorio →
dashboard).

---

## 2. Cómo está organizado el código

El proyecto separa responsabilidades en carpetas. Cada una hace *una sola cosa*:

| Carpeta | Para qué sirve | Ejemplo |
|---|---|---|
| `core/` | Utilidades compartidas | conexión a BD, formato, parseo de datos |
| `modules/` | Rutas web (lo que ve el navegador) | `/login`, `/`, `/upload` |
| `repositories/` | Consultas SQL de cada tabla | insertar y leer de `getnet` |
| `templates/` | HTML (las páginas) | `home.html`, `upload.html` |
| `static/` | CSS y JavaScript | estilos, filtros |

**Idea clave:** las rutas web (`modules/`) *no* escriben SQL directamente. Le piden
los datos a `repositories/`. Así, si cambia la base de datos, solo se toca un lugar.

```
Navegador  →  modules/ (ruta)  →  repositories/ (SQL)  →  PostgreSQL
                    ↓
              templates/ (HTML)
```

---

## 3. Cómo arrancar el proyecto

> Importante: el `python` del sistema NO sirve aquí (es de otro programa). Hay que
> usar **siempre** el del entorno virtual `.venv`.

```powershell
.\.venv\Scripts\python.exe app.py
```

Luego abrir <http://127.0.0.1:5000>, iniciar sesión y usar la app.

Por defecto escucha en `0.0.0.0` (accesible desde otros equipos de la red) y,
por eso, **sin** el depurador interactivo de Werkzeug (permitiría ejecutar
código Python desde el navegador). Para tenerlo, escucha solo en tu equipo:
`$env:HOST = "127.0.0.1"` antes de arrancar (ver [§14](#14-seguridad-)).

---

## 4. Módulo Getnet — Carga de Excel ✅ (terminado)

Es el primer módulo completo. Permite subir el Excel mensual de Getnet, limpiar los
datos y guardarlos sin duplicar.

### 4.1 ¿Qué hace, paso a paso?

1. El usuario entra a **`/upload`** y selecciona el archivo Excel.
2. La app **lee** la hoja `Sheet1` (el encabezado real está en la fila 2).
3. **Valida** que estén las columnas necesarias.
4. **Limpia y transforma** cada fila (ver punto 4.3).
5. **Inserta** en la tabla `getnet`, evitando duplicados.
6. **Registra** la carga en la tabla `upload_log`.
7. Muestra un **resumen**: cuántas filas se procesaron, insertaron y omitieron.

### 4.2 La tabla `getnet`

| Columna | Tipo | Qué guarda |
|---|---|---|
| `id` | serial | identificador interno (automático) |
| `id_unico` | text (UNIQUE) | clave para evitar duplicados (ver 4.4) |
| `jornada` | date | día de operación (viene listo del Excel) |
| `fecha` | timestamp | fecha **y hora** de la operación |
| `monto` | integer | monto de la transacción |
| `slot_attendant` | text | persona que atendió |
| `forma_pago` | text | Débito / Crédito |
| `created_at` | timestamp | cuándo se cargó (automático) |

> Guardamos la **hora** dentro de `fecha` porque más adelante se necesita calcular
> *operaciones por hora en promedio*.

### 4.3 Limpieza de los datos (`core/sgos_parse.py`)

El Excel viene "sucio" y hay que normalizarlo. Algunos ejemplos reales:

- **Id Cliente** viene con una comilla al inicio (`'301720...`) → se la quitamos.
- **Fecha** viene como `01-01-2026 18:19` (día-mes-año) → la convertimos a fecha real
  indicando que el día va primero (`dayfirst=True`).
- **Jornada** ya viene lista como `2026-01-01` → solo la pasamos a tipo fecha.
- **Monto** y **Voucher** se normalizan a número/texto limpio.

Cada función está comentada en el archivo para que se entienda qué hace.

#### Los ID de 21 dígitos deben venir como texto

El Excel descargado trae el Id Cliente (y en las otras cargas, Cliente Id,
Player ID e ID_CLIENTE) **como texto**, y así se guarda exacto:
`301520020100798342607`. Si alguien convierte esa columna a **número**, Excel
solo conserva 15 dígitos e inventa el resto: el mismo ID queda como
`301520020100798283776`. **No termina en ceros ni se ve raro**, así que nadie
lo notaría mirando la base, y cambiar el formato a texto después no recupera
los dígitos.

Por eso, desde el 31-12-2026, si una columna de ID trae un número de más de 15
dígitos (`numero_sin_precision` en `sgos_parse.py`), **la carga se rechaza
completa** (`_rechazar_ids_numericos` en `modules/upload.py`) con un mensaje
que indica las filas y pide volver a descargar el Excel original. No se
cargan "las filas buenas" para no dejar el mes a medias. Antes, el converter
pasaba ese número a texto y se guardaba un ID falso sin ningún aviso.

#### Celdas vacías

`es_vacio()` reconoce como vacío todo lo que usa pandas: `None`, `NaN`, `NaT`
(fecha vacía en una columna de fechas), `pd.NA` y el texto en blanco. Antes una
**fecha vacía** (`NaT`) pasaba como fecha válida, llegaba a la base y hacía
fallar **toda** la carga; ahora esa fila se informa como error ("N fila(s)
con error fueron omitidas") y el resto se guarda.

### 4.4 El problema de los duplicados (la decisión más importante)

**El problema:** con más de 10 terminales Getnet, el número de **voucher se repite
entre máquinas**. O sea, dos operaciones distintas pueden tener el mismo voucher.
Por eso el voucher *solo* no sirve como clave única.

**La solución:** creamos una clave compuesta llamada `id_unico` que junta varios
datos. La versión final incluye **la hora**:

```
id_unico = jornada + fecha(con hora) + id_cliente + monto + voucher
```

Ejemplo real:

```
2026-01-01_2026-01-01T18:19:00_301720020100077042767_20000_973
```

**¿Por qué incluir la hora?** Sin la hora, el archivo de enero perdía **3
operaciones reales** que compartían `jornada + id_cliente + monto + voucher` y solo
se diferenciaban por el horario (por ejemplo, 22:21 vs 22:30). Al agregar la hora:

- Operaciones reales distintas → distinta hora → **se conservan ambas**. ✅
- Subir el **mismo** archivo otra vez → misma hora → **misma clave** → se detecta
  como duplicado y no se repite. ✅

### 4.5 Cómo se evitan los duplicados en la base de datos

Al insertar usamos esta instrucción de PostgreSQL:

```sql
INSERT INTO getnet (...) VALUES (...)
ON CONFLICT (id_unico) DO NOTHING
```

`ON CONFLICT (id_unico) DO NOTHING` significa: *"si ya existe una fila con ese
`id_unico`, no hagas nada (ignórala)"*. Así, si subes el mismo mes dos veces, los
registros repetidos simplemente se saltan.

Además, para que sea **rápido**, no insertamos fila por fila (eso eran miles de
viajes a la base de datos). Usamos `execute_values`, que manda las filas en lotes
de 1000 por viaje (`LOTE_INSERCION`, ver §17.3). Resultado: ~4 segundos para 2676 filas.

### 4.6 ¿Qué pasa si subo el mismo mes otra vez?

No se duplica nada: todas las filas se detectan como repetidas y el resumen dirá
algo como *"2676 procesados, 0 insertados, 2676 duplicados"*. Si el archivo trae
operaciones **nuevas**, solo esas se agregan.

### 4.7 Cómo probarlo

1. Arrancar la app (ver punto 3).
2. Iniciar sesión → en el Home, botón **Cargar Excel**.
3. Subir el Excel → aparece el resumen de la carga.
4. El Home muestra los KPIs de Getnet (la jornada se ve en formato `dd/mm/aaaa`).

**Pruebas automáticas** (no tocan la base real; ver [tests/](tests/)):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

- `tests/test_sgos_parse.py`: cada función de limpieza (IDs, montos, fechas,
  jornada 10:00→08:00, id_unico de cada módulo).
- `tests/test_upload.py`: arma Excel en memoria, los sube a las 5 cargas con
  el test client de Flask y revisa qué filas llegarían a la base (los
  repositorios se reemplazan por dobles y la conexión real queda bloqueada).

---

## 5. Decisiones importantes del módulo de carga

| Decisión | Por qué |
|---|---|
| Usar la columna `Jornada` del Excel tal cual | Ya viene lista; evita cálculos y es más rápido. |
| Guardar `fecha` con hora | Se necesitará para "operaciones por hora promedio". |
| Incluir la hora en `id_unico` | El voucher se repite entre máquinas; sin la hora se perdían operaciones reales. |
| `ON CONFLICT DO NOTHING` | Evita duplicados al re-subir un archivo. |
| Inserción por lotes (`execute_values`) | Mucho más rápido que fila por fila. |

---

## 6. Glosario

| Término | Significado |
|---|---|
| **Jornada** | Día de operación del casino (puede no coincidir con la fecha calendario; ej.: una operación de las 03:00 puede pertenecer a la jornada del día anterior). |
| **Voucher** | Número de comprobante de la terminal Getnet. Se repite entre máquinas. |
| **Slot Attendant** | Persona que atiende la operación. |
| **Dedup** | "Deduplicar": evitar registros repetidos. |
| **id_unico** | Clave compuesta que identifica de forma única cada operación. |
| **ON CONFLICT** | Instrucción SQL para decidir qué hacer cuando un registro ya existe. |
| **KPI** | Indicador clave (ej.: total de operaciones, monto total). |

---

## 7. Dashboard de Getnet ✅ (terminado)

Una vez que los datos están en la base de datos, el módulo **Getnet** ofrece cuatro
vistas accesibles desde un sub-menú (`templates/getnet/_submenu.html`):

| Vista | Ruta | Qué muestra |
|---|---|---|
| Dashboard | `/getnet` | KPIs (con Δ vs mes anterior) + gráficos + mapa de calor |
| Histórico | `/getnet/historico` | Resumen mensual (con Δ) y detalle por hora |
| Record Asistentes | `/getnet/record-asistentes` | Lo operativo por persona: podio de records y conteos |
| Rendimiento | `/getnet/rendimiento` | Evaluación por persona: promedio por jornada, índice vs equipo |

### 7.1 KPIs del Dashboard

Cuatro tarjetas en la parte superior, calculadas por `get_kpis_dashboard()` y
respetuosas de los filtros activos:

| Tarjeta | Qué muestra |
|---|---|
| **Operaciones** | Total de operaciones · días contados · promedio por día |
| **Monto total** | Suma acumulada · ticket promedio por operación |
| **Hora pico** | Franja horaria con más operaciones · promedio de ops en esa hora |
| **Débito / Crédito** | Donut (arandela) con % por `forma_pago`; leyenda debajo; tooltip muestra ops y monto |

### 7.2 Gráficos (Chart.js)

Cuatro gráficos construidos con **Chart.js**:

| Gráfico | Tipo | Qué muestra |
|---|---|---|
| Operaciones por Mes | Barras (oro) | Conteo de operaciones por mes |
| Montos por Mes | Área (verde) | Suma de montos por mes |
| Operaciones por Hora (promedio) | Barras (azul) | Promedio de operaciones por franja horaria |
| Montos por Hora (promedio) | Área (naranja) | Promedio de montos por franja horaria |
| Débito / Crédito | Donut / arandela | % de operaciones por forma de pago; tooltip con monto |

Los gráficos se dibujan con `responsive: true` y `maintainAspectRatio: false` para
que llenen el ancho del contenedor. Los datos llegan embebidos en el HTML como JSON
dentro de un `<script id="getnet-data" type="application/json">`.

#### Bug corregido: crecimiento vertical infinito de los gráficos

**Síntoma:** la barra de scroll de la página se iba alargando con cada carga,
porque los gráficos crecían verticalmente sin límite.

**Causa:** `responsive: true` + `maintainAspectRatio: false` requieren que el
`<canvas>` esté dentro de un contenedor con altura fija. Sin ese contenedor, en
cada redibujo el canvas aumentaba un poco, empujaba al padre, que a su vez hacía
crecer al canvas → bucle infinito.

**Solución aplicada:**

1. Cada `<canvas>` se envuelve en `<div class="chart-box">`.
2. `.chart-box` tiene `position: relative; height: 260px;` — altura fija que rompe
   el bucle.
3. El canvas dentro del box usa `position: absolute; inset: 0;` para ocupar todo
   el contenedor.
4. Antes de crear cada gráfico se destruye la instancia anterior con
   `Chart.getChart(el)?.destroy()`, por si el script se ejecuta más de una vez
   sobre el mismo canvas (defensa extra).

### 7.3 Mapa de calor

Tabla Día de la semana × Hora (jornada 10:00 → 08:00). Cada celda muestra el
promedio de operaciones para esa franja. El color de fondo varía en intensidad
(oro translúcido) proporcional al valor máximo de la tabla: las franjas más activas
se ven más oscuras.

### 7.4 Filtros

El dashboard tiene un panel lateral con filtros de **Año** y **Mes**. Al aplicar,
todos los gráficos, KPIs y el mapa de calor se recalculan con el rango seleccionado.
Los filtros se leen y validan en [core/filtros.py](core/filtros.py) (ver §16.2).

---

## 8. Decisiones importantes (resumen actualizado)

| Decisión | Por qué |
|---|---|
| Usar la columna `Jornada` del Excel tal cual | Ya viene lista; evita cálculos y es más rápido. |
| Guardar `fecha` con hora | Se necesita para "operaciones por hora promedio". |
| Incluir la hora en `id_unico` | El voucher se repite entre máquinas; sin la hora se perdían operaciones reales. |
| `ON CONFLICT DO NOTHING` | Evita duplicados al re-subir un archivo. |
| Inserción por lotes (`execute_values`) | Mucho más rápido que fila por fila. |
| Contenedor de altura fija para Chart.js | Evita el bug de crecimiento vertical infinito en modo responsive. |
| Datos de gráficos embebidos en JSON | Evita peticiones AJAX adicionales; el template ya tiene los datos. |
| KPIs calculados en `get_kpis_dashboard()` | Una sola función de repositorio para las 4 tarjetas; reutiliza `_where()` y los filtros. |
| Donut de formas de pago con leyenda abajo | La leyenda lateral tapaba el tooltip de Chart.js; colocarla debajo la libera. |
| Columnas fijas de 5 años en "Total acumulado" | Muestra siempre el rango 2022–2026 aunque no haya datos, para comparar evolución. |
| `FILTRO_ACTIVOS` en todas las queries Getnet, Premios, Asistentes y Home | Los asistentes desactivados desde Configuración no contaminan ningún gráfico ni ranking. |

---

---

## 9. Record Asistentes ✅ (terminado)

Sección accesible desde el sub-menú de Getnet (`/getnet/record-asistentes`). Es la
vista **operativa** por slot attendant (records y conteos); la evaluación de
desempeño vive aparte en Rendimiento (sección 9.1). Respeta todos los filtros del
header y excluye las operaciones sin asistente asignado.

| Bloque | Qué muestra |
|---|---|
| **Podio Top 3** | Asistentes con el mayor número de operaciones en una sola jornada (🥇🥈🥉 + monto de esa jornada + tabla del resto) |
| **Resumen por asistente** | Transacciones, jornadas, prom./jornada, franja horaria más activa, mejor jornada y fecha record; fila Total |
| **Transacciones por mes/año** | Una tabla por año con los meses **que tienen datos** como columnas; ordenable y con buscador |
| **Total acumulado por año** | Tabla asistente × año, solo con los años que tienen datos |

Reglas de desempate (determinísticas, en `getnet_repository.py`): mejor jornada →
más ops y luego la más reciente; franja top → más ops y luego la más temprana en
el orden de Jornada; podio → más ops y luego quien lo logró primero. El podio se
deriva del mismo resumen (`ordenar_por_record`) para no repetir consultas.

Las celdas de fecha llevan `data-sort="aaaa-mm-dd"` para que `tables.js` las
ordene cronológicamente.

### 9.1 Rendimiento ✅

Ruta `/getnet/rendimiento` (`get_rendimiento_asistentes`). Evalúa a cada asistente
con la **cantidad de operaciones** como métrica principal, normalizada por jornadas
trabajadas para comparar de forma justa:

| Métrica | Cálculo |
|---|---|
| Prom./jornada | transacciones ÷ jornadas en que operó |
| Promedio del equipo | total de transacciones ÷ pares (asistente, jornada) |
| Índice vs equipo | prom./jornada ÷ promedio del equipo × 100 (verde ≥ 110, rojo < 90) |
| Cobertura | jornadas del asistente ÷ jornadas del periodo |
| Constancia | % de sus jornadas en que igualó o superó el promedio del equipo |
| Tendencia | variación de sus transacciones entre los dos últimos meses del periodo |

Incluye KPIs del equipo (asistentes, mediana, concentración Top 3), dos gráficos
Top 10 (transacciones y prom./jornada con mínimo de 5 jornadas) y la tabla de
evaluación ordenable. Monto, ticket y % débito aparecen como contexto secundario.

Each block includes an `.info-note` legend explaining the calculation.

---

## 10. Configuración ✅ (solo admin)

Sección accesible desde el engranaje ⚙️ del header (solo visible para admins).
Ruta: `/configuracion`.

| Pestaña | Qué permite |
|---|---|
| Slots activos | Activar o desactivar un slot attendant. Muestra operaciones Getnet / Premios / Total y la **última operación** para decidir. Buscador, contador y confirmación al desactivar. |
| Gestión de usuarios | Crear, **activar/desactivar** (un inactivo no puede iniciar sesión), **cambiar rol**, **eliminar** y **restablecer contraseña** por fila. Protecciones: no puedes desactivarte, quitarte el rol ni eliminarte a ti mismo, ni dejar el sistema sin administradores activos. |
| Jefaturas | Datos maestros para COMPS, con conteo de cortesías asociadas, aviso "sin área" y buscador. |
| Categorías (margen) | % por categoría de jugador. **Primario** es el factor base: no se puede eliminar y cambiar su % pide confirmación. |

Los asistentes inactivos se excluyen en todas las consultas de Getnet, Premios
**y Asistentes** (y en las tarjetas del Resumen) gracias al filtro
`FILTRO_ACTIVOS`, definido una sola vez en
[repositories/filtros_sql.py](repositories/filtros_sql.py) (ver §16.1).
La lista de la pestaña Slots combina los nombres presentes en
`getnet` ∪ `premios`.

Si alguna consulta falla (BD caída o esquema incompleto), la página muestra un
aviso en vez de "no hay datos".

### 10.1 Mi contraseña

Cualquier usuario (admin o no) cambia su propia clave en `/mi-contrasena`
(clic en su nombre en el header). Pide la contraseña actual y la nueva dos
veces. Largo mínimo: `PASSWORD_MIN = 8` en [modules/auth.py](modules/auth.py),
que también aplica a las altas y restablecimientos desde Configuración.

### 10.2 Protección CSRF

[core/csrf.py](core/csrf.py) registra un `before_request` que exige en todo
POST un campo `_csrf_token` igual al guardado en la sesión (o la cabecera
`X-CSRF-Token`). El token lo genera `csrf_token()` (disponible en todas las
plantillas). **Todo formulario POST nuevo debe incluir**:

```html
<input type="hidden" name="_csrf_token" value="{{ csrf_token() }}">
```

Sin ese campo la petición responde 400 con la página "Formulario expirado"
(ver §14.3). El token sobrevive al login
(`session.clear()` lo preserva) y se regenera tras el logout.

---

## 11. Módulo Premios ✅ (terminado)

Módulo paralelo a Getnet para procesar y analizar los premios otorgados en las
máquinas (jackpots). Sigue exactamente el mismo patrón: carga de Excel → tabla
PostgreSQL → dashboard + histórico + record.

### 11.1 La tabla `premios`

| Columna | Tipo | Qué guarda |
|---|---|---|
| `id` | serial PK | identificador interno (automático) |
| `id_unico` | text UNIQUE | clave para evitar duplicados |
| `fecha` | **timestamp** | fecha **y hora** de la operación (necesario para analizar por hora) |
| `jornada` | date | día de operación |
| `maquina` | text | número/nombre de la máquina |
| `cliente` | text | identificador del cliente |
| `transferencia_final` | integer | monto del premio |
| `slot_attendant` | text | asistente que atendió el premio |
| `tipo_de_pago` | text | tipo de premio (Jackpot HP, Progressive Jackpot HP, etc.) |
| `created_at` | timestamp | cuándo se cargó (automático) |

> La columna `fecha` es `TIMESTAMP` (no `DATE`) para poder calcular *operaciones
> por hora*. La tabla se llenó desde cero con el Excel para que la hora quedara
> correctamente registrada.

> **`id_unico` sin ".0" (31-12-2026).** El `id_unico` es el "ID Mensaje". Si
> esa columna traía UNA celda vacía, pandas la leía entera como decimal y el
> ID quedaba `123456.0` en vez de `123456`: el mismo premio podía guardarse
> dos veces, una por formato. `limpiar_id_mensaje` ahora siempre da
> `123456`. Para corregir lo ya guardado existe
> [normalizar_ids_premios.py](normalizar_ids_premios.py): sin argumentos solo
> informa cuántos hay; con `--aplicar` elimina los duplicados con ".0" y
> renombra el resto, en una transacción y pidiendo confirmación.

### 11.2 Regla de filtrado por tipo de pago

A diferencia de Getnet, no todos los tipos de pago son "premios reales" en sentido
monetario. Los tipos **Jackpot HP** y **Progressive Jackpot HP** son los que tienen
`transferencia_final > 0`. La regla aplicada es:

| Columna / bloque | ¿Qué tipos cuenta? |
|---|---|
| Conteo de operaciones | **Todos** los tipos |
| Montos (`transferencia_final`) | **Solo** Jackpot HP + Progressive Jackpot HP |
| Heatmap / distribución | **Todos** los tipos |

Esta regla se aplica de forma **independiente por columna o gráfico**, no como un
filtro global.

### 11.3 Dashboard de Premios (`/premios`)

Cinco gráficos + KPIs. Mismo layout que el Dashboard de Getnet.

| Gráfico | Tipo | Filtrado |
|---|---|---|
| Operaciones por Mes | Barras (oro) | Todos los tipos |
| Montos por Mes | Área (verde) | Solo HP — badge visible |
| Operaciones por Hora | Barras (azul) | Todos los tipos |
| Montos por Hora | Área (naranja) | Solo HP — badge visible |
| Heatmap Día × Hora | Tabla de calor | Todos los tipos |

Los gráficos de monto tienen un badge **"Solo premios HP"** para dejar claro el
filtro aplicado. El donut de distribución por tipo cierra la sección.

### 11.4 Histórico de Premios (`/premios/historico`)

Tres bloques de análisis, cada uno con su `.info-note` explicando cómo se calcula:

| Bloque | Qué muestra | Filtrado |
|---|---|---|
| **Resumen mensual** | Mes · Operaciones · Monto | Solo HP |
| **Operaciones por hora** | Hora · Ops · Ops promedio · Montos · Montos promedio · hora pico | Ops=todos / Montos=HP |
| **Conteo anual Mes × Máquina** | Fila por (Mes, Máquina) con columnas dinámicas por tipo + Monto premios | Conteo=todos / Monto=HP |

Los promedios dividen el total entre la cantidad de **jornadas únicas** del
periodo. La fila de la hora pico se resalta con `.pico-row` y un badge.

### 11.5 Record Asistentes de Premios (`/premios/record-asistentes`)

Cinco bloques paralelos al Record de Getnet, pero adaptados a las particularidades
de los premios. Es la vista **operativa**; la evaluación vive en Rendimiento (11.6).

| Bloque | Qué muestra |
|---|---|
| **Podio Top 3** | Los 3 asistentes con más premios en una sola jornada (🥇🥈🥉) + monto HP de esa jornada |
| **Resumen por asistente por tipo** | Columnas dinámicas: una por cada tipo de pago + Total, Jornadas, Prom./jornada y mejor jornada con fecha |
| **Transacciones por mes/año** | Tabla año × meses **con datos** por asistente; ordenable y con buscador |
| **Total acumulado por año** | Asistente × año, solo con los años que tienen datos |
| **Distribución por tipo** | Barras de operaciones por tipo de pago |

Solo aparecen filas con asistente asignado (`_FILTRO_CON_ASISTENTE`) y activo en
Configuración. Los desempates son deterministas (misma regla que Getnet, sección 9):
mejor jornada → más ops y luego la más reciente; podio → quien lo logró primero.
El podio se deriva del mismo resumen (`ordenar_por_record`), sin consulta extra.

### 11.6 Rendimiento de Premios (`/premios/rendimiento`)

Mismo modelo que Getnet (sección 9.1, `get_rendimiento_asistentes`), con la
**cantidad de transacciones de todos los tipos de pago** como métrica principal:
el asistente atiende igual un Jackpot HP que cualquier otro pago. Como contexto
secundario muestra el **% HP** (parte de sus transacciones que fueron premios
Jackpot HP / Progressive Jackpot HP) y el **monto HP** pagado.

### 11.7 Deltas y selector de año

- Dashboard: KPIs Operaciones (todos los tipos) y Monto (solo HP) muestran la
  variación del último mes con datos contra el mes calendario anterior.
- Histórico: el resumen mensual (solo HP) agrega Δ ops, Δ monto y Ticket promedio.
- El selector de Año ofrece solo los años con premios cargados
  (`get_anios_disponibles`).

---

## 12. Módulo Asistentes ✅ (rendimiento combinado)

Entrada propia en el menú principal (entre Premios y Comps). Ruta `/asistentes`
([modules/asistentes.py](modules/asistentes.py), [repositories/asistentes_repository.py](repositories/asistentes_repository.py)).
Una sola vista que **suma por asistente las operaciones de Getnet y las
transacciones de Premios** y aplica el mismo modelo de evaluación de las
secciones 9.1 y 11.6.

| Regla | Detalle |
|---|---|
| Qué se suma | Solo **cantidades**. Los montos de uno y otro módulo no son comparables, así que no se suman ni se muestran. |
| Jornada trabajada | Día con al menos una operación en cualquiera de los dos módulos. |
| Jornadas del periodo | Días con operaciones en cualquiera de los dos. |
| Filtro Nombre | Solo `slot_attendant` (no cliente). |
| Exclusiones | Inactivos de Configuración y operaciones sin asistente. |
| Tablas faltantes | Si `premios` (o `getnet`) no existe, trabaja con la otra y lo avisa en la leyenda. |

Una única consulta `UNION ALL` agrupada por (asistente, jornada) con el desglose
por origen; el resto (jornadas, promedios, índice, constancia, tendencia, podio)
se calcula en Python. Bloques de la vista:

- KPIs: operaciones totales con % Getnet / % Premios, asistentes, promedio del
  equipo por jornada, concentración Top 3.
- Podio Top 3 de **mejor jornada combinada** (con desglose Getnet · Premios).
- Top 10 por operaciones en **barras apiladas** (Getnet + Premios) y Top 10 por
  prom./jornada (mín. 5 jornadas).
- Tabla de evaluación con Total, Getnet, Premios, % Getnet, % total, Jornadas,
  Cobertura, Prom./jornada, Índice, Constancia, Mejor jornada y Tendencia.

---

## 13. Resumen (pantalla principal) ✅ (panel de control)

Ruta `/` ([modules/home.py](modules/home.py), [repositories/home_repository.py](repositories/home_repository.py)).
Dejó de ser una lista de "estado de carga" por módulo para convertirse en un
panel de control. Cada módulo se describe en la lista `MODULOS` del
repositorio (tabla, columna de fecha, métrica principal, monto, cómo aplica el
filtro Nombre, URLs de dashboard y carga, tipo en `upload_log`); agregar un
módulo nuevo al panel es agregar una entrada ahí.

| Bloque | Qué muestra |
|---|---|
| **Alertas** | Módulos rezagados (rojo/amarillo), "nada cargado en los últimos N días", jefaturas sin área. Cada alerta enlaza a la acción (Cargar / Revisar). Si no hay nada, un aviso verde. |
| **Último mes por módulo** | Una tarjeta por módulo: métrica principal del último mes con datos (o del mes filtrado), Δ vs mes calendario anterior, monto con su Δ, última jornada, días desde hoy y enlace a la carga. Arriba, el total Getnet + Premios del mes con su Δ. |
| **Tendencia** | Operaciones por mes Getnet + Premios (barras apiladas, últimos 6 meses). |
| **Estado de carga** | Tabla única: última jornada, días desde hoy, rezago, último archivo, quién lo cargó, cuándo, filas insertadas/omitidas (de `upload_log`, que antes se registraba pero no se mostraba). Insertadas = 0 se resalta. |
| **Leyenda** | Cómo leer el panel y qué filtra "Nombre" en cada módulo. |

**Semáforo de frescura.** Las cargas son mensuales, así que medir el atraso
contra "hoy" pondría todo en rojo. Se mide el *rezago* de cada módulo respecto
del módulo más al día: verde ≤ `UMBRAL_DIAS/2`, amarillo ≤ `UMBRAL_DIAS` (7),
rojo más. Además se alerta si ni el líder tiene datos de los últimos 35 días.

**Mes parcial.** Si la última jornada del mes de referencia no llega a fin de
mes, la tarjeta lo marca (`parcial · hasta dd/mm`) y atenúa el Δ, porque
compara un mes incompleto contra uno completo.

Formatos unificados: fechas `dd/mm/aaaa`, meses en español, años del selector
tomados de los datos reales de todos los módulos.

---

## 14. Seguridad ✅

Revisión de seguridad del 31-12-2026. Todo se configura por variables de
entorno con valores por defecto seguros (ver `.env.example`).

### 14.1 Sesión ([config.py](config.py), [core/auth.py](core/auth.py))

- La cookie de sesión es `HttpOnly`, `SameSite=Lax` y, fuera de desarrollo,
  `Secure` (`SESSION_COOKIE_SECURE`). Antes la cookie firmada servía hasta 31
  días; ahora la sesión se cierra tras `SESSION_LIFETIME_HOURS` (12) **sin
  actividad**: `iniciar_sesion()` la marca como permanente y cada visita la
  renueva.
- **Revalidación contra la base.** La sesión es una cookie firmada, así que
  antes un usuario eliminado, desactivado o sin rol de admin seguía entrando
  hasta cerrar sesión. Ahora `login_required` vuelve a leer al usuario
  (`usuarios_repository.get_user_by_id`) como máximo cada
  `REVALIDAR_CADA_SEG = 60` segundos y `admin_required` en **cada** petición.
  Si fue eliminado o desactivado, la sesión se cierra; el rol y el nombre se
  copian de la base.
- **Cambio de contraseña cierra las otras sesiones.** La cookie guarda
  `session["pwd"]`: una huella HMAC-SHA256 (con la `SECRET_KEY`) del hash de
  la contraseña. No se guarda el hash, porque la cookie está firmada pero no
  cifrada. Si la contraseña cambia, la huella deja de coincidir y la sesión se
  cierra. Quien cambia **su propia** contraseña (en `/mi-contrasena` o, si es
  admin, desde Configuración) llama a `renovar_huella()` y sigue conectado.
- Si la base no responde al verificar, se responde **503** con un botón
  "Reintentar": sin verificar al usuario no se entrega la página.
- Las sesiones anteriores a este cambio no tienen huella: al desplegarlo,
  todos deben iniciar sesión una vez más.

### 14.2 Límite de intentos de login ([core/limite_login.py](core/limite_login.py))

5 fallos en 15 minutos bloquean ese **nombre de usuario** (sin distinguir
mayúsculas) durante 15 minutos; mientras dure, ni se revisa la contraseña. Se
aplica también a nombres que no existen, para no delatar cuáles son reales.

- La clave es el usuario y no la IP: detrás de Cloudflare y del proxy del
  hosting (Seenode / Render) la IP no es confiable.
- Vive en la memoria del proceso: con N workers de gunicorn el límite real se
  multiplica por N, y se reinicia en cada deploy. Es suficiente para frenar la
  fuerza bruta sin agregar tablas.

### 14.3 Cabeceras HTTP y páginas de error ([core/seguridad.py](core/seguridad.py))

- **Content-Security-Policy**: solo se ejecutan scripts del propio sitio. Las
  plantillas no tienen scripts ni `onclick=` en línea (los datos de los
  gráficos van en `<script type="application/json">`), así que un texto
  malicioso que se colara en una página no se ejecutaría. Se permiten los
  orígenes de Cloudflare Rocket Loader (`ajax.cloudflare.com`) y Web Analytics
  (`static.cloudflareinsights.com`). Cada respuesta lleva un `nonce`
  aleatorio, que Cloudflare copia a los scripts que inyecta.
  **Regla:** nada de `<script>` en línea ni `on...=` en plantillas nuevas; el
  JavaScript va en `static/js/`.
- `CSP_MODO=report` deja la CSP solo como aviso en la consola del navegador y
  `off` la quita, sin tocar código. Úsalo si algo deja de funcionar en
  producción.
- También: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: same-origin` y, fuera de desarrollo, HSTS (1 año).
- Páginas de error con [templates/errors/error.html](templates/errors/error.html):
  400 (incluye "Formulario expirado" para el token CSRF, `CSRFInvalido` en
  [core/csrf.py](core/csrf.py)), 413 (archivo demasiado grande) y 503.

### 14.4 Cargas de Excel

- `MAX_CONTENT_LENGTH_MB` (20) limita el tamaño de la petición: Flask la
  rechaza con 413 **antes** de leer el cuerpo.
- Las 5 pantallas de carga muestran el máximo en la etiqueta y
  [static/js/upload.js](static/js/upload.js) avisa antes de enviar (el
  navegador a veces corta la conexión sin mostrar el 413).
- Si falla el guardado, el usuario ve el mensaje genérico `MENSAJE_ERROR_BD`
  (FUNCTIONAL_RULES.md §18) y el error completo va al log
  (`logger.exception`). Antes se mostraba el texto de la excepción con SQL y
  nombres de tablas.

### 14.5 Dependencias y servidor de desarrollo

- Flask 3.1.3, Werkzeug 3.1.9 y python-dotenv 1.2.5 (correcciones de
  seguridad). Las contraseñas nuevas se guardan con scrypt; las antiguas
  pbkdf2 siguen funcionando.
- `python app.py` activa el depurador interactivo solo con `HOST=127.0.0.1`
  (ver §3).

### 14.6 Cómo probarlo sin tocar la base real

Con el test client de Flask, poniendo `DATABASE_URL` vacía **antes** de
importar `app` (`load_dotenv` no sobrescribe variables ya definidas) y
reemplazando las funciones de `usuarios_repository` por datos en memoria. Así
se probaron cabeceras, cookie, CSRF, bloqueo de login, revalidación (cambio de
contraseña, desactivar, eliminar, quitar rol, BD caída), el 413 y los modos de
CSP.

---

## 15. Operación: dependencias, logs y esquema ✅

Revisión del 31-12-2026, sección 3.

### 15.1 Versiones exactas en `requirements.txt`

Antes decía `pandas>=2.2.2`: cada deploy instalaba la versión más nueva
disponible (ya existía pandas 3.x, con cambios en cómo se leen y convierten los
datos) sin haberla probado nunca. Ahora todas las versiones son exactas y se
eligieron para que tengan paquetes precompilados en Linux para Python 3.12,
3.13 y 3.14:

- `pandas==2.3.3` (la última 2.x; `2.2.2` no tiene paquete para Python 3.13),
- `numpy==2.4.6` (antes no estaba fijada: venía con pandas),
- `psycopg2-binary==2.9.13` (`2.9.9` no tiene paquete para Python 3.13).

Se probaron con las pruebas automáticas y cargando todas las páginas contra la
base real en modo solo lectura.

### 15.2 Logging ([core/logs.py](core/logs.py))

Antes los errores se descartaban en ~30 lugares (`except Exception: pass` o
`return None`): si una consulta fallaba, el dashboard mostraba "sin datos" y
nadie se enteraba. Ahora:

- Un único handler a stderr (el panel de logs de Seenode), formato
  `fecha NIVEL [módulo] mensaje`, nivel con `LOG_LEVEL`.
- `configurar_logging(app.name)` se llama justo después de crear la app y
  antes de usar `app.logger`: así Flask no agrega su propio handler y cada
  línea sale **una vez** (con `gunicorn` y con `python app.py`).
- [core/consultas.py](core/consultas.py): `consulta_segura` reemplaza las 9
  copias idénticas de `_safe` de las vistas y registra el error con su traza.
- Se registran: login correcto/fallido/bloqueado/desactivado, logout, cambio
  de la propia contraseña, cada carga (resumen, rechazos y ejemplos de filas
  omitidas) y cada acción de Configuración con el admin que la hizo
  (`_exito` / `_fallo` en [modules/config.py](modules/config.py)).
- Nunca se registran contraseñas ni hashes (hay una prueba que lo verifica en
  [tests/test_logs.py](tests/test_logs.py)).

### 15.3 Esquema de la base ([db/schema.sql](db/schema.sql))

`getnet`, `users` y `upload_log` no tenían su `CREATE TABLE` en ningún lado:
solo existían en Neon. `db/schema.sql` tiene las 10 tablas copiadas del
catálogo de producción (columnas, claves, índices); es idempotente
(`IF NOT EXISTS`). Su sintaxis se validó contra el PostgreSQL real dentro de
una transacción de solo lectura (cada sentencia es rechazada por "solo
lectura" y no por error de sintaxis).

---

## 16. Mantenibilidad: una sola definición de cada regla ✅

Revisión del 31-12-2026, sección 5. Lo que podía dar cifras distintas entre
pantallas, unificado.

### 16.1 Filtro de asistentes activos ([repositories/filtros_sql.py](repositories/filtros_sql.py))

Había 4 copias del filtro que excluye a los asistentes inactivos, y no eran
iguales: Getnet, Asistentes y el Resumen usaban
`slot_attendant NOT IN (SELECT nombre ...)` y Premios
`COALESCE(slot_attendant, '') NOT IN (...)`. En SQL, `NULL NOT IN (...)` no es
verdadero sino NULL, así que una operación con asistente NULL **contaba en
Premios y desaparecía de Getnet, de Asistentes y del Resumen**.

Medido en la base real (solo lectura, 31-12-2026): 0 filas con asistente NULL
o vacío en `getnet` (31.086) y `premios` (16.500); ambas variantes daban las
mismas cifras (Getnet 18.414 filas activas, Premios 9.843). La carga guarda la
celda vacía como `''`, nunca NULL, por eso no había ocurrido.

Ahora hay una sola definición, la de `COALESCE`, que cumple la regla ya
documentada: las filas sin asistente siguen contando en los totales y solo se
excluyen de las métricas por asistente (`FILTRO_CON_ASISTENTE`, también
unificado). No cambió ninguna cifra.

### 16.2 Filtros de la URL ([core/filtros.py](core/filtros.py))

`MESES` estaba copiado en 8 vistas y `_contexto_filtros` en 7 (más el Home
con el mismo código dentro de la ruta). Ahora hay un solo `MESES` y una sola
`leer_filtros()`; cada módulo deja un `_contexto_filtros` de una línea que
indica de dónde salen los años del selector y sus filtros extra (`nivel` en
Coin In, `area` en Coin In Cero).

`leer_filtros()` valida lo que viene en la URL:

| Filtro | Válido | Si no es válido |
|---|---|---|
| `anio` | entero entre 2000 y 2100 | se ignora (= "Todos") |
| `mes` | 1 a 12 (`03` se normaliza a `3`) | se ignora (= "Todos") |
| `nombre`, `nivel`, `area` | texto, recortado a 100 caracteres | vacío = sin filtro |

Antes, `?anio=abc` llegaba a los repositorios: cada consulta fallaba en
`int(anio)`, la página salía vacía como si no hubiera datos y el log se llenaba
con una traza por sección. En Configuración, un `?seccion=` desconocido dejaba
la página sin contenido; ahora cae a "Slots activos".

### 16.3 Cómo probarlo

[tests/test_filtros.py](tests/test_filtros.py) cubre los validadores, que
Getnet, Premios, Asistentes y el Resumen usan la misma regla de activos, y que
`/getnet/?anio=abc&mes=13` carga y llama a los repositorios sin año ni mes.
Además se cargaron las 28 páginas GET con la base bloqueada, con filtros
normales y con valores raros: todas responden 200/302.

---

## 17. Rendimiento ✅

Revisión del 31-12-2026, sección 4. Todo se midió contra la base real en modo
solo lectura, desde Chile hacia Neon (sa-east-1, con pooler). Seenode tendrá
otra latencia, pero las proporciones son las mismas.

### 17.1 Una conexión por petición y pool ([core/database.py](core/database.py))

Abrir una conexión costaba ~850 ms y una consulta ~100 ms. Cada función de
repositorio abría la suya: un dashboard abría 7 (más la del control de
sesión). Ahora todas las funciones de una petición comparten una conexión, y
al terminar la petición vuelve a un pool pequeño del proceso (`DB_POOL_MAX`,
por defecto 4). Si estuvo inactiva más de 30 s se comprueba con `SELECT 1`
antes de usarla (Neon corta las conexiones ociosas); se renueva a los 30 min.

Los repositorios no cambiaron: su `conn.close()` ahora hace rollback de lo
no confirmado (igual que cerrar) y deja la conexión libre. Una llamada
anidada (una función que pide conexión mientras otra la está usando) recibe
una conexión propia, como antes.

Medición de las 22 páginas × 5 combinaciones de filtros (110 cargas):

| | Antes | Después |
|---|---|---|
| Conexiones abiertas | 497 | 1 |
| Tiempo medio por página | 4,3 s | 1,8 s |
| Dashboard Getnet | 6,9 s | 3,2 s |

El HTML de las 110 páginas salió **idéntico** antes y después.

### 17.2 Filtros de fecha con rangos

`EXTRACT(YEAR FROM jornada) = 2025` obliga a calcular la función en cada fila;
`jornada >= '2025-01-01' AND jornada < '2026-01-01'` usa el índice de la
fecha. `agregar_periodo()` ([repositories/filtros_sql.py](repositories/filtros_sql.py))
reemplaza los 20 filtros de año/mes. Medido por consulta en el servidor:
Coin In 23 ms → 0,2 ms, Getnet 3 ms → 0,03 ms. Todas las columnas de fecha son
`date`, así que la equivalencia es exacta. Con "mes" sin "año" (ese mes de
todos los años) no hay rango posible y se mantiene `EXTRACT(MONTH)`. Los
`EXTRACT` que agrupan por año o mes en el `SELECT` no cambian.

### 17.3 Lotes de inserción y duplicados en Comps

`execute_values` manda por defecto 100 filas por viaje: un Excel de Coin In
de 15.000 filas eran 150 viajes (~15 s). Ahora son lotes de 1000
(`LOTE_INSERCION`).

Al revisarlo apareció un error en Comps: el código armaba `unicas` (una fila
por `id_unico`, porque `ON CONFLICT DO UPDATE` no admite tocar la misma fila
dos veces en un INSERT) pero insertaba `filas`. Si el Excel traía un
`id_unico` repetido dentro del mismo lote, **la carga completa fallaba**.
Ahora se inserta una fila por `id_unico` (la última), como decía el
comentario.

### 17.4 Configuración y esquema

- `/configuracion` ejecutaba `ensure_schema()` en cada visita: un
  `ALTER TABLE users` (bloqueo exclusivo breve sobre `users`) y el `INSERT` de
  las categorías por defecto. Ya se ejecuta al arrancar la app; se quitó de
  la página.
- `users` tenía dos índices idénticos sobre `username` (`users_username_key`
  del UNIQUE e `idx_users_username`). Se quitó de
  [db/schema.sql](db/schema.sql); en producción se elimina con
  `DROP INDEX IF EXISTS idx_users_username;`.

### 17.5 Cómo probarlo

[tests/test_database.py](tests/test_database.py): una conexión por petición
y reutilizada, llamadas anidadas, conexión cortada por Neon, verificación
tras inactividad, `agregar_periodo` (incluido diciembre) y la deduplicación
de Comps con lotes de 1000.

---

## 18. Vista, exportación y documentación ✅

Revisión del 31-12-2026, sección 6.

### 18.1 Interruptor "Filas totales"

Estaba en el panel de filtros pero no hacía nada. Ahora viene **encendido**
(las pantallas se ven igual que antes) y al apagarlo se ocultan las filas de
total (`<tfoot>`) de todas las tablas de la vista: hay 14, en los Históricos,
Record y Rendimiento de Getnet y Premios y en Asistentes.

Detalle técnico: un checkbox apagado no se envía en el formulario, así que no
se podría distinguir "apagado" de "primera visita". El panel manda un campo
oculto `filas_totales=off` y luego el checkbox (`on`); gana el último
(`leer_filas_totales()` en [core/filtros.py](core/filtros.py)). Sin el
parámetro = encendido. `base.html` agrega la clase `sin-filas-totales` al
`<body>` y una regla de CSS oculta los `<tfoot>`.

### 18.2 Exportar a Excel

El botón estaba deshabilitado ("Próximamente"). Ahora exporta los registros
del módulo con los filtros activos (reglas en FUNCTIONAL_RULES §5):

- [repositories/exportar_repository.py](repositories/exportar_repository.py):
  columnas por módulo; reutiliza el `_where` de cada repositorio, así que el
  Excel cuenta lo mismo que la pantalla.
- [core/excel.py](core/excel.py): `generar_xlsx()` (openpyxl `write_only`,
  fechas dd-mm-aaaa, miles, IDs como texto).
- [modules/exportar.py](modules/exportar.py): `/exportar/<módulo>`, cuenta las
  filas antes de generar y rechaza más de 50.000.

Probado contra la base real (solo lectura): Getnet completo 18.414 filas en
6,8 s y Premios 2026 9.843 (las mismas cifras de sus dashboards); Mesas 2026
46.738 filas en 7,4 s; Coin In MDA completo (179.598) se rechaza con aviso y
un mes (23.798) sale en 3,5 s. Los IDs de 21 dígitos llegan completos como
texto.

### 18.3 Documentación al día

- README: tabla de módulos (Comps, Coin In MDA/MDJ, Coin In Cero, Análisis,
  Exportar y Filas totales figuraban como pendientes o no estaban) y árbol del
  proyecto regenerado desde los archivos reales.
- FUNCTIONAL_RULES: Comps (§11.2), Coin In y Mesas (§12.3) y Coin In Cero
  (§12.4) describen las reglas implementadas; §20 actualizado.
- ARCHITECTURE §13: dónde vive la exportación.
- Se borraron `templates/getnet/placeholder.html` y
  `templates/comps/placeholder.html`, que ninguna ruta usaba.

### 18.4 Decisiones abiertas

- **Categorías de margen por defecto.** `config_repository.ensure_schema()`
  inserta en cada arranque las 6 categorías por defecto (`ON CONFLICT DO
  NOTHING`): una que un admin borre reaparece con su % por defecto. Propuesta:
  insertarlas solo si la tabla está vacía y asegurar siempre "Primario".
- **Índice duplicado** en producción: `DROP INDEX IF EXISTS
  idx_users_username;` (§17.4).

---

## 19. Revisión visual: responsive, contraste y tipografía ✅

Revisión de diseño del 31-12-2026 (solo presentación: no cambia consultas ni
cifras). Se recorrieron 29 pantallas a 1440 px y 20 a 390 px, con datos
reales (la base en solo lectura), con filtros sin resultados y el login sin
sesión. El informe completo está resumido en DESIGN.md §16.

### 19.1 Pantallas angostas y header

- **Header** ([static/css/base.css](static/css/base.css)): a 1440 px, con
  "Exportar a Excel", la marca y los botones se partían en dos líneas y
  "Coin In Cero" quedaba cortado. Ahora nada se parte ni se encoge
  (`white-space: nowrap`, `flex-shrink: 0`) y la navegación cede espacio
  (`flex: 1; min-width: 0`) con scroll horizontal. Bajo 900 px el header pasa
  a dos filas: marca y acciones arriba, pestañas abajo a todo el ancho. Antes,
  a 390 px las pestañas quedaban con 0 px de ancho (no había navegación) y
  todas las páginas internas medían entre 537 y 833 px.
- **"Filtros" y "Exportar a Excel"** solo aparecen en las páginas con panel de
  filtros (las que definen `filter_action`): en Configuración, Mi contraseña y
  las cargas el botón Filtros no hacía nada. `aria-controls` apunta ahora a
  `filters-panel` (DESIGN.md §8.3).
- **Panel de filtros** ([static/css/dashboard.css](static/css/dashboard.css),
  [static/js/filters.js](static/js/filters.js)): su fondo llega al final del
  contenido (antes terminaba a los 900 px). Bajo 900 px es un panel
  superpuesto de 300 px que empieza cerrado (clase `filters-open`; Escape lo
  cierra); antes ocupaba toda la primera pantalla del móvil. En escritorio
  sigue con `filters-collapsed`.
- **Sub-menús y tablas**: los sub-menús hacen scroll en una sola fila; las
  tarjetas `.chart-card` y `.config-card` dan scroll a sus tablas (el Top 10
  de Coin In ensanchaba la página y a 1440 px escondía la columna Coin In).
- **Cargas**: las 5 páginas de carga muestran el header (antes solo se salía
  con "Volver").
- **Login**: bajo 900 px se ocultan las 3 tarjetas decorativas; el formulario
  queda en la primera pantalla.

Resultado: las 21 pantallas comprobadas miden exactamente el ancho de la
ventana a 1440 y a 390 px.

### 19.2 Contraste (WCAG AA)

| Antes | Contraste | Ahora |
|---|---:|---|
| "Volver al inicio" de 404/500/error: azul del navegador (usaba `.login-submit` sin cargar login.css) | 1,9 | Botón primario oro `.btn-primary.btn-lg`, sin `style=""` |
| Mapa de calor: texto oscuro sobre oro entre 0,55 y 0,75 de intensidad | 3,0–4,0 | Blanco hasta 0,69 y negro desde ahí: ≥ 4,5 en toda la escala ([static/js/charts.js](static/js/charts.js)) |
| Ceros en `#525252` (tablas y mapa de calor) | 1,9 | `--text-helper` (4,6) |
| Placeholders y etiqueta "Archivo" en `#8d8d8d` sobre `#393939` | 3,5 | `--text-muted` `#a8a8a8` (4,9) |
| Etiqueta de área en Comps Entrega | 4,3 | `--text-muted` (6,0) |

### 19.3 Tipografía

- **IBM Plex servida desde [static/fonts/](static/fonts/)** (paquetes npm
  `@ibm/plex-sans` 2.0.0 y `@ibm/plex-mono` 2.5.0, subconjunto Latin1,
  licencia OFL en `static/fonts/OFL-LICENSE.txt`): Sans 300/400/400
  cursiva/500/600 y Mono 400/500/600, unos 165 KB. Antes no estaba en el
  proyecto y todo se veía en Segoe UI/Consolas. Sin CDN (la CSP solo permite
  `'self'`).
- Botones, inputs y selects heredan la fuente (`font: inherit`); antes usaban
  la del navegador.
- Chart.js usa IBM Plex (`Chart.defaults.font.family`). Los gráficos se crean
  cuando la fuente ya cargó (tope de 2 s): Chart.js guarda en caché el ancho de
  las etiquetas por nombre de fuente, y si dibujaba antes con la de respaldo
  las etiquetas anchas del eje ("$600.000.000") quedaban recortadas.
- La monoespaciada es solo para cifras: las etiquetas de las KPI ("Días
  contados", "vs Agosto 2026"), las unidades del Resumen y los encabezados de
  columnas numéricas pasan a sans.

### 19.4 CSS sin colores escritos a mano

- [static/css/carbon-theme.css](static/css/carbon-theme.css) define los tokens
  nuevos (superficies, bordes, textos de estado, avisos, etiquetas) **con los
  mismos valores** que estaban escritos a mano; getnet.css, comps.css,
  config.css y upload.css ya no tienen ningún hex (antes, unos 120). Únicas
  diferencias, imperceptibles: dos pares de fondos de aviso casi iguales
  quedaron en uno (`#2b2316`→`#33291c`, `#3a1d1f`→`#2d1b1d`) y `#e0e0e0`/`#333` pasaron a
  `--text-primary`/`--border-subtle`.
- Una sola definición de cada componente en base.css: `.submenu` (estaba en
  getnet.css y config.css), `.btn-icon` (en config.css, aunque el engranaje
  está en todas las páginas), `.flash` (en base.css y upload.css, con colores
  distintos). upload.css ya no redefine los botones: solo los agranda
  (40 px).
- Avisos flash: éxito en verde `--support-success` (DESIGN.md §2.3); antes era
  oro en las vistas y verde en las cargas.
- `--font-sans` y `--font-mono` reemplazan la pila de fuentes repetida unas 15
  veces.

### 19.5 Cómo probarlo

`.\.venv\Scripts\python.exe -m unittest discover -s tests -t .` (75 pruebas,
sin base real). Para ver las pantallas: arrancar la app y revisar el header a
1440 px en Getnet (una sola línea) y a 390 px (pestañas en su propia fila,
"Filtros" abre el panel superpuesto), una página inexistente (botón oro) y el
mapa de calor de Getnet.

### 19.6 Decisiones abiertas

- **Paleta de gráficos** (DESIGN.md §16): definida en 7 lugares, con rojo y
  verde entre las categorías, colores que se repiten desde la 8.ª categoría y
  la misma métrica en colores distintos según el gráfico.
- **CSP**: quedan `style=""` en 3 plantillas (puntos de leyenda en Getnet,
  Comps y Coin In); al quitarlos se podría eliminar `'unsafe-inline'` de
  `style-src`.

---

## 20. Pendiente

- [ ] Decidir las dos cuestiones de §18.4 y las de §19.6.
- [ ] Diseño, sin aplicar todavía (DESIGN.md §16): unificar las 3 familias
  de tabla, tamaños de título (20 px de página, 14 px de tarjeta), márgenes
  fuera de la escala de 8 px, iconos emoji en los títulos de tarjeta, ejes
  sin separador de miles en Comps.
- [ ] Panel de filtros: "Último archivo" dice "Sin cargas registradas" en
  Comps y Coin In aunque haya cargas (es la consulta, no el estilo).
- [ ] Módulo **Control**: definir su objetivo (FUNCTIONAL_RULES §14).
- [x] Tratamiento de los registros entre 08:00 y 09:59 (FUNCTIONAL_RULES §3.2):
  las 09 h son del mismo día. Las horas de Getnet y Premios se muestran en hora
  de Punta Arenas (`HORA_LOCAL`, repositories/filtros_sql.py).
- [x] Jornada de los 34 premios de las 09 h cargados con la regla anterior:
  corregida en la base el 31-12-2026 (abril a agosto; sin cambio de mes).
- [ ] (Opcional) Aviso visual cuando una carga no agrega registros nuevos.
