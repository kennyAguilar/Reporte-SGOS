-- =============================================================================
-- SGOS — Esquema completo de la base de datos (PostgreSQL / Neon)
-- =============================================================================
-- Copia FIEL de lo que existe en producción, leída del catálogo de PostgreSQL
-- el 31-12-2026 (PostgreSQL 17, solo lectura). Sirve para:
--   * recrear la base desde cero (otro proyecto de Neon, una base local de
--     pruebas, un desastre);
--   * saber qué columnas e índices existen sin entrar a Neon.
--
-- Uso (crea solo lo que falte; no borra ni modifica datos):
--     psql "$DATABASE_URL" -f db/schema.sql
--
-- Las tablas auxiliares (premios, comps, coinin, mesas, slot_attendants,
-- jefaturas, categorias_margen) además las crea la app al arrancar con sus
-- funciones ensure_*_schema(). getnet, users y upload_log SOLO están aquí.
--
-- Si cambias una tabla en Neon (o en un ensure_*_schema), actualiza también
-- este archivo.
--
-- Primer usuario administrador tras crear la base (luego, la contraseña con
-- set_password.py, que genera el hash):
--     INSERT INTO users (username, password_hash, is_admin)
--     VALUES ('admin', 'pendiente', true);
--     .\.venv\Scripts\python.exe set_password.py
-- =============================================================================


-- --- Usuarios y auditoría -----------------------------------------------------

-- Usuarios del sistema. password_hash: hash de Werkzeug (scrypt; los antiguos
-- pbkdf2:sha256 siguen siendo válidos). activo = false impide el ingreso y
-- cierra sus sesiones abiertas (core/auth.py).
CREATE TABLE IF NOT EXISTS users (
    id              serial PRIMARY KEY,
    username        varchar(100) NOT NULL UNIQUE,
    password_hash   varchar(255) NOT NULL,
    is_admin        boolean      NOT NULL DEFAULT false,
    created_at      timestamp    NOT NULL DEFAULT now(),
    last_login_at   timestamp,
    activo          boolean      NOT NULL DEFAULT true
);
-- El UNIQUE de username ya crea el índice users_username_key. Producción tenía
-- además idx_users_username, idéntico (doble mantenimiento en cada escritura,
-- sin ningún beneficio). Para quitarlo (no afecta datos):
--   DROP INDEX IF EXISTS idx_users_username;

-- Una fila por cada carga de Excel (modules/upload.py, _registrar_carga).
CREATE TABLE IF NOT EXISTS upload_log (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    tipo            varchar(50)  NOT NULL,  -- getnet, premios, comps, coinin_mda, mesas
    archivo         text         NOT NULL,
    usuario         varchar(100) NOT NULL,
    rows_total      integer,
    rows_inserted   integer,
    rows_skipped    integer,
    uploaded_at     timestamptz  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_upload_log_uploaded ON upload_log (uploaded_at DESC);


-- --- Datos de los Excel ---------------------------------------------------------
-- id_unico es la clave que evita duplicados al recargar un archivo
-- (INSERT ... ON CONFLICT (id_unico) DO NOTHING). Ver DESARROLLO.md §4.4.

-- Getnet (pagos con tarjeta). El Id Cliente va dentro de id_unico.
CREATE TABLE IF NOT EXISTS getnet (
    id              serial PRIMARY KEY,
    id_unico        text      NOT NULL UNIQUE,
    jornada         date      NOT NULL,
    fecha           timestamp NOT NULL,      -- fecha y hora de la operación
    monto           integer   NOT NULL,
    slot_attendant  text,
    forma_pago      text,
    created_at      timestamp DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_getnet_jornada ON getnet (jornada);

-- Premios (jackpots). id_unico = "ID Mensaje" del Excel.
CREATE TABLE IF NOT EXISTS premios (
    id                   serial PRIMARY KEY,
    id_unico             text      NOT NULL UNIQUE,
    fecha                timestamp NOT NULL,
    jornada              date      NOT NULL, -- regla 10:00 -> 08:00
    maquina              text,
    cliente              text,
    transferencia_final  integer   NOT NULL,
    slot_attendant       text,
    tipo_de_pago         text,
    created_at           timestamp DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_premios_jornada ON premios (jornada);

-- COMPS (cortesías). Solo filas con Estado QUEMADO.
CREATE TABLE IF NOT EXISTS comps (
    id                serial PRIMARY KEY,
    id_unico          text      NOT NULL UNIQUE,
    fecha_real        timestamp NOT NULL,
    fecha_jornada     date      NOT NULL,
    cliente_id        text,                  -- ID de 21 dígitos, como texto
    nombre_cliente    text,
    descripcion_cat   text,
    descripcion_prod  text,
    micros            integer,
    estado            text,
    usuario_id        text,
    nombre            text,
    created_at        timestamp DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_comps_jornada ON comps (fecha_jornada);

-- Coin In MDA: reporte agregado por jugador y Gaming Date.
CREATE TABLE IF NOT EXISTS coinin (
    id            serial PRIMARY KEY,
    id_unico      text NOT NULL UNIQUE,      -- sistema + jornada + player_id
    sistema       text NOT NULL,
    jornada       date NOT NULL,
    player_id     text,                      -- ID de 21 dígitos, como texto
    full_name     text,
    player_level  text,
    coin_in       bigint,
    prom_jugado   bigint,
    total_games   bigint,
    created_at    timestamp DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_coinin_jornada ON coinin (sistema, jornada);

-- Mesas (Coin In MDJ): una fila por SESIÓN. id_cliente '0' = juego sin
-- tarjeta ("Cliente NN"), ver FUNCTIONAL_RULES.md §12.3.1.
CREATE TABLE IF NOT EXISTS mesas (
    id                serial PRIMARY KEY,
    id_unico          text NOT NULL UNIQUE,  -- ID_SESION
    id_sesion         text,
    id_cliente        text,                  -- ID de 21 dígitos, como texto
    nombre            text,
    categoria         text,
    mesa              text,
    juego             text,
    fecha_operacion   date NOT NULL,
    puntos_obtenidos  integer,
    coin_in           bigint,                -- puntos_obtenidos * 1000
    created_at        timestamp DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_mesas_cliente ON mesas (id_cliente);
CREATE INDEX IF NOT EXISTS idx_mesas_fecha ON mesas (fecha_operacion);


-- --- Configuración (pantalla /configuracion) ---------------------------------

-- Asistentes activos/inactivos (los inactivos se excluyen de los reportes).
CREATE TABLE IF NOT EXISTS slot_attendants (
    nombre      text        PRIMARY KEY,
    activo      boolean     NOT NULL DEFAULT true,
    updated_at  timestamptz NOT NULL DEFAULT now()
);

-- Jefaturas para COMPS (se rellenan también desde el Excel de COMPS).
CREATE TABLE IF NOT EXISTS jefaturas (
    id          serial PRIMARY KEY,
    usuario_id  varchar(50)  NOT NULL UNIQUE,
    nombre      varchar(200) NOT NULL,
    area        varchar(100),
    created_at  timestamptz  NOT NULL DEFAULT now(),
    updated_at  timestamptz  NOT NULL DEFAULT now()
);

-- % de margen por categoría de jugador ("Primario" es el factor base).
CREATE TABLE IF NOT EXISTS categorias_margen (
    id          serial PRIMARY KEY,
    categoria   varchar(100) NOT NULL UNIQUE,
    porcentaje  numeric(5,2) NOT NULL DEFAULT 0,
    created_at  timestamptz  NOT NULL DEFAULT now(),
    updated_at  timestamptz  NOT NULL DEFAULT now()
);
