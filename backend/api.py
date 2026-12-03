"""API de entrada de datos para N8N.

    uv run uvicorn backend.api:app --reload          # http://localhost:8000/docs

Seguridad: si la variable BOLCASE_API_KEY está definida, cada petición debe llevar la
cabecera «X-API-Key» con ese valor (N8N la envía en sus nodos HTTP Request).
"""

from __future__ import annotations

import os
import secrets
import sqlite3
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status

from . import db, extraccion, historico, servicios
from . import esquemas as e


def _clave(x_api_key: Annotated[str | None, Header()] = None) -> None:
    esperada = os.environ.get("BOLCASE_API_KEY")
    if esperada and not (x_api_key and secrets.compare_digest(x_api_key, esperada)):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Falta la cabecera X-API-Key válida")


def _con():
    with db.conexion() as con:
        yield con


Con = Annotated[sqlite3.Connection, Depends(_con)]


@asynccontextmanager
async def _arranque(app: FastAPI):
    db.inicializa()
    yield


app = FastAPI(title="Bolcase · API de entrada de datos", version="0.1.0", lifespan=_arranque,
              dependencies=[Depends(_clave)])


@app.get("/salud", tags=["sistema"])
def salud():
    return {"estado": "ok"}


# --- Entrada bruta ---------------------------------------------------------------

@app.post("/entrada/mensaje", response_model=e.MensajeRegistrado, tags=["entrada"],
          status_code=status.HTTP_201_CREATED)
def entrada_mensaje(m: e.MensajeEntrada, con: Con):
    """Guarda un correo, WhatsApp o llamada tal como llega. Idempotente por id_externo."""
    return servicios.registra_mensaje(con, m)


@app.get("/entrada/mensajes", tags=["entrada"])
def entrada_mensajes(con: Con,
                     estado: Literal["pendiente", "procesado", "revision", "descartado", "error"] |
                     None = None, limite: Annotated[int, Query(ge=1, le=1000)] = 100):
    return servicios.lista_mensajes(con, estado, limite)


@app.post("/entrada/mensajes/{mensaje_id}/procesar", tags=["entrada"])
def procesar(mensaje_id: int, con: Con):
    """Extrae los datos del mensaje con el LLM local y los registra donde toque."""
    try:
        return extraccion.procesa_mensaje(con, mensaje_id)
    except LookupError as err:
        raise HTTPException(404, str(err)) from err


@app.post("/entrada/procesar-pendientes", tags=["entrada"])
def procesar_pendientes(con: Con, limite: Annotated[int, Query(ge=1, le=100)] = 20):
    """Procesa los mensajes pendientes más antiguos (para un N8N programado)."""
    ids = [r["id"] for r in con.execute(
        "SELECT id FROM mensajes WHERE estado='pendiente' ORDER BY id LIMIT ?", (limite,))]
    return [extraccion.procesa_mensaje(con, i) for i in ids]


@app.post("/entrada/mensajes/{mensaje_id}/descartar", tags=["entrada"])
def descartar(mensaje_id: int, con: Con):
    servicios.marca_mensaje(con, mensaje_id, "descartado", "otro")
    return {"id": mensaje_id, "estado": "descartado"}


# --- Directorio --------------------------------------------------------------------

@app.post("/contactos", tags=["directorio"], status_code=status.HTTP_201_CREATED)
def contactos(c: e.Contacto, con: Con):
    return {"id": servicios.guarda_contacto(con, c)}


@app.get("/contactos/resolver", tags=["directorio"])
def resolver(remitente: str, con: Con):
    """¿Quién es este correo o teléfono? Devuelve el cliente o proveedor, si se conoce."""
    return servicios.resuelve_remitente(con, remitente)


# --- Solicitudes, ofertas y respuestas --------------------------------------------

@app.post("/solicitudes", tags=["ofertas"], status_code=status.HTTP_201_CREATED)
def nueva_solicitud(s: e.Solicitud, con: Con):
    return {"id": servicios.registra_solicitud(con, s)}


@app.get("/solicitudes/{sid}", tags=["ofertas"])
def ver_solicitud(sid: int, con: Con):
    s = servicios.solicitud(con, sid)
    if not s:
        raise HTTPException(404, f"No existe la solicitud {sid}")
    return s


@app.post("/ofertas", tags=["ofertas"], status_code=status.HTTP_201_CREATED)
def nueva_oferta(o: e.Oferta, con: Con):
    return servicios.registra_oferta(con, o)


@app.get("/ofertas", tags=["ofertas"])
def ofertas(con: Con, cliente: str | None = None, resultado: str | None = None,
            limite: Annotated[int, Query(ge=1, le=5000)] = 500):
    return servicios.lista_ofertas(con, cliente, resultado, limite)


@app.get("/ofertas/{id_oferta}", tags=["ofertas"])
def ver_oferta(id_oferta: str, con: Con):
    lineas = servicios.oferta(con, id_oferta)
    if not lineas:
        raise HTTPException(404, f"No existe la oferta {id_oferta}")
    return lineas


@app.post("/ofertas/{id_oferta}/respuesta", tags=["ofertas"])
def respuesta(id_oferta: str, r: e.RespuestaOferta, con: Con):
    try:
        n = servicios.registra_respuesta(con, id_oferta, r)
    except LookupError as err:
        raise HTTPException(404, str(err)) from err
    return {"id_oferta": id_oferta, "lineas_actualizadas": n}


# --- Precios de proveedor ---------------------------------------------------------

@app.post("/precios-proveedor", tags=["proveedor"], status_code=status.HTTP_201_CREATED)
def nuevo_precio(p: e.PrecioProveedor, con: Con):
    return {"id": servicios.registra_precio(con, p)}


@app.get("/precios-proveedor/ultimo", tags=["proveedor"])
def ultimo_precio(con: Con, medida: str, marca: str | None = None,
                  modelo: str | None = None):
    u = servicios.ultimo_precio(con, medida, marca, modelo)
    if not u:
        raise HTTPException(404, "Sin precio negociado registrado para ese producto")
    return u


# --- Llamadas ---------------------------------------------------------------------

@app.post("/llamadas", tags=["entrada"], status_code=status.HTTP_201_CREATED)
def llamada(ll: e.Llamada, con: Con):
    return {"id": servicios.registra_llamada(con, ll)}


# --- Histórico ---------------------------------------------------------------------

@app.post("/historico/importar", tags=["sistema"])
def importar_historico():
    """Recarga las ofertas del Excel histórico (no toca lo registrado por la API)."""
    return historico.carga()
