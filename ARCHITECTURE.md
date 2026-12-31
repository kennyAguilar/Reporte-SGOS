# SGOS — ARCHITECTURE.md

Arquitectura técnica del **Sistema de Gestión de Operaciones de Slots (SGOS)**.

**Alcance de este documento:** definir cómo está construido el proyecto, cómo debe organizarse el código y cómo deben separarse los módulos.  
**No contiene:** decisiones visuales detalladas ni reglas de negocio específicas de Excel.

---

## 1. Stack tecnológico oficial

SGOS se construye con el siguiente stack:

| Capa | Tecnología | Uso |
|---|---|---|
| Backend | Flask + Python | Servidor web, rutas, procesamiento de archivos y lógica de aplicación |
| Base de datos | Neon.tech / PostgreSQL | Persistencia principal de datos procesados |
| Frontend | HTML + Jinja2 + CSS | Vistas renderizadas desde Flask |
| Diseño UI | Carbon Design System v11 | Sistema visual base |
| Tema visual | Gray 100 / Dark Theme | Interfaz oscura para dashboards |
| Procesamiento de Excel | Python + Pandas / OpenPyXL | Lectura, normalización y validación de archivos Excel |
| Producción recomendada | Seenode | Plataforma principal de despliegue |
| Respaldo / pruebas | Render | Alternativa de despliegue o entorno de respaldo |

Importante: **Carbon Design System no es Material Design**. La referencia visual oficial del proyecto es Carbon Design System.

---

## 2. Separación entre documentos del proyecto

| Documento | Responsabilidad |
|---|---|
| `DESIGN.md` | Diseño visual, pantallas, colores, layout, componentes y comportamiento UI |
| `ARCHITECTURE.md` | Stack, estructura del código, módulos, Blueprints, conexión a BD y despliegue |
| `FUNCTIONAL_RULES.md` | Reglas de negocio: Excel, Jornada, ID único, filtros, módulos y validaciones |

La IA debe revisar el documento correcto según la tarea solicitada.

---

## 3. Principio principal de arquitectura

El archivo `app.py` **no debe concentrar toda la lógica del sistema**.

`app.py` debe funcionar como punto de entrada de Flask y debe encargarse principalmente de:

- crear la aplicación Flask;
- cargar configuración;
- registrar Blueprints;
- inicializar extensiones;
- definir manejadores globales de error si corresponde;
- arrancar la aplicación en desarrollo local.

La lógica de cada módulo debe vivir en archivos separados.

---

## 4. Estructura recomendada del proyecto

```text
sgos/
│
├── app.py                          # Punto de entrada principal
├── config.py                       # Configuración general y variables de entorno
├── requirements.txt                # Dependencias del proyecto
├── .env.example                    # Ejemplo de variables necesarias, sin claves reales
│
├── core/
│   ├── __init__.py
│   ├── database.py                 # Conexión a Neon.tech / PostgreSQL
│   ├── auth.py                     # Login, sesión y autorización
│   ├── errors.py                   # Manejo centralizado de errores
│   └── utils.py                    # Utilidades compartidas
│
├── modules/
│   ├── __init__.py
│   ├── home.py                     # Home / Resumen principal
│   ├── getnet.py                   # Rutas y lógica del módulo Getnet
│   ├── premios.py                  # Rutas y lógica del módulo Premios
│   ├── comps.py                    # Rutas y lógica del módulo COMPS
│   ├── coinin.py                   # Rutas y lógica del módulo CoinIn / CoinIn Cero
│   ├── analisis.py                 # Análisis general
│   ├── control.py                  # Control operativo / diferencias / validaciones
│   └── usuarios.py                 # Usuarios y roles, si aplica
│
├── services/
│   ├── __init__.py
│   ├── excel_service.py            # Lectura y validación común de Excel
│   ├── export_service.py           # Exportaciones a Excel
│   ├── getnet_service.py           # Tratamiento específico de Getnet
│   ├── premios_service.py          # Tratamiento específico de Premios
│   ├── comps_service.py            # Tratamiento específico de COMPS
│   └── coinin_service.py           # Tratamiento específico de CoinIn
│
├── repositories/
│   ├── __init__.py
│   ├── getnet_repository.py        # Consultas SQL de Getnet
│   ├── premios_repository.py       # Consultas SQL de Premios
│   ├── comps_repository.py         # Consultas SQL de COMPS
│   └── coinin_repository.py        # Consultas SQL de CoinIn
│
├── templates/
│   ├── base.html                   # Layout base con header y filtros
│   ├── login.html                  # Login
│   ├── home.html                   # Resumen principal
│   ├── getnet.html                 # Vista Getnet
│   ├── premios.html                # Vista Premios
│   ├── comps.html                  # Vista COMPS
│   ├── coinin.html                 # Vista CoinIn / CoinIn Cero
│   └── errors/
│       ├── 404.html
│       └── 500.html
│
├── static/
│   ├── css/
│   │   ├── base.css
│   │   ├── carbon-theme.css
│   │   ├── login.css
│   │   ├── dashboard.css
│   │   └── tables.css
│   ├── js/
│   │   ├── filters.js              # Abrir/cerrar filtros globales
│   │   ├── upload.js               # Flujo de carga Excel
│   │   └── dashboard.js
│   └── img/
│
└── tests/
    ├── test_getnet.py
    ├── test_premios.py
    ├── test_comps.py
    └── test_functional_rules.py
```

Esta estructura puede simplificarse al inicio, pero la regla obligatoria es mantener `app.py` liviano.

---

## 5. Rol de `app.py`

Ejemplo recomendado:

```python
from flask import Flask
from config import Config

from modules.home import home_bp
from modules.getnet import getnet_bp
from modules.premios import premios_bp
from modules.comps import comps_bp
from modules.coinin import coinin_bp
from modules.analisis import analisis_bp
from modules.control import control_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    app.register_blueprint(home_bp)
    app.register_blueprint(getnet_bp)
    app.register_blueprint(premios_bp)
    app.register_blueprint(comps_bp)
    app.register_blueprint(coinin_bp)
    app.register_blueprint(analisis_bp)
    app.register_blueprint(control_bp)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
```

Regla: si `app.py` crece demasiado, se debe mover código al módulo correspondiente.

---

## 6. Uso de Blueprints

Cada módulo funcional debe tener su propio Blueprint.

Ejemplo para Getnet:

```python
from flask import Blueprint, render_template, request

getnet_bp = Blueprint("getnet", __name__, url_prefix="/getnet")


@getnet_bp.route("/")
def index():
    return render_template("getnet.html")
```

Rutas sugeridas:

| Módulo | Blueprint | Prefix |
|---|---|---|
| Home | `home_bp` | `/` |
| Getnet | `getnet_bp` | `/getnet` |
| Premios | `premios_bp` | `/premios` |
| COMPS | `comps_bp` | `/comps` |
| CoinIn | `coinin_bp` | `/coinin` |
| Análisis general | `analisis_bp` | `/analisis-general` |
| Control | `control_bp` | `/control` |
| Usuarios | `usuarios_bp` | `/usuarios` |

---

## 7. Separación por capas

Para evitar archivos extensos, cada módulo debe separar responsabilidades.

### 7.1 Rutas / Blueprints

Responsables de:

- recibir requests;
- leer parámetros de filtros;
- llamar servicios;
- renderizar templates;
- devolver respuestas o redirecciones.

No deben contener procesamiento pesado de Excel ni SQL complejo.

Los filtros del panel (año, mes, nombre...) se leen **siempre** con
`core/filtros.py` (`leer_filtros()`, que los valida) y la lista de meses es
`core.filtros.MESES`; no se copian en cada módulo.

### 7.2 Services

Responsables de:

- procesamiento de Excel;
- limpieza de datos;
- cálculo de Jornada;
- validación de columnas;
- generación de ID único;
- reglas de negocio;
- preparación de datos para guardar o mostrar.

### 7.3 Repositories

Responsables de:

- consultas SQL;
- inserts, updates y selects;
- búsqueda por filtros;
- consultas de KPIs;
- acceso a Neon.tech / PostgreSQL.

Un fragmento de SQL que expresa una regla de negocio usada por varios
repositorios (por ejemplo, excluir asistentes inactivos) se define una sola
vez en `repositories/filtros_sql.py`. Dos copias de la misma regla terminan
divergiendo y las pantallas muestran cifras distintas.

### 7.4 Templates

Responsables de:

- estructura HTML;
- mostrar datos recibidos;
- reutilizar `base.html`;
- no contener lógica pesada.

### 7.5 Static

Responsables de:

- CSS;
- JavaScript de interacción visual;
- comportamiento del panel de filtros;
- assets.

---

## 8. Conexión a Neon.tech / PostgreSQL

La conexión debe centralizarse en `core/database.py`.

Reglas:

- usar `DATABASE_URL` desde variable de entorno;
- no escribir contraseñas reales en el código;
- no subir `.env` al repositorio;
- usar `.env.example` solo como referencia;
- cerrar conexiones correctamente;
- manejar errores de conexión con mensajes claros.

Abrir una conexión a Neon cuesta ~850 ms (TLS + autenticación) y una
consulta ~100 ms, así que **no se abre una conexión por consulta**:

- dentro de una petición, `get_connection()` entrega siempre la misma
  conexión; el `conn.close()` de cada función hace rollback de lo no
  confirmado y la deja libre para la siguiente;
- al terminar la petición (`teardown_appcontext`) la conexión vuelve a un pool
  pequeño del proceso (`DB_POOL_MAX`), que la verifica con `SELECT 1` si
  estuvo inactiva más de 30 s y la renueva a los 30 min;
- fuera de una petición (arranque, scripts) se abre una conexión normal.

Los repositorios usan siempre el mismo patrón:

```python
conn = get_connection()
try:
    with conn.cursor() as cur:
        cur.execute(...)
    conn.commit()          # solo si escribe
finally:
    conn.close()
```

Otras reglas de rendimiento:

- filtrar por fecha con rangos (`agregar_periodo` en
  `repositories/filtros_sql.py`), no con `EXTRACT(YEAR FROM col) = ...`, para
  que PostgreSQL use el índice;
- inserciones masivas con `execute_values(..., page_size=LOTE_INSERCION)`;
- el DDL (`ensure_*_schema`) se ejecuta al arrancar o al cargar un Excel,
  nunca al mostrar una página.

---

## 9. Variables de entorno

Variables que lee la aplicación (`config.py`, `app.py`, `core/database.py`):

```text
# Obligatorias
FLASK_ENV=production            # development activa DEBUG
SECRET_KEY=change-me            # firma la cookie de sesión y la huella de contraseña
DATABASE_URL=postgresql://...
APP_NAME=SGOS

# Seguridad (opcionales, con su valor por defecto)
SESSION_LIFETIME_HOURS=12       # horas sin actividad hasta cerrar la sesión
SESSION_COOKIE_SECURE=          # vacío = true en producción, false en desarrollo
MAX_CONTENT_LENGTH_MB=20        # tamaño máximo de un Excel subido (413 si se supera)
CSP_MODO=enforce                # enforce | report | off

# Operación (opcional)
LOG_LEVEL=INFO                  # INFO | WARNING | ERROR (core/logs.py)
HOST=0.0.0.0                    # solo `python app.py`; 127.0.0.1 activa el depurador
DB_POOL_MAX=4                   # conexiones inactivas por proceso (core/database.py)
```

Los Excel se procesan en memoria: no hay carpeta de cargas (`UPLOAD_FOLDER`
no se usa).

Reglas:

- `SECRET_KEY` debe ser distinta en producción; cambiarla cierra todas las
  sesiones abiertas;
- `DATABASE_URL` nunca debe exponerse en el frontend;
- los archivos `.env` reales no se deben subir a GitHub;
- los ambientes Seenode y Render deben tener sus propias variables.

---

## 10. Despliegue

### 10.1 Seenode

Se considera el ambiente recomendado para producción.

Uso:

- versión oficial para operación;
- conexión principal a Neon.tech;
- procesamiento de archivos Excel;
- acceso de usuarios reales.

### 10.2 Render

Se puede mantener como respaldo, pruebas o alternativa.

Uso:

- validación de cambios;
- pruebas previas;
- ambiente secundario.

Regla importante: no mantener dos versiones productivas activas sin control, porque puede generar confusión de datos y usuarios.

### 10.3 Desarrollo local

Uso:

- pruebas con Flask;
- validación de módulos;
- revisión de cambios antes del despliegue.

---

## 11. Flujo general de carga de Excel

Flujo recomendado:

```text
Usuario inicia sesión
        ↓
Selecciona módulo o Cargar Excel
        ↓
Sube archivo Excel
        ↓
El sistema valida extensión y tamaño
        ↓
El service correspondiente lee el archivo
        ↓
Se validan hojas y encabezados
        ↓
Se normalizan columnas
        ↓
Se calcula Jornada e ID único si corresponde
        ↓
Se detectan duplicados
        ↓
Se inserta o actualiza en Neon.tech
        ↓
Se muestra resumen de carga
        ↓
Home / módulo actualiza KPIs
```

---

## 12. Autenticación y sesiones

Reglas base:

- login requerido para acceder al sistema;
- usuario visible en header;
- cerrar sesión desde botón `Salir`;
- proteger rutas internas con sesión;
- no mostrar datos si no hay sesión activa.

Implementación actual (detalle en DESARROLLO.md §14):

- `core/auth.py`: `login_required` revalida al usuario contra la base como
  máximo cada 60 s y `admin_required` en cada petición; se cierra la sesión
  de usuarios eliminados, desactivados o con la contraseña cambiada.
- `core/limite_login.py`: bloqueo por usuario tras 5 intentos fallidos.
- `core/csrf.py` + `core/seguridad.py`: token CSRF en todo POST, cabeceras de
  seguridad (CSP sin scripts en línea, HSTS…) y páginas de error 400/413/503.

Roles sugeridos:

| Rol | Permisos |
|---|---|
| Administrador | Cargar Excel, exportar, gestionar usuarios, ver todo |
| Operador | Cargar y consultar módulos permitidos |
| Consulta | Ver dashboards y exportar si se permite |

Los roles definitivos deben confirmarse antes de implementarlos.

---

## 13. Exportación a Excel

La exportación está centralizada en tres piezas (no hay carpeta `services/`):

- `repositories/exportar_repository.py`: qué columnas exporta cada módulo;
  reutiliza el `_where` del repositorio del módulo, así que el Excel trae
  exactamente lo que cuentan sus pantallas;
- `core/excel.py`: `generar_xlsx()` con openpyxl en modo `write_only`;
- `modules/exportar.py`: la ruta `/exportar/<módulo>` y `url_exportacion()`,
  que el header usa para armar el botón con los filtros activos.

Reglas técnicas:

- no duplicar lógica de exportación en cada módulo;
- reutilizar filtros aplicados;
- usar nombres de archivo claros;
- generar archivos temporales seguros;
- evitar guardar archivos exportados permanentemente si no es necesario.

---

## 14. Manejo de errores

Errores esperados:

- archivo inválido;
- hoja no encontrada;
- encabezado incorrecto;
- columna faltante;
- duplicados;
- error de conexión a base de datos;
- sesión expirada;
- error de permisos.

Reglas:

- los errores técnicos se registran en logs;
- el usuario ve mensajes claros y breves;
- no mostrar trazas internas de Python en producción;
- cada módulo debe indicar qué archivo o columna generó el problema.

Implementación (detalle en DESARROLLO.md §15):

- `core/logs.py` configura un único handler a stderr (lo que muestra el panel
  de Seenode/Render), con nivel `LOG_LEVEL`. Cada módulo usa
  `logging.getLogger(__name__)` o `current_app.logger`.
- `core/consultas.py` (`consulta_segura`, importada como `_safe` en las
  vistas): si una consulta falla, la sección queda vacía y el error va al log
  con su traza. **Nunca** `except Exception: pass`: como mínimo
  `logger.exception(...)`.
- Se registran inicios de sesión, cargas (resumen y rechazos) y cada cambio
  en Configuración con el usuario que lo hizo; nunca contraseñas ni hashes.

---

## 15. Convenciones para la IA

Cuando la IA modifique el proyecto:

1. No debe convertir `app.py` en un archivo gigante.
2. Debe modificar solo el módulo relacionado con la tarea.
3. Debe evitar tocar Getnet si el cambio solicitado es de Premios, salvo que sea una utilidad compartida.
4. Debe poner funciones comunes en `services/` o `core/`.
5. Debe consultar `FUNCTIONAL_RULES.md` antes de cambiar columnas, Jornada o ID único.
6. Debe consultar `DESIGN.md` antes de cambiar pantallas, colores, layout o filtros.
7. Debe mantener nombres claros y consistentes.
8. Debe evitar duplicar funciones de lectura de Excel.
9. Debe separar rutas, servicios y consultas de base de datos.
10. Debe dejar comentarios solo donde ayuden a entender reglas importantes.

---

## 16. Convenciones de nombres

| Elemento | Convención | Ejemplo |
|---|---|---|
| Archivos Python | snake_case | `getnet_service.py` |
| Blueprints | snake_case + `_bp` | `getnet_bp` |
| Templates | snake_case | `analisis_general.html` |
| CSS | kebab-case o módulo | `dashboard.css` |
| Funciones | snake_case | `calcular_jornada()` |
| Variables | snake_case | `fecha_jornada` |
| Tablas BD | snake_case | `getnet_operaciones` |

---

## 17. Regla final de arquitectura

SGOS debe crecer por módulos, no por acumulación dentro de `app.py`.

La arquitectura debe permitir que una persona o una IA trabaje en:

- Getnet sin romper Premios;
- Premios sin romper COMPS;
- COMPS sin romper CoinIn;
- diseño visual sin tocar reglas de negocio;
- reglas de negocio sin alterar el layout.
