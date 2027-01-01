# SGOS — FUNCTIONAL_RULES.md

Reglas funcionales y de negocio del **Sistema de Gestión de Operaciones de Slots (SGOS)**.

**Alcance de este documento:** definir cómo deben tratarse los datos, archivos Excel, columnas, Jornada, filtros, validaciones, exportaciones y módulos operativos.  
**No contiene:** diseño visual detallado ni arquitectura técnica del proyecto.

---

## 1. Propósito del documento

Este archivo debe ser consultado antes de modificar cualquier lógica relacionada con:

- carga de Excel;
- cálculo de Jornada;
- transformación de datos;
- validación de columnas;
- generación de ID único;
- filtros;
- totales;
- exportaciones;
- módulos Getnet, Premios, COMPS y CoinIn.

La IA no debe cambiar reglas funcionales sin confirmación cuando existan dudas.

---

## 2. Separación entre documentos

| Documento | Uso |
|---|---|
| `DESIGN.md` | Cómo se ve la interfaz |
| `ARCHITECTURE.md` | Cómo se organiza el código y el backend |
| `FUNCTIONAL_RULES.md` | Cómo funcionan los datos y reglas de negocio |

---

## 3. Regla global de Jornada

La **Jornada** es una fecha operativa, no necesariamente la misma fecha calendario.

### 3.1 Horario oficial de Jornada

La Jornada comienza a las **10:00** y termina a las **08:00 del día siguiente**.

Formato horario: **24 horas**.

```text
Inicio de Jornada: 10:00
Fin de Jornada:    08:00 del día siguiente
```

### 3.2 Interpretación

| Hora real del registro | Jornada asignada |
|---|---|
| 10:00 a 23:59 | Fecha del mismo día |
| 00:00 a 07:59 | Fecha del día anterior |
| 08:00 a 08:59 | Casino cerrado: no debería haber registros |
| 09:00 a 09:59 | Fecha del mismo día (jornada que recién abre) |

De **08:00 a 09:59** el casino está cerrado. Los registros de las **09 h** aparecen solo en invierno, por el cambio de hora: Punta Arenas no cambia la hora y el resto de Chile sí, así que las 09:30 del sistema son las 10:30 locales. Confirmado por el usuario el 31-12-2026.

Si llegara un registro entre 08:00 y 08:59, el sistema lo deja en la fecha del día anterior.

Las tablas, gráficos y mapas de calor por hora de Getnet y Premios se muestran en **hora de Punta Arenas**: la conversión desde la hora de Santiago es automática (sigue el calendario oficial de cada año). La base y el Excel exportado conservan la hora original del archivo.

### 3.3 Formato de Jornada visible

Formato recomendado para usuario final:

```text
dd/mm/aaaa
```

Ejemplo:

```text
21/05/2026
```

---

## 4. Filtros globales del sistema

El sistema debe tener filtros reutilizables en todos los apartados.

### 4.1 Filtros principales

| Filtro | Uso |
|---|---|
| Año | Filtra datos por año de Jornada o fecha según módulo |
| Mes | Filtra datos por mes de Jornada o fecha según módulo |
| Nombre | Busca por asistente, cliente u otro nombre visible según módulo |
| Filas totales | Muestra u oculta totales en tablas y reportes |

### 4.2 Regla de panel retráctil

El panel de filtros debe ser **retráctil** y controlarse desde el botón **Filtros** del header.

Esta regla aplica a:

- Home / Resumen;
- Getnet;
- Premios;
- COMPS;
- Análisis general;
- Control;
- CoinIn Cero;
- Totales / Filas totales;
- cualquier vista futura que use filtros.

### 4.3 Alcance de los filtros

Por defecto, los filtros deben afectar la vista actual.  
Si la vista muestra datos consolidados, los filtros deben aplicarse sobre todos los módulos visibles dentro de esa vista.

### 4.4 Valores no válidos en los filtros

Un valor que no tiene sentido en la URL (año que no es un número entre 2000 y
2100, mes fuera de 1–12) se ignora y equivale a **Todos**, que es lo que
muestra el selector. Nunca debe dar error ni dejar la página vacía.

### 4.5 Asistentes inactivos y filas sin asistente

- Los slot attendants marcados como inactivos en Configuración se excluyen de
  **todas** las cifras de Getnet, Premios, Asistentes y el Resumen.
- Las operaciones sin asistente (celda vacía) **no** se excluyen: cuentan en
  los totales. Solo quedan fuera de las métricas por asistente (Record,
  Rendimiento, Asistentes).
- La regla es la misma en todas las pantallas (una sola definición en
  `repositories/filtros_sql.py`).

---

## 5. Exportación a Excel

Regla base:

- si el usuario está viendo una vista filtrada, **Exportar a Excel** debe exportar los datos según los filtros activos;
- si se requiere exportar todo, debe existir una opción clara como `Exportar todo` o se debe confirmar antes.

### 5.1 Nombre de archivo sugerido

Formato recomendado:

```text
SGOS_<modulo>_<año>_<mes>_<fecha_exportacion>.xlsx
```

Ejemplos:

```text
SGOS_getnet_2026_05_2026-05-29.xlsx
SGOS_premios_2026_05_2026-05-29.xlsx
```

Sin mes: `SGOS_getnet_2026_<fecha>.xlsx`; sin año ni mes: `SGOS_getnet_todos_<fecha>.xlsx`.

### 5.2 Comportamiento implementado

- El botón aparece en Getnet, Premios, Comps, Coin In MDA y Coin In MDJ (en
  todas sus pestañas). En Resumen, Asistentes, Análisis, Coin In Cero y
  Configuración no se muestra: no tienen registros propios que exportar.
- Exporta los **registros** del módulo (una fila por operación, premio,
  cortesía, jugador-día o sesión) con los filtros activos: año, mes, nombre y
  nivel, y en Getnet/Premios sin los asistentes inactivos. Son las mismas
  filas que cuentan los dashboards.
- Sin año ni mes elegido pide confirmación ("se exportarán TODOS los
  registros").
- Máximo **50.000 filas** por archivo (generar el Excel tarda ~6 s cada 25.000
  filas y el servidor corta a los 30 s). Si se supera, vuelve a la vista con
  un aviso para filtrar por año y mes. Hoy solo Coin In MDA completo (~180.000
  filas) lo supera; un mes de Coin In MDA son ~25.000.
- Los IDs de 21 dígitos (Id Cliente, Player ID) se escriben como texto.

---

## 6. Regla de ID único

El ID único evita duplicar registros al cargar archivos varias veces.

### 6.1 Regla general sugerida

Cuando existan los campos necesarios, el ID único debe construirse con:

```text
fecha + últimos 12 dígitos del id_cliente + monto + voucher
```

### 6.2 Normalización antes de crear ID

Antes de generar el ID único:

- limpiar espacios;
- quitar puntos y separadores innecesarios en montos;
- normalizar fechas;
- convertir texto a formato consistente;
- extraer solo los últimos 12 dígitos cuando aplique;
- evitar diferencias por mayúsculas/minúsculas.

### 6.3 Si faltan campos

Si un archivo no trae todos los campos necesarios para el ID único:

1. no inventar datos;
2. registrar advertencia;
3. usar una regla alternativa solo si está definida en este documento;
4. si no existe regla alternativa, solicitar confirmación.

---

## 7. Carga de archivos Excel

### 7.1 Validaciones mínimas

Antes de procesar un archivo:

- validar extensión `.xlsx` o `.xls`;
- validar que el archivo no esté vacío;
- validar hoja requerida;
- validar fila de encabezado;
- validar columnas obligatorias;
- validar fechas;
- validar montos;
- validar duplicados por ID único;
- informar errores claros al usuario.

### 7.2 Resultado de carga

Después de cargar, el sistema debe mostrar:

| Dato | Descripción |
|---|---|
| Archivo cargado | Nombre del archivo |
| Fecha de carga | Fecha/hora de procesamiento |
| Registros leídos | Total bruto del Excel |
| Registros válidos | Filas aceptadas |
| Registros duplicados | Filas omitidas por ID único |
| Registros con error | Filas rechazadas |
| Jornada máxima | Última Jornada detectada |
| Total principal | Monto, micros u otra métrica del módulo |

---

## 8. Home / Resumen principal

El Home debe mostrar el estado de carga de los módulos principales.

### 8.1 Módulos visibles en Home

- Getnet
- Premios
- COMPS

### 8.2 Métricas por módulo

| Métrica | Descripción |
|---|---|
| Mes cargado | Mes disponible o último mes procesado |
| Hasta jornada | Última Jornada registrada dentro del módulo |
| Monto total / Micros total | Total principal del mes seleccionado |
| Última jornada | Total y cantidad de operaciones de la última Jornada |

### 8.3 Estado sin datos

Si un módulo no tiene carga registrada:

```text
No hay carga registrada para este módulo.
```

---

## 9. Módulo Getnet

### 9.1 Fuente de datos

Archivo Excel descargado para ser cargado en SGOS.

Hoja esperada:

```text
Sheet1
```

Encabezados esperados:

```text
Desde A2 hasta I2
```

### 9.2 Campos mínimos a extraer

| Campo | Uso |
|---|---|
| Fecha | Base para fecha real y cálculo de Jornada |
| Jornada | Fecha operativa calculada o normalizada |
| Monto | Total de operación |
| Slot Attendant | Asistente asociado |
| Forma de pago | Tipo de pago utilizado |
| Id Cliente | Requerido para ID único cuando exista |
| Voucher | Requerido para ID único cuando exista |

### 9.3 Reglas Getnet

- La Jornada debe calcularse según la regla global 10:00 a 08:00.
- El monto debe normalizarse como número.
- El asistente debe quedar con nombre limpio, sin espacios extras.
- El tipo de pago debe normalizarse para evitar duplicados por escritura.
- El ID único debe usar fecha + últimos 12 dígitos del cliente + monto + voucher cuando existan los campos.

### 9.4 KPIs Getnet

| KPI | Descripción |
|---|---|
| Mes cargado | Mes del archivo o de la Jornada filtrada |
| Hasta jornada | Última Jornada con registros |
| Monto total del mes | Suma de montos filtrados |
| Última jornada | Total y cantidad de operaciones de la Jornada más reciente |

---

## 10. Módulo Premios

### 10.1 Fuente de datos

Archivo Excel de Premios.

Encabezados esperados:

```text
Desde A2 hasta M2
```

### 10.2 Regla principal

Se debe crear una columna nueva llamada:

```text
Jornada
```

Esta columna debe generarse desde la fecha/hora del registro usando la regla global de Jornada.

### 10.3 Columnas requeridas para Neon.tech

El sistema debe enviar a la base de datos solo las columnas necesarias:

| Columna | Uso |
|---|---|
| Fecha | Fecha/hora original del registro |
| Jornada | Fecha operativa calculada |
| Cliente | Cliente asociado al premio |
| Transferencia Final | Monto final transferido |
| Slot Attendant | Asistente asociado |
| Tipo de pago | Tipo de pago registrado |

### 10.4 Reglas Premios

- No cargar columnas innecesarias si no serán utilizadas por la app.
- Normalizar `Transferencia Final` como monto numérico.
- Normalizar nombre de cliente y asistente.
- Validar que la Jornada no quede vacía.
- Si se requiere ID único, debe definirse con campos disponibles del archivo. No inventar campos faltantes.

### 10.5 KPIs Premios

| KPI | Descripción |
|---|---|
| Mes cargado | Mes de Jornada cargado |
| Hasta jornada | Última Jornada registrada |
| Monto total del mes | Suma de Transferencia Final |
| Última jornada | Total y cantidad de premios de la última Jornada |

---

## 11. Módulo COMPS

### 11.1 Regla principal

El módulo COMPS debe trabajar con **ID único** para evitar registros duplicados.

### 11.2 Datos (implementado)

Excel de COMPS, hoja `RrtIformeGeneral`, encabezado en la fila 8. Columnas
usadas: Consumo Id, Fecha Real, Cliente Id, Nombre Cliente, Descripcion Cat,
Descripcion Prod, Micros, Estado, Usuario Id, Nombre.

- Solo se guardan las filas con Estado **QUEMADO**.
- La Jornada se recalcula desde la hora de Fecha Real (regla global).
- ID único = **Consumo Id**. Volver a cargar un mes **actualiza** los
  registros existentes (corrige datos mal leídos).
- La misma carga agrega a Jefaturas los Usuario Id que aún no existan.

### 11.3 Métricas esperadas

| KPI | Descripción |
|---|---|
| Mes cargado | Mes disponible en datos COMPS |
| Hasta jornada | Última Jornada registrada |
| Micros totales del mes | Total principal del módulo COMPS |
| Última jornada | Micros y cantidad de registros de la última Jornada |

### 11.4 Reglas COMPS pendientes de confirmar

- reglas de diferencia o auditoría, si aplican.

---

## 12. Módulo CoinIn / CoinIn Cero

### 12.1 Objetivo

El módulo CoinIn debe procesar información de Coin In y permitir detectar o visualizar casos de **CoinIn Cero** cuando corresponda.

### 12.2 Fuente esperada

Archivo tipo:

```text
SRW - Coin In & EP
```

### 12.3 Datos (implementado)

- **Coin In MDA** (tabla `coinin`): reporte agregado por jugador y día. El
  encabezado se detecta buscando "Gaming Date". Columnas: Gaming Date (es la
  Jornada), Player ID, Full Name, Player Level, Coin In Amount, Prom Jugado,
  Total Games played. Celda de monto vacía = 0. ID único = sistema + Jornada
  + Player ID.
- **Coin In MDJ** (tabla `mesas`, Excel "Traking SGOS"): una fila por sesión
  de mesa. Columnas: ID_SESION, ID_CLIENTE, NOMBRE, CATEGORIA, MESA, JUEGO,
  FECHA_OPERACION (es la Jornada), PUNTOS_OBTENIDOS. Coin In = puntos × 1000.
  ID único = ID_SESION.

### 12.3.1 Mesas (Coin In MDJ): sesiones sin tarjeta

Regla confirmada con el usuario (31-12-2026). En mesas se puede jugar **sin
tarjeta de jugador**. Esas sesiones llegan con `ID_CLIENTE = 0` ("Cliente NN",
"Sin Categoria") y sin puntos, así que no aportan Coin In. Son juego real
(~20 % de las sesiones de 2026).

- **Sí cuentan** en "Sesiones jugadas" (total de sesiones).
- **No cuentan como jugador**: se excluyen de jugadores únicos, jugador-día,
  "Jugadores x jornada", "Sesiones x jugador-día", "Coin In x jugador-día" y
  del Top de jugadores. Contarlas como un jugador inflaba "Sesiones x
  jugador-día" en ~24 %.
- El dashboard muestra cuántas sesiones fueron sin tarjeta y qué porcentaje
  representan.
- Aplica **solo** a Mesas (`repositories/mesas_repository.py`, `_IDENTIFICADO`);
  Coin In MDA no cambia.

### 12.4 CoinIn Cero

Implementado como módulo propio (sin carga: cruza Comps, Coin In y Premios).

- **Caso** = un jugador en una Jornada que recibió cortesías quemadas y cuyo
  Coin In de esa Jornada es 0 **o no aparece** en Coin In (el reporte diario
  solo trae a quien jugó).
- **Jornadas sin cargar:** si una Jornada no tiene ningún registro de Coin In
  MDA o de Mesas (MDJ), queda fuera de todo el módulo (casos, porcentajes,
  ranking y detalle) y la pantalla avisa qué fechas faltan. Al cargar los
  archivos se incorpora sola. Confirmado por el usuario el 31-12-2026.
- Muestra qué jefatura (y de qué área) entregó las cortesías y si el jugador
  cobró un premio ese mismo día. Sin jefatura = "Auto atención".
- Cruce: `comps.cliente_id` = `coinin.player_id`; en Premios el cliente viene
  como `x…x` y se limpia antes de comparar.

Pendiente: si se automatizan alertas a partir de estos casos.

---

## 13. Módulo Análisis general

El módulo Análisis general debe consolidar información de varios módulos.

Posibles análisis:

- operaciones por mes;
- operaciones por Jornada;
- montos por asistente;
- montos por módulo;
- comparación entre Getnet, Premios y COMPS;
- tendencias por hora;
- ranking operativo.

Regla: cualquier métrica consolidada debe indicar claramente qué módulos incluye.

---

## 14. Módulo Control

El módulo Control debe definirse con precisión antes de programarlo.

Posibles usos:

- control operativo;
- control de diferencias;
- control de cargas;
- control de usuarios;
- validación entre módulos.

La IA no debe asumir el objetivo final del módulo Control sin confirmación.

---

## 15. Reglas de totales

### 15.1 Filas totales

El control **Filas totales** debe permitir mostrar u ocultar totales en tablas y reportes.

Implementado (31-12-2026): el interruptor del panel de filtros viene
**encendido** (las pantallas se ven con sus totales). Al apagarlo y aplicar,
se ocultan las filas de total (pie de tabla) de todas las tablas de la vista;
las columnas "Total" se mantienen. Hoy hay filas de total en los Históricos,
Record y Rendimiento de Getnet y Premios, y en Asistentes. Se conserva al
volver a filtrar; al cambiar de pestaña vuelve a encendido, igual que los
demás filtros.

Debe aplicar en:

- Getnet;
- Premios;
- COMPS;
- CoinIn;
- Análisis general;
- Home si corresponde;
- vistas filtradas.

### 15.2 Totales filtrados

Los totales deben calcularse con los filtros activos, salvo que la vista indique explícitamente `Total general`.

---

## 16. Formatos de visualización

### 16.1 Montos CLP

Formato:

```text
$112.182.200
```

Reglas:

- usar punto como separador de miles;
- no usar decimales si no son necesarios;
- al exportar, los montos deben mantenerse como números cuando sea posible.

### 16.2 Fechas

Formato visible recomendado:

```text
dd/mm/aaaa
```

Formato técnico interno recomendado:

```text
aaaa-mm-dd
```

### 16.3 Horas

Formato:

```text
HH:MM
```

Ejemplo:

```text
22:51
```

---

## 17. Validación de duplicados

Antes de insertar registros en Neon.tech:

1. calcular ID único;
2. consultar si ya existe;
3. si existe, omitir o actualizar según regla del módulo;
4. registrar cantidad de duplicados;
5. informar al usuario.

Regla base: no insertar duplicados silenciosamente.

---

## 18. Reglas para errores de usuario

Mensajes sugeridos:

| Caso | Mensaje sugerido |
|---|---|
| Hoja no encontrada | `No se encontró la hoja requerida en el archivo.` |
| Encabezado incorrecto | `El archivo no tiene el formato esperado.` |
| Columna faltante | `Falta una columna obligatoria: <nombre_columna>.` |
| Archivo vacío | `El archivo no contiene registros para procesar.` |
| Duplicados | `Se omitieron registros duplicados ya cargados anteriormente.` |
| Error de BD | `No fue posible guardar la información. Intente nuevamente o contacte al administrador.` |

---

## 19. Reglas para la IA

Cuando la IA trabaje en reglas funcionales:

1. Debe revisar este archivo antes de modificar código.
2. No debe cambiar el cálculo de Jornada sin confirmación.
3. No debe inventar columnas de Excel.
4. No debe modificar ID único sin revisar el módulo afectado.
5. Debe mantener separadas las reglas de Getnet, Premios, COMPS y CoinIn.
6. Si una regla está marcada como pendiente, debe preguntar antes de implementarla.
7. Si el usuario entrega una captura o Excel nuevo, debe actualizar este documento con la regla confirmada.
8. Debe evitar que un cambio en un módulo afecte otros módulos sin necesidad.

---

## 20. Pendientes de confirmación

| Tema | Estado |
|---|---|
| Tratamiento exacto de registros entre 08:00 y 09:59 | Confirmado (§3.2): cerrado; las 09 h son del mismo día |
| Columnas definitivas de COMPS | Definidas por la carga implementada (§11.2) |
| Fórmula definitiva de ID único para COMPS | Consumo Id (§11.2) |
| Columnas definitivas de CoinIn | Definidas por la carga implementada (§12.3) |
| Regla exacta de CoinIn Cero | Implementada (§12.4); pendiente si genera alertas |
| Objetivo final del módulo Control | Pendiente |
| Roles y permisos definitivos | Pendiente (hoy: usuario y administrador) |
| Si `Exportar a Excel` exporta siempre vista filtrada o tendrá doble opción | Implementado: exporta filtrado; sin año ni mes exporta todo previa confirmación (§5.2) |
| Categorías de margen por defecto: ¿reaparecen si un admin las borra? | Pendiente (hoy sí reaparecen al reiniciar; ver DESARROLLO §18.4) |

---

## 21. Regla final funcional

SGOS debe priorizar datos limpios, trazables y no duplicados.

Cada carga debe permitir saber:

- qué archivo se cargó;
- cuándo se cargó;
- qué usuario lo cargó;
- cuántos registros se leyeron;
- cuántos se guardaron;
- cuántos fueron duplicados;
- cuántos tuvieron error;
- hasta qué Jornada llegó la información.
