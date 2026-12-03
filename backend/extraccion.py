"""Extracción de datos de mensajes con un LLM local (Ollama).

El modelo recibe el mensaje y el contexto (quién escribe, sus ofertas pendientes) y devuelve
un JSON con el esquema de `Extraccion`; Ollama obliga al modelo a respetarlo (`format`) y
Pydantic lo valida otra vez. Después `procesa_mensaje` lo registra donde toque.

Variables de entorno: OLLAMA_URL (http://localhost:11434), OLLAMA_MODELO (qwen3.5:9b),
OLLAMA_KEEP_ALIVE (30m: tiempo que el modelo sigue en la GPU tras la última petición;
cargarlo en frío tarda 1-2 minutos).
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import time
from collections.abc import Callable
from datetime import date
from typing import Literal

import requests
from pydantic import BaseModel, Field, ValidationError

from . import esquemas as e
from . import servicios

MODELO_POR_DEFECTO = "qwen3.5:9b"


class LineaExtraida(BaseModel):
    medida: str = Field(description="Medida del neumático, p. ej. 29,5-25 o 35/65-33")
    modelo: str | None = Field(None, description="Dibujo o modelo, p. ej. EMR09")
    marca: str | None = None
    cantidad: int | None = None
    precio: float | None = Field(None, description="€ por unidad, solo si el mensaje lo da")


class Extraccion(BaseModel):
    tipo: Literal["nueva_solicitud", "respuesta_oferta", "precio_proveedor", "otro"]
    cliente: str | None = None
    proveedor: str | None = None
    id_oferta: str | None = None
    resultado: Literal["aceptada", "rechazada", "contraoferta", "sin_decision"] | None = None
    motivo: str | None = None
    precio_competencia: float | None = None
    valido_hasta: date | None = Field(None, description="Hasta cuándo vale el precio del "
                                                        "proveedor (AAAA-MM-DD)")
    lineas: list[LineaExtraida] = Field(default_factory=list)
    resumen: str = Field(description="Una frase en español")


SYSTEM = """Eres el asistente que lee los mensajes (correo y WhatsApp) que recibe el equipo \
comercial de Bolcase, empresa que vende neumáticos industriales. Clasifica el mensaje y \
extrae sus datos. Tipos:
- nueva_solicitud: un cliente pide precio de una o varias medidas.
- respuesta_oferta: un cliente responde a una oferta que le enviamos (aunque no decida). Rellena SIEMPRE «resultado»:
  · aceptada: confirma la compra o envía el pedido.
  · rechazada: descarta la compra sin dejar la puerta abierta.
  · contraoferta: no compra a ese precio pero sí lo haría si se mejora el precio o las condiciones; incluye cuando cita el precio de otro proveedor para que lo igualemos.
  · sin_decision: contesta sin decidir todavía (aplaza, espera a otra persona).
- precio_proveedor: un proveedor da o actualiza su precio de compra.
- otro: saludos, agradecimientos, temas sin datos de ofertas.

Reglas:
- Usa SOLO lo que dice el mensaje. Lo que no aparezca: null. No inventes.
- Las líneas (medidas, cantidades, precios) salen ÚNICAMENTE del texto del mensaje. El contexto solo sirve para identificar al remitente y la oferta a la que responde: nunca copies medidas del contexto.
- Medidas con coma decimal tal como las escribe el sector: 29,5-25, 26,5-25, 750/65-25.
- Precios en euros por unidad, como número: «2.010 €» → 2010.
- Para respuesta_oferta, si el contexto tiene ofertas pendientes del cliente que encajan, \
pon su id_oferta; si hay varias y no se puede saber, null.
- precio_competencia: el precio que el cliente dice tener de otro proveedor.
- Fechas en formato AAAA-MM-DD; el año, el de la fecha de hoy si no se indica.
- resumen: una frase en español."""


def esquema_ollama() -> dict:
    """Esquema JSON para Ollama con TODOS los campos obligatorios (aunque admitan null).

    Con campos opcionales el modelo, guiado por la gramática, tiende a omitirlos y deja
    vacío, por ejemplo, el resultado de una respuesta. Obligándole a escribir cada clave
    tiene que decidir su valor.
    """
    esquema = Extraccion.model_json_schema()

    def obliga(nodo: dict) -> None:
        if "properties" in nodo:
            nodo["required"] = list(nodo["properties"])
            for prop in nodo["properties"].values():
                prop.pop("default", None)
    obliga(esquema)
    for sub in esquema.get("$defs", {}).values():
        obliga(sub)
    return esquema


class ErrorExtraccion(RuntimeError):
    pass


def modelo_activo() -> str:
    return os.environ.get("OLLAMA_MODELO", MODELO_POR_DEFECTO)


def url_ollama() -> str:
    return os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")


def extrae(texto: str, canal: str, remitente: str, contexto: dict,
           timeout: float = 120) -> Extraccion:
    """Llama al LLM local y devuelve la extracción validada."""
    prompt = (f"Fecha de hoy: {date.today().isoformat()}\n"
              f"Contexto: {json.dumps(contexto, ensure_ascii=False, default=str)}\n\n"
              f"Canal: {canal}\nRemitente: {remitente}\nMensaje:\n<<<\n{texto}\n>>>")
    cuerpo = {
        "model": modelo_activo(),
        "messages": [{"role": "system", "content": SYSTEM},
                     {"role": "user", "content": prompt}],
        "format": esquema_ollama(),
        "stream": False,
        "think": False,
        "keep_alive": os.environ.get("OLLAMA_KEEP_ALIVE", "30m"),
        "options": {"temperature": 0},
    }
    try:
        r = requests.post(f"{url_ollama()}/api/chat", json=cuerpo, timeout=timeout)
    except requests.RequestException as err:
        raise ErrorExtraccion(f"No hay conexión con Ollama en {url_ollama()}: {err}") from err
    if r.status_code != 200:
        raise ErrorExtraccion(f"Ollama respondió {r.status_code}: {r.text[:300]}")
    contenido = r.json().get("message", {}).get("content", "")
    try:
        x = Extraccion.model_validate_json(contenido)
    except ValidationError as err:
        raise ErrorExtraccion(f"El modelo devolvió datos no válidos: {err}") from err
    return filtra_medidas(texto, x)


_RE_MEDIDA_TXT = re.compile(r"\d+(?:[.,]\d+)?(?:\s*[/-]\s*\d+(?:[.,]\d+)?)+")


def medidas_en_texto(texto: str) -> set[str]:
    claves = set()
    for m in _RE_MEDIDA_TXT.finditer(texto):
        k = servicios.size_key(re.sub(r"\s+", "", m.group(0)))
        if k:
            claves.add(k)
    return claves


def filtra_medidas(texto: str, x: Extraccion) -> Extraccion:
    """Comprobación sin IA: quita las líneas cuya medida no está escrita en el mensaje
    (el modelo a veces copia medidas de las ofertas pendientes del contexto)."""
    en_texto = medidas_en_texto(texto)
    if not en_texto:
        return x
    x.lineas = [ln for ln in x.lineas if servicios.size_key(ln.medida) in en_texto]
    return x


def contexto_mensaje(con: sqlite3.Connection, remitente: str, cliente: str | None,
                     proveedor: str | None) -> dict:
    ctx: dict = {"remitente_identificado": {"cliente": cliente, "proveedor": proveedor}}
    if cliente:
        ctx["ofertas_pendientes"] = [
            {k: o[k] for k in ("id_oferta", "medida", "modelo", "marca", "pvp", "fecha")}
            for o in servicios.lista_ofertas(con, cliente, "pendiente")]
    return ctx


Extractor = Callable[[str, str, str, dict], Extraccion]


def _id_oferta_pendiente(con, cliente: str, x: Extraccion) -> str | None:
    pend = servicios.lista_ofertas(con, cliente, "pendiente")
    ids = {o["id_oferta"] for o in pend}
    if x.id_oferta in ids:
        return x.id_oferta
    medidas = {servicios.size_key(ln.medida) for ln in x.lineas} - {None}
    if medidas:
        ids = {o["id_oferta"] for o in pend if o["medida_key"] in medidas}
    return ids.pop() if len(ids) == 1 else None


def procesa_mensaje(con: sqlite3.Connection, mensaje_id: int,
                    extractor: Extractor | None = None) -> dict:
    """Extrae los datos de un mensaje y los registra. Devuelve qué se ha hecho.

    Estados finales: procesado, descartado (sin datos), revision (falta algo para
    registrarlo sin riesgo: lo revisa una persona) o error (falló el LLM).
    """
    extractor = extractor or extrae
    m = con.execute("SELECT * FROM mensajes WHERE id=?", (mensaje_id,)).fetchone()
    if not m:
        raise LookupError(f"No existe el mensaje {mensaje_id}")
    quien = servicios.resuelve_remitente(con, m["remitente"])
    t0 = time.perf_counter()
    try:
        x = extractor(m["texto"], m["canal"], m["remitente"],
                      contexto_mensaje(con, m["remitente"], quien["cliente"],
                                       quien["proveedor"]))
    except ErrorExtraccion as err:
        servicios.marca_mensaje(con, mensaje_id, "error", error=str(err))
        return {"mensaje_id": mensaje_id, "estado": "error", "error": str(err)}
    segundos = round(time.perf_counter() - t0, 2)
    # El directorio manda sobre lo que deduzca el modelo
    cliente = quien["cliente"] or (x.cliente.upper() if x.cliente else None)
    proveedor = quien["proveedor"] or x.proveedor
    datos = x.model_dump(mode="json")
    acciones: list[dict] = []
    estado, motivo_rev = "procesado", None

    if x.tipo == "otro":
        estado = "descartado"
    elif x.tipo == "nueva_solicitud":
        if not cliente:
            estado, motivo_rev = "revision", "Remitente no identificado como cliente"
        elif not x.lineas:
            estado, motivo_rev = "revision", "No se ha encontrado ninguna medida"
        else:
            sid = servicios.registra_solicitud(con, e.Solicitud(
                cliente=cliente, canal=m["canal"], mensaje_id=mensaje_id, resumen=x.resumen,
                lineas=[e.LineaSolicitud(medida=ln.medida, modelo=ln.modelo, marca=ln.marca,
                                         cantidad=ln.cantidad) for ln in x.lineas]))
            acciones.append({"accion": "solicitud_creada", "id": sid})
    elif x.tipo == "respuesta_oferta":
        id_of = _id_oferta_pendiente(con, cliente, x) if cliente else None
        if not cliente:
            estado, motivo_rev = "revision", "Remitente no identificado como cliente"
        elif not id_of:
            estado, motivo_rev = "revision", "No se sabe a qué oferta pendiente responde"
        elif x.resultado in (None, "sin_decision"):
            estado, motivo_rev = "revision", "La respuesta no deja claro el resultado"
        else:
            n = servicios.registra_respuesta(con, id_of, e.RespuestaOferta(
                resultado=x.resultado, motivo=x.motivo, mensaje_id=mensaje_id,
                precio_competencia=x.precio_competencia))
            acciones.append({"accion": "respuesta_registrada", "id_oferta": id_of,
                             "lineas": n, "resultado": x.resultado})
    elif x.tipo == "precio_proveedor":
        con_precio = [ln for ln in x.lineas if ln.precio and ln.precio > 0]
        if not con_precio:
            estado, motivo_rev = "revision", "Mensaje de proveedor sin precio claro"
        for ln in con_precio:
            pid = servicios.registra_precio(con, e.PrecioProveedor(
                proveedor=proveedor, medida=ln.medida, modelo=ln.modelo, marca=ln.marca,
                precio=ln.precio, valido_hasta=x.valido_hasta,
                origen=m["canal"] if m["canal"] in ("correo", "whatsapp") else "manual",
                mensaje_id=mensaje_id))
            acciones.append({"accion": "precio_registrado", "id": pid, "medida": ln.medida,
                             "precio": ln.precio})

    servicios.marca_mensaje(con, mensaje_id, estado, x.tipo, datos, error=motivo_rev)
    return {"mensaje_id": mensaje_id, "estado": estado, "tipo": x.tipo, "cliente": cliente,
            "proveedor": proveedor, "acciones": acciones, "revision": motivo_rev,
            "extraccion": datos, "segundos": segundos, "modelo": modelo_activo()}
