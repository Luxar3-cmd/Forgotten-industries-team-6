"""Contrato de POST /conversacion/turno."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

MAX_TURNOS = 6
MAX_TEXTO_TURNO = 400

Espera = Literal["perfil", "camion", "precio_cliente", "post_viaje", "suscripcion", "confirmar"]

# Lo que la app sabe hacer con una frase. Las `proponer_*` no ejecutan nada: la app pregunta y el
# «sí» siguiente (confirmar_si) hace la acción, porque mandar o anotar la respuesta del cliente
# cierra la cotización y ya no se puede corregir.
Accion = Literal[
    "cotizar", "corregir", "deshacer", "guardar", "explicar", "otro_precio",
    "proponer_mandar", "proponer_cliente_acepto", "proponer_cliente_rechazo",
    "confirmar_si", "confirmar_no",
    "perfil", "camion", "camion_si", "camion_no",
    "post_viaje", "ver_viajes", "nuevo", "responder",
]


class CotizacionEnPantalla(BaseModel):
    origen: Optional[str] = None
    destino: Optional[str] = None
    paradas: list[str] = Field(default_factory=list)
    precio_cliente: Optional[int] = None
    ganancia: Optional[int] = None
    no_sumados: list[str] = Field(default_factory=list, description="Costos sin monto: «no sumé»")
    estado: Literal["abierta", "guardada", "enviada", "respondida"] = "abierta"


class PerfilEnPantalla(BaseModel):
    marca: Optional[str] = None
    modelo: Optional[str] = None
    ejes: Optional[int] = None
    margen_pct: Optional[float] = None


class EstadoPantalla(BaseModel):
    espera: Optional[Espera] = Field(None, description="Qué respuesta espera la app, si hizo una pregunta")
    propuesta: Optional[str] = Field(None, description="Acción que espera confirmación: mandar, cliente_acepto…")
    ultima_pregunta_ia: Optional[str] = None
    cotizacion: Optional[CotizacionEnPantalla] = None
    perfil: Optional[PerfilEnPantalla] = None


class Turno(BaseModel):
    quien: Literal["camionero", "ia"]
    texto: str

    @field_validator("texto")
    @classmethod
    def _corto(cls, v: str) -> str:
        return v[:MAX_TEXTO_TURNO]


class SolicitudTurno(BaseModel):
    texto: str = Field(min_length=1, max_length=2000)
    estado: EstadoPantalla = Field(default_factory=EstadoPantalla)
    historial: list[Turno] = Field(default_factory=list)

    @field_validator("historial")
    @classmethod
    def _ultimos(cls, v: list[Turno]) -> list[Turno]:
        return v[-MAX_TURNOS:]


class Decision(BaseModel):
    """Lo que devuelve el modelo."""
    accion: Accion
    respuesta: list[str] = Field(default_factory=list, description="Lo que dice la app: solo en responder y proponer_*")


class RespuestaTurno(Decision):
    texto: Optional[str] = Field(None, description="La frase para la acción: la del camionero, tal cual")
    ajuste: Optional[str] = Field(None, description="Si el servidor cambió la decisión del modelo, por qué")
