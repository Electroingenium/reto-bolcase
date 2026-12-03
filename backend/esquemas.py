"""Modelos de entrada y salida de la API (validación con Pydantic)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Canal = Literal["correo", "whatsapp", "llamada"]
Resultado = Literal["aceptada", "rechazada", "contraoferta", "perdida_por_alternativa_propia",
                    "caducada"]


class _Base(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class MensajeEntrada(_Base):
    """Lo que N8N envía tal cual llega por correo, WhatsApp o una llamada registrada."""
    canal: Canal
    remitente: str = Field(min_length=1, description="Correo o teléfono del remitente")
    texto: str = Field(min_length=1)
    asunto: str | None = None
    id_externo: str | None = Field(None, description="Id del mensaje en el canal (evita "
                                                     "duplicados si N8N reintenta)")
    recibido_en: datetime | None = None


class MensajeRegistrado(BaseModel):
    id: int
    duplicado: bool
    cliente: str | None = None
    proveedor: str | None = None


class LineaSolicitud(_Base):
    medida: str = Field(min_length=3)
    modelo: str | None = None
    marca: str | None = None
    cantidad: int | None = Field(None, ge=1, le=100)


class Solicitud(_Base):
    cliente: str = Field(min_length=1)
    canal: Canal
    lineas: list[LineaSolicitud] = Field(min_length=1)
    resumen: str | None = None
    mensaje_id: int | None = None
    fecha: date | None = None

    @field_validator("cliente")
    @classmethod
    def _mayus(cls, v: str) -> str:
        return v.upper()


class LineaOferta(_Base):
    medida: str = Field(min_length=3)
    modelo: str | None = None
    marca: str = Field(min_length=1)
    pcompra: float = Field(gt=0, description="Precio de compra por unidad (€)")
    pvp: float = Field(gt=0, description="Precio de venta por unidad (€)")
    cantidad: int | None = Field(None, ge=1, le=100)


class Oferta(_Base):
    cliente: str = Field(min_length=1)
    lineas: list[LineaOferta] = Field(min_length=1, description="Alternativas de la oferta")
    canal: Canal | None = None
    solicitud_id: int | None = None
    fecha: date | None = None

    @field_validator("cliente")
    @classmethod
    def _mayus(cls, v: str) -> str:
        return v.upper()


class RespuestaOferta(_Base):
    resultado: Resultado
    linea_id: int | None = Field(None, description="Línea concreta; si falta, toda la oferta")
    motivo: str | None = None
    precio_competencia: float | None = Field(None, gt=0)
    mensaje_id: int | None = None


class PrecioProveedor(_Base):
    proveedor: str | None = None
    medida: str = Field(min_length=3)
    modelo: str | None = None
    marca: str | None = None
    precio: float = Field(gt=0, description="€ por unidad")
    fecha: date | None = None
    valido_hasta: date | None = None
    origen: Literal["correo", "whatsapp", "llamada", "comercial", "manual"] = "manual"
    mensaje_id: int | None = None


class Llamada(_Base):
    cliente: str = Field(min_length=1)
    tipo: Literal["nueva_solicitud", "respuesta_oferta", "seguimiento", "otra"]
    resumen: str = Field(min_length=1)
    id_oferta: str | None = None
    fecha: datetime | None = None
    datos: dict[str, Any] = Field(default_factory=dict)

    @field_validator("cliente")
    @classmethod
    def _mayus(cls, v: str) -> str:
        return v.upper()


class Contacto(_Base):
    tipo: Literal["cliente", "proveedor"]
    codigo: str = Field(min_length=1, description="CLIENTE 13 o nombre del proveedor")
    nombre: str | None = None
    email: str | None = None
    telefono: str | None = None
