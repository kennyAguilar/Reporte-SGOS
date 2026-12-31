# SGOS — Sistema de Gestión de Operaciones de Slots

Aplicación web interna para procesar, analizar y visualizar reportes de operaciones de slots desde archivos Excel, con dashboards en tiempo real.

## Stack tecnológico

| Capa | Tecnología |
|---|---|
| Backend | Python 3.12 + Flask 3.1 |
| Base de datos | PostgreSQL en [Neon.tech](https://neon.tech) |
| Driver BD | psycopg2-binary |
| Autenticación | Sesiones Flask + Werkzeug (scrypt; los hashes antiguos pbkdf2:sha256 siguen siendo válidos) |
| Frontend | Carbon Design System v11 — tema Gray 100 |

## Estructura del proyecto

```
.
├── app.py                      # Punto de entrada, factory create_app()
├── config.py                   # Configuración (SECRET_KEY, DATABASE_URL, etc.)
├── wsgi.py                     # Entrada para gunicorn
├── core/
│   ├── auth.py                 # login_required, admin_required (revalidan la sesión contra la BD), current_user()
│   ├── csrf.py                 # Protección CSRF (token en sesión + before_request)
│   ├── seguridad.py            # Cabeceras HTTP (CSP, HSTS…) y páginas de error 400/413/503
│   ├── limite_login.py         # Bloqueo tras 5 intentos de login fallidos
│   ├── logs.py                 # Configuración del logging (stderr, LOG_LEVEL)
│   ├── consultas.py            # consulta_segura(): la consulta falla -> sección vacía + log
│   ├── filtros.py              # MESES, leer_filtros() y "Filas totales": filtros de la URL validados
│   ├── database.py             # get_connection(): una conexión por petición + pool (Neon)
│   ├── excel.py                # generar_xlsx(): archivos de "Exportar a Excel"
│   ├── formato.py              # Helpers de formato (pesos, fechas)
│   └── sgos_parse.py           # Limpieza y normalización de Excel
├── modules/                    # Blueprints (rutas)
│   ├── auth.py                 # /login, /logout, /mi-contrasena
│   ├── home.py                 # / (Resumen: alertas, último mes por módulo, estado de carga)
│   ├── getnet.py               # /getnet (dashboard, histórico, record, rendimiento)
│   ├── premios.py              # /premios (dashboard, histórico, record, rendimiento)
│   ├── asistentes.py           # /asistentes (rendimiento combinado Getnet + Premios)
│   ├── comps.py                # /comps (dashboard, histórico, entrega por jefatura)
│   ├── coinin.py               # /coinin/mda y /coinin/mdj (dashboard, histórico)
│   ├── coinin_cero.py          # /coinin-cero (dashboard, detalle)
│   ├── analisis.py             # /analisis/<área> (comparativa, productos)
│   ├── upload.py               # /upload, /upload/premios, /upload/comps, /upload/coinin/mda, /upload/mesas
│   ├── exportar.py             # /exportar/<módulo> (Exportar a Excel)
│   └── config.py               # /configuracion (admin: slots, usuarios, jefaturas, categorías)
├── repositories/               # SQL (una función por consulta)
│   ├── usuarios_repository.py
│   ├── getnet_repository.py
│   ├── premios_repository.py
│   ├── asistentes_repository.py
│   ├── comps_repository.py
│   ├── coinin_repository.py    # Coin In MDA (tabla coinin)
│   ├── mesas_repository.py     # Coin In MDJ (tabla mesas)
│   ├── coinin_cero_repository.py
│   ├── analisis_repository.py
│   ├── home_repository.py
│   ├── upload_repository.py
│   ├── config_repository.py
│   ├── exportar_repository.py  # Columnas que exporta cada módulo
│   └── filtros_sql.py          # FILTRO_ACTIVOS, FILTRO_CON_ASISTENTE, agregar_periodo()
├── templates/
│   ├── base.html, login.html, home.html, mi_password.html
│   ├── upload*.html            # Una página de carga por módulo
│   ├── getnet/, premios/       # dashboard, historico, record, rendimiento, _submenu
│   ├── asistentes/             # rendimiento
│   ├── comps/                  # dashboard, historico, entrega
│   ├── coinin/                 # dashboard, historico, _submenu
│   ├── coinin_cero/            # dashboard, detalle, _aviso, _submenu
│   ├── analisis/               # comparativa, productos, _submenu
│   ├── config/                 # index
│   ├── partials/               # _header.html (Cargar / Exportar), _filters.html
│   └── errors/                 # 404, 500, error.html (400 / 413 / 503)
├── static/
│   ├── css/                    # carbon-theme, base, dashboard, getnet, comps, config, upload, login
│   └── js/
│       ├── charts.js           # Gráficos (Chart.js, en vendor/)
│       ├── filters.js          # Panel de filtros y confirmación de "Exportar a Excel"
│       ├── tables.js, comps.js, config.js, login.js
│       └── upload.js           # Avisa antes de subir un Excel que supera el máximo
├── db/
│   └── schema.sql              # Esquema completo de la base (las 10 tablas)
├── tests/                      # Pruebas automáticas (unittest, sin tocar la base real)
├── set_password.py             # Utilidad: restablecer contraseña de usuario
├── normalizar_ids_premios.py   # Utilidad: quitar el ".0" de los id_unico de Premios
├── requirements.txt
├── .env.example
└── .gitignore
```

## Instalación y arranque

### 1. Clonar el repositorio

```bash
git clone https://github.com/kennyAguilar/Reporte-SGOS.git
cd Reporte-SGOS
```

### 2. Crear entorno virtual

> **Windows** — usar `py -3.12` (no el `python` del PATH si usas Inkscape u otras herramientas que incluyen Python en el PATH).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

### 3. Configurar variables de entorno

Copia `.env.example` a `.env` y completa los valores:

```powershell
Copy-Item .env.example .env
```

```env
DATABASE_URL=postgresql://usuario:password@host/dbname?sslmode=require
SECRET_KEY=tu-clave-secreta-aleatoria
APP_NAME=SGOS
FLASK_ENV=development
```

Variables opcionales de seguridad (con su valor por defecto; ver `.env.example`):

| Variable | Por defecto | Qué hace |
|---|---|---|
| `SESSION_LIFETIME_HOURS` | `12` | Horas sin actividad tras las que se cierra la sesión |
| `SESSION_COOKIE_SECURE` | `false` en desarrollo, `true` en producción | Cookie de sesión solo por HTTPS |
| `MAX_CONTENT_LENGTH_MB` | `20` | Tamaño máximo de un Excel subido |
| `CSP_MODO` | `enforce` | `enforce` / `report` / `off` para la Content-Security-Policy |
| `HOST` | `0.0.0.0` | Dónde escucha `python app.py` (solo desarrollo) |
| `LOG_LEVEL` | `INFO` | Detalle del log: `INFO`, `WARNING` o `ERROR` |

### 4. Arrancar el servidor

```powershell
.\.venv\Scripts\python.exe app.py
```

El servidor quedará disponible en:
- Local: `http://127.0.0.1:5000`
- Red LAN: `http://<tu-ip-local>:5000`

En modo desarrollo la recarga automática está activa, pero el depurador
interactivo de Werkzeug (que permite ejecutar código desde el navegador) solo
se activa si escuchas únicamente en tu equipo:

```powershell
$env:HOST = "127.0.0.1"; .\.venv\Scripts\python.exe app.py
```

## Seguridad

- **Sesión**: cookie firmada `HttpOnly`, `SameSite=Lax` y `Secure` en
  producción. Se cierra tras `SESSION_LIFETIME_HOURS` sin actividad.
- **Sesiones abiertas**: las páginas vuelven a consultar al usuario en la base
  (como máximo cada 60 s; las de administración, siempre). Si fue eliminado o
  desactivado, o si su contraseña cambió, su sesión se cierra; el rol de
  administrador se toma de la base. Quien cambia su propia contraseña sigue
  conectado en ese equipo y se cierran sus sesiones en los demás.
- **Intentos de login**: 5 fallos en 15 minutos bloquean ese nombre de usuario
  durante 15 minutos. El contador vive en memoria y se reinicia con cada
  deploy.
- **CSRF**: todo POST exige el token `_csrf_token`; si falta o expiró se
  muestra la página "Formulario expirado".
- **Cabeceras**: Content-Security-Policy (con nonce y los orígenes de
  Cloudflare Rocket Loader / Web Analytics), `X-Content-Type-Options`,
  `X-Frame-Options: DENY`, `Referrer-Policy` y HSTS fuera de desarrollo.
- **Cargas**: un Excel mayor que `MAX_CONTENT_LENGTH_MB` se rechaza (413) sin
  leerlo entero; el navegador avisa antes de subirlo.
- **Errores de base de datos**: el usuario ve un mensaje genérico y el detalle
  va al log del servidor.
- **Contraseñas**: hash scrypt de Werkzeug para las nuevas; las antiguas
  pbkdf2:sha256 siguen funcionando y pasan a scrypt cuando se cambian.

> Al desplegar este cambio todos los usuarios deben iniciar sesión una vez más
> (las sesiones anteriores no tienen la huella de contraseña). Si la CSP
> bloqueara algo en producción (errores en la consola del navegador), define
> `CSP_MODO=report` en las variables de entorno de Seenode (y de Render si se
> usa) mientras se corrige.

## Base de datos

La aplicación usa Neon.tech (PostgreSQL serverless). La tabla principal de usuarios es `public.users`:

| Columna | Tipo | Descripción |
|---|---|---|
| id | serial PK | Identificador |
| username | text | Nombre de usuario |
| password_hash | text | Hash Werkzeug (scrypt; los antiguos, pbkdf2:sha256) |
| is_admin | boolean | Rol administrador |
| activo | boolean | Si es `false` no puede iniciar sesión y sus sesiones abiertas se cierran |
| created_at | timestamptz | Fecha de creación |
| last_login_at | timestamptz | Último ingreso |

### Restablecer contraseña de un usuario

```powershell
.\.venv\Scripts\python.exe set_password.py
```

### Normalizar los id_unico de Premios

Hasta el 31-12-2026 algunos `id_unico` de Premios se guardaban como
`123456.0`, lo que permitía duplicados (ver DESARROLLO.md §11.1). Sin
argumentos el script **solo informa**; con `--aplicar` corrige, pidiendo
confirmación:

```powershell
.\.venv\Scripts\python.exe normalizar_ids_premios.py
.\.venv\Scripts\python.exe normalizar_ids_premios.py --aplicar
```

### Recrear la base desde cero

[db/schema.sql](db/schema.sql) tiene las 10 tablas tal como están en
producción. Solo crea lo que falta (no borra ni modifica datos):

```powershell
psql $env:DATABASE_URL -f db/schema.sql
```

## Logs

La app escribe en la salida de errores, que es lo que muestra el panel de
**Logs** del servicio en Seenode (o la terminal en desarrollo):

```text
2026-12-31 10:00:37 INFO [app] Login: 'ana' inició sesión
2026-12-31 10:02:11 INFO [app] Carga premios: archivo='mar.xlsx' usuario='ana' procesados=812 insertados=812 duplicados=0 filas_con_error=0
2026-12-31 10:05:40 INFO [modules.config] Configuración: 'admin' — Usuario «pedro» desactivado.
2026-12-31 10:06:02 ERROR [core.consultas] Falló la consulta repositories.getnet_repository.get_kpis (+ traza)
```

- **INFO**: inicios y cierres de sesión, cargas de Excel y cada cambio en
  Configuración (quién hizo qué).
- **WARNING**: logins fallidos o bloqueados, cargas rechazadas y filas omitidas.
- **ERROR**: consultas o guardados que fallaron, con su traza completa.

Nunca se registran contraseñas ni hashes. Para ver menos detalle, define
`LOG_LEVEL=WARNING`.

## Dependencias

`requirements.txt` fija **versiones exactas** (pandas 2.3.3, numpy 2.4.6,
psycopg2-binary 2.9.13…), todas con paquetes para Python 3.12, 3.13 y 3.14.
Para actualizar una: cámbiala ahí, instálala en `.venv` y corre las pruebas
antes de desplegar.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -v
```

No necesitan base de datos: vacían `DATABASE_URL`, bloquean la conexión real y
reemplazan los repositorios por dobles en memoria.

## Módulos planificados

| Módulo | Estado |
|---|---|
| Login / Sesión | ✅ Implementado |
| Home / Resumen — panel de control (alertas de rezago, último mes por módulo con Δ, tendencia, estado de carga) | ✅ Implementado |
| Getnet — Carga de Excel | ✅ Implementado |
| Getnet — Dashboard (KPIs con Δ mensual + gráficos + mapa de calor + donut formas de pago) | ✅ Implementado |
| Getnet — Histórico (resumen mensual con Δ, operaciones por hora) | ✅ Implementado |
| Getnet — Record Asistentes (podio, resumen operativo, transacciones, total acumulado) | ✅ Implementado |
| Getnet — Rendimiento (evaluación por asistente: prom./jornada, índice vs equipo, tendencia) | ✅ Implementado |
| Configuración (slots, usuarios con roles/estado, jefaturas, categorías — solo admin) | ✅ Implementado |
| Mi contraseña (cualquier usuario) + protección CSRF en todos los formularios | ✅ Implementado |
| Premios — Carga de Excel | ✅ Implementado |
| Premios — Dashboard (KPIs con Δ mensual + 5 gráficos + filtro por tipo de pago HP) | ✅ Implementado |
| Premios — Histórico (resumen mensual con Δ y ticket, operaciones por hora, conteo anual) | ✅ Implementado |
| Premios — Record Asistentes (podio, resumen por tipo, transacciones, acumulado) | ✅ Implementado |
| Premios — Rendimiento (evaluación por asistente: prom./jornada, índice vs equipo, tendencia) | ✅ Implementado |
| Asistentes — Rendimiento combinado Getnet + Premios (solo cantidades, podio, Top 10 apilado) | ✅ Implementado |
| Comps — Carga de Excel (solo estado QUEMADO; rellena Jefaturas) | ✅ Implementado |
| Comps — Dashboard, Histórico y Entrega por jefatura | ✅ Implementado |
| Coin In MDA — Carga, Dashboard e Histórico (tabla `coinin`) | ✅ Implementado |
| Coin In MDJ (Mesas, "Traking SGOS") — Carga, Dashboard e Histórico (tabla `mesas`) | ✅ Implementado |
| Coin In Cero — cortesías a jugadores sin juego esa jornada (cruce Comps × Coin In × Premios) | ✅ Implementado |
| Análisis general — Comps vs Coin In por área (MDA / MDJ / MRK / Todos) y preferencias de productos | ✅ Implementado |
| Exportar a Excel (registros del módulo con los filtros activos, máx. 50.000 filas) | ✅ Implementado |
| Filas totales (interruptor del panel de filtros: muestra u oculta las filas de total) | ✅ Implementado |
| Control | 📋 Pendiente de definir (FUNCTIONAL_RULES §14) |

