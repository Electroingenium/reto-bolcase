"""Base de datos SQLite del backend.

Tablas:
- mensajes: todo lo que entra (correo, WhatsApp, llamada) tal cual, para no perder nada.
- clientes / proveedores: directorio para saber quién escribe (teléfono, correo).
- solicitudes + solicitud_lineas: peticiones de oferta de los clientes.
- ofertas: una fila por línea ofertada (alternativas de una oferta comparten id_oferta).
- precios_proveedor: a qué precio dejó el proveedor cada producto en cada negociación.
- llamadas: resumen estructurado de las llamadas telefónicas.
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

RUTA_POR_DEFECTO = Path(__file__).resolve().parent.parent / "data" / "bolcase.db"

ESQUEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS mensajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    canal TEXT NOT NULL CHECK (canal IN ('correo', 'whatsapp', 'llamada')),
    id_externo TEXT,
    remitente TEXT NOT NULL,
    asunto TEXT,
    texto TEXT NOT NULL,
    recibido_en TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'pendiente'
        CHECK (estado IN ('pendiente', 'procesado', 'revision', 'descartado', 'error')),
    tipo TEXT,
    extraccion_json TEXT,
    error TEXT,
    UNIQUE (canal, id_externo)
);

CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE,
    nombre TEXT,
    email TEXT,
    telefono TEXT
);

CREATE TABLE IF NOT EXISTS proveedores (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    email TEXT,
    telefono TEXT
);

CREATE TABLE IF NOT EXISTS solicitudes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente TEXT NOT NULL,
    canal TEXT NOT NULL,
    mensaje_id INTEGER REFERENCES mensajes(id),
    fecha TEXT NOT NULL,
    resumen TEXT,
    estado TEXT NOT NULL DEFAULT 'abierta' CHECK (estado IN ('abierta', 'ofertada', 'cerrada'))
);

CREATE TABLE IF NOT EXISTS solicitud_lineas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    solicitud_id INTEGER NOT NULL REFERENCES solicitudes(id) ON DELETE CASCADE,
    medida TEXT NOT NULL,
    medida_key TEXT,
    modelo TEXT,
    marca TEXT,
    cantidad INTEGER
);

CREATE TABLE IF NOT EXISTS ofertas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    id_oferta TEXT NOT NULL,
    solicitud_id INTEGER REFERENCES solicitudes(id),
    cliente TEXT NOT NULL,
    medida TEXT NOT NULL,
    medida_key TEXT,
    modelo TEXT,
    marca TEXT,
    pcompra REAL NOT NULL CHECK (pcompra > 0),
    pvp REAL NOT NULL CHECK (pvp > 0),
    cantidad INTEGER,
    fecha TEXT NOT NULL,
    canal TEXT,
    resultado TEXT NOT NULL DEFAULT 'pendiente' CHECK (resultado IN
        ('pendiente', 'aceptada', 'rechazada', 'contraoferta',
         'perdida_por_alternativa_propia', 'caducada')),
    motivo TEXT,
    precio_competencia REAL,
    origen TEXT NOT NULL DEFAULT 'api',
    texto_original TEXT,
    actualizado_en TEXT
);
CREATE INDEX IF NOT EXISTS ix_ofertas_id_oferta ON ofertas (id_oferta);
CREATE INDEX IF NOT EXISTS ix_ofertas_cliente ON ofertas (cliente);

CREATE TABLE IF NOT EXISTS precios_proveedor (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proveedor TEXT,
    medida TEXT NOT NULL,
    medida_key TEXT,
    modelo TEXT,
    marca TEXT,
    precio REAL NOT NULL CHECK (precio > 0),
    fecha TEXT NOT NULL,
    valido_hasta TEXT,
    origen TEXT NOT NULL,
    mensaje_id INTEGER REFERENCES mensajes(id)
);
CREATE INDEX IF NOT EXISTS ix_precios_key ON precios_proveedor (medida_key, marca);

CREATE TABLE IF NOT EXISTS llamadas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente TEXT NOT NULL,
    fecha TEXT NOT NULL,
    tipo TEXT NOT NULL,
    resumen TEXT NOT NULL,
    id_oferta TEXT,
    mensaje_id INTEGER REFERENCES mensajes(id),
    datos_json TEXT
);
"""


def ruta_db() -> Path:
    return Path(os.environ.get("BOLCASE_DB", RUTA_POR_DEFECTO))


def inicializa(ruta: Path | str | None = None) -> Path:
    ruta = Path(ruta or ruta_db())
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(ruta) as con:
        con.executescript(ESQUEMA)
    return ruta


@contextmanager
def conexion(ruta: Path | str | None = None):
    """Conexión con filas tipo dict, claves foráneas y commit/rollback automáticos."""
    con = sqlite3.connect(Path(ruta or ruta_db()))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
