"""Operaciones sobre la base de datos (sin FastAPI: se pueden usar desde scripts y tests)."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime

from pricing_pipeline import size_key

from . import esquemas as e


def _ahora() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _solo_digitos(tel: str) -> str:
    d = re.sub(r"\D", "", tel or "")
    return d[-9:]  # sin prefijo internacional


def _modelo(m: str | None) -> str | None:
    return re.sub(r"\s+", " ", m).strip().upper() if m else None


def _marca(m: str | None) -> str | None:
    return m.strip().upper() if m else None


# --- Directorio ----------------------------------------------------------------

def guarda_contacto(con: sqlite3.Connection, c: e.Contacto) -> int:
    if c.tipo == "cliente":
        con.execute(
            "INSERT INTO clientes (codigo, nombre, email, telefono) VALUES (?,?,?,?) "
            "ON CONFLICT(codigo) DO UPDATE SET nombre=COALESCE(excluded.nombre, nombre), "
            "email=COALESCE(excluded.email, email), telefono=COALESCE(excluded.telefono, telefono)",
            (c.codigo.upper(), c.nombre, c.email and c.email.lower(), c.telefono))
        return con.execute("SELECT id FROM clientes WHERE codigo=?",
                           (c.codigo.upper(),)).fetchone()[0]
    con.execute(
        "INSERT INTO proveedores (nombre, email, telefono) VALUES (?,?,?) "
        "ON CONFLICT(nombre) DO UPDATE SET email=COALESCE(excluded.email, email), "
        "telefono=COALESCE(excluded.telefono, telefono)",
        (c.codigo, c.email and c.email.lower(), c.telefono))
    return con.execute("SELECT id FROM proveedores WHERE nombre=?", (c.codigo,)).fetchone()[0]


def resuelve_remitente(con: sqlite3.Connection, remitente: str) -> dict:
    """Busca el remitente (correo o teléfono) en clientes y proveedores."""
    r = remitente.strip().lower()
    if "@" in r:
        cli = con.execute("SELECT codigo FROM clientes WHERE email=?", (r,)).fetchone()
        prov = con.execute("SELECT nombre FROM proveedores WHERE email=?", (r,)).fetchone()
    else:
        tel = _solo_digitos(r)
        cli = prov = None
        if tel:
            for fila in con.execute("SELECT codigo, telefono FROM clientes"):
                if _solo_digitos(fila["telefono"] or "") == tel:
                    cli = fila
                    break
            for fila in con.execute("SELECT nombre, telefono FROM proveedores"):
                if _solo_digitos(fila["telefono"] or "") == tel:
                    prov = fila
                    break
    return {"cliente": cli[0] if cli else None, "proveedor": prov[0] if prov else None}


# --- Mensajes ------------------------------------------------------------------

def registra_mensaje(con: sqlite3.Connection, m: e.MensajeEntrada) -> e.MensajeRegistrado:
    quien = resuelve_remitente(con, m.remitente)
    if m.id_externo:
        previo = con.execute("SELECT id FROM mensajes WHERE canal=? AND id_externo=?",
                             (m.canal, m.id_externo)).fetchone()
        if previo:
            return e.MensajeRegistrado(id=previo[0], duplicado=True, **quien)
    cur = con.execute(
        "INSERT INTO mensajes (canal, id_externo, remitente, asunto, texto, recibido_en) "
        "VALUES (?,?,?,?,?,?)",
        (m.canal, m.id_externo, m.remitente, m.asunto, m.texto,
         (m.recibido_en or datetime.now()).isoformat(timespec="seconds")))
    return e.MensajeRegistrado(id=cur.lastrowid, duplicado=False, **quien)


def marca_mensaje(con: sqlite3.Connection, mensaje_id: int, estado: str,
                  tipo: str | None = None, extraccion: dict | None = None,
                  error: str | None = None) -> None:
    con.execute("UPDATE mensajes SET estado=?, tipo=COALESCE(?, tipo), "
                "extraccion_json=COALESCE(?, extraccion_json), error=? WHERE id=?",
                (estado, tipo, json.dumps(extraccion, ensure_ascii=False) if extraccion else None,
                 error, mensaje_id))


def lista_mensajes(con: sqlite3.Connection, estado: str | None = None,
                   limite: int = 100) -> list[dict]:
    q, p = "SELECT * FROM mensajes", []
    if estado:
        q, p = q + " WHERE estado=?", [estado]
    return [dict(r) for r in con.execute(q + " ORDER BY id DESC LIMIT ?", (*p, limite))]


# --- Solicitudes ---------------------------------------------------------------

def registra_solicitud(con: sqlite3.Connection, s: e.Solicitud) -> int:
    cur = con.execute(
        "INSERT INTO solicitudes (cliente, canal, mensaje_id, fecha, resumen) VALUES (?,?,?,?,?)",
        (s.cliente, s.canal, s.mensaje_id, (s.fecha or date.today()).isoformat(), s.resumen))
    sid = cur.lastrowid
    con.executemany(
        "INSERT INTO solicitud_lineas (solicitud_id, medida, medida_key, modelo, marca, cantidad) "
        "VALUES (?,?,?,?,?,?)",
        [(sid, ln.medida, size_key(ln.medida), _modelo(ln.modelo), _marca(ln.marca), ln.cantidad)
         for ln in s.lineas])
    if s.mensaje_id:
        marca_mensaje(con, s.mensaje_id, "procesado", "nueva_solicitud")
    return sid


def solicitud(con: sqlite3.Connection, sid: int) -> dict | None:
    fila = con.execute("SELECT * FROM solicitudes WHERE id=?", (sid,)).fetchone()
    if not fila:
        return None
    out = dict(fila)
    out["lineas"] = [dict(r) for r in con.execute(
        "SELECT * FROM solicitud_lineas WHERE solicitud_id=? ORDER BY id", (sid,))]
    return out


# --- Ofertas -------------------------------------------------------------------

def _codigo_cliente(cliente: str) -> str:
    m = re.fullmatch(r"CLIENTE\s+(\d+)", cliente)
    return f"C{m.group(1)}" if m else re.sub(r"[^A-Z0-9]", "", cliente)[:10] or "CLI"


def nuevo_id_oferta(con: sqlite3.Connection, cliente: str, dia: date) -> str:
    base = f"{_codigo_cliente(cliente)}-{dia:%Y%m%d}"
    n = con.execute("SELECT COUNT(DISTINCT id_oferta) FROM ofertas WHERE id_oferta=? OR "
                    "id_oferta LIKE ?", (base, base + "-%")).fetchone()[0]
    return base if n == 0 else f"{base}-{n + 1}"


def registra_oferta(con: sqlite3.Connection, o: e.Oferta, origen: str = "api") -> dict:
    dia = o.fecha or date.today()
    id_of = nuevo_id_oferta(con, o.cliente, dia)
    ids = []
    for ln in o.lineas:
        cur = con.execute(
            "INSERT INTO ofertas (id_oferta, solicitud_id, cliente, medida, medida_key, modelo, "
            "marca, pcompra, pvp, cantidad, fecha, canal, origen, actualizado_en) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (id_of, o.solicitud_id, o.cliente, ln.medida, size_key(ln.medida), _modelo(ln.modelo),
             _marca(ln.marca), ln.pcompra, ln.pvp, ln.cantidad, dia.isoformat(), o.canal, origen,
             _ahora()))
        ids.append(cur.lastrowid)
    if o.solicitud_id:
        con.execute("UPDATE solicitudes SET estado='ofertada' WHERE id=?", (o.solicitud_id,))
    return {"id_oferta": id_of, "lineas": ids}


def oferta(con: sqlite3.Connection, id_oferta: str) -> list[dict]:
    return [dict(r) for r in con.execute(
        "SELECT * FROM ofertas WHERE id_oferta=? ORDER BY id", (id_oferta,))]


def lista_ofertas(con: sqlite3.Connection, cliente: str | None = None,
                  resultado: str | None = None, limite: int = 500) -> list[dict]:
    q, p = "SELECT * FROM ofertas WHERE 1=1", []
    if cliente:
        q, p = q + " AND cliente=?", p + [cliente.upper()]
    if resultado:
        q, p = q + " AND resultado=?", p + [resultado]
    return [dict(r) for r in con.execute(q + " ORDER BY fecha DESC, id DESC LIMIT ?",
                                         (*p, limite))]


def registra_respuesta(con: sqlite3.Connection, id_oferta: str, r: e.RespuestaOferta) -> int:
    """Aplica la respuesta del cliente. Devuelve cuántas líneas se han actualizado.

    Si acepta UNA línea de una oferta con alternativas, las demás pendientes de la misma
    medida quedan como «perdida_por_alternativa_propia» (no son un rechazo por precio).
    """
    lineas = oferta(con, id_oferta)
    if not lineas:
        raise LookupError(f"No existe la oferta {id_oferta}")
    if r.linea_id is not None and r.linea_id not in {ln["id"] for ln in lineas}:
        raise LookupError(f"La línea {r.linea_id} no pertenece a la oferta {id_oferta}")
    objetivo = [ln for ln in lineas if r.linea_id is None or ln["id"] == r.linea_id]
    for ln in objetivo:
        con.execute(
            "UPDATE ofertas SET resultado=?, motivo=COALESCE(?, motivo), "
            "precio_competencia=COALESCE(?, precio_competencia), actualizado_en=? WHERE id=?",
            (r.resultado, r.motivo, r.precio_competencia, _ahora(), ln["id"]))
    if r.resultado == "aceptada" and r.linea_id is not None:
        elegida = objetivo[0]
        for ln in lineas:
            if (ln["id"] != elegida["id"] and ln["resultado"] == "pendiente"
                    and ln["medida_key"] == elegida["medida_key"]):
                con.execute("UPDATE ofertas SET resultado='perdida_por_alternativa_propia', "
                            "actualizado_en=? WHERE id=?", (_ahora(), ln["id"]))
    if r.mensaje_id:
        marca_mensaje(con, r.mensaje_id, "procesado", "respuesta_oferta")
    return len(objetivo)


# --- Precios de proveedor ------------------------------------------------------

def registra_precio(con: sqlite3.Connection, p: e.PrecioProveedor) -> int:
    cur = con.execute(
        "INSERT INTO precios_proveedor (proveedor, medida, medida_key, modelo, marca, precio, "
        "fecha, valido_hasta, origen, mensaje_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (p.proveedor, p.medida, size_key(p.medida), _modelo(p.modelo), _marca(p.marca), p.precio,
         (p.fecha or date.today()).isoformat(),
         p.valido_hasta.isoformat() if p.valido_hasta else None, p.origen, p.mensaje_id))
    if p.mensaje_id:
        marca_mensaje(con, p.mensaje_id, "procesado", "precio_proveedor")
    return cur.lastrowid


def ultimo_precio(con: sqlite3.Connection, medida: str, marca: str | None = None,
                  modelo: str | None = None) -> dict | None:
    """Último precio negociado para la medida (y marca); mejor si coincide el modelo."""
    key = size_key(medida)
    q, p = "SELECT * FROM precios_proveedor WHERE medida_key=?", [key]
    if marca:
        q, p = q + " AND (marca=? OR marca IS NULL)", p + [_marca(marca)]
    filas = [dict(r) for r in con.execute(q + " ORDER BY fecha, id", p)]
    m = _modelo(modelo)
    if m and any(f["modelo"] == m for f in filas):
        filas = [f for f in filas if f["modelo"] == m]
    if not filas:
        return None
    ult = filas[-1]
    ult["dias"] = (date.today() - date.fromisoformat(ult["fecha"])).days
    ult["caducado"] = bool(ult["valido_hasta"]
                           and date.fromisoformat(ult["valido_hasta"]) < date.today())
    return ult


# --- Llamadas ------------------------------------------------------------------

def registra_llamada(con: sqlite3.Connection, ll: e.Llamada) -> int:
    fecha = (ll.fecha or datetime.now()).isoformat(timespec="seconds")
    msg = con.execute(
        "INSERT INTO mensajes (canal, remitente, texto, recibido_en, estado, tipo, "
        "extraccion_json) VALUES ('llamada', ?, ?, ?, 'procesado', ?, ?)",
        (ll.cliente, ll.resumen, fecha, ll.tipo, json.dumps(ll.datos, ensure_ascii=False)))
    cur = con.execute(
        "INSERT INTO llamadas (cliente, fecha, tipo, resumen, id_oferta, mensaje_id, datos_json) "
        "VALUES (?,?,?,?,?,?,?)",
        (ll.cliente, fecha, ll.tipo, ll.resumen, ll.id_oferta, msg.lastrowid,
         json.dumps(ll.datos, ensure_ascii=False)))
    return cur.lastrowid
