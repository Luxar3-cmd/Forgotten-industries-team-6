"""Contrato del cotizador: el `Borrador` y lo que se extrae de lo dictado.

Todos los montos son enteros, en pesos chilenos. Lo que dicta el camionero se extrae con
`ExtraccionViaje` y `Correccion`; el modelo de lenguaje nunca calcula montos.
"""
from __future__ import annotations

from datetime import date, time
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from ...esquemas import EstadoViaje, LineaCotizacion, Origen, TipoCalculo


# --------------------------------------------------------------------------- el Borrador

class ViajeBorrador(BaseModel):
    origen: Optional[str] = None
    paradas: list[str] = Field(default_factory=list)
    destino: Optional[str] = None
    fecha: Optional[date] = None
    hora_salida: Optional[time] = None
    carga_descripcion: Optional[str] = None
    peso_t: Optional[float] = None
    incluye_retorno: bool = False
    cliente: Optional[str] = None
    requisitos_cliente: list[str] = Field(default_factory=list)
    recargo_cliente_pct: Optional[float] = None


class RutaBorrador(BaseModel):
    distancia_km: float = 0
    duracion_h: float = 0
    distancia_retorno_km: Optional[float] = None
    geojson: Optional[dict[str, Any]] = None
    link_navegacion: Optional[str] = None


class CombustibleBorrador(BaseModel):
    monto: int = 0
    litros: float = 0
    precio_diesel_clp: int = 0
    origen: Origen = Origen.en_vivo
    fuente: Optional[str] = None


class PeajeDetalle(BaseModel):
    id: str
    nombre: str
    km: float
    sentido: Literal["ida", "retorno"] = "ida"
    monto: int
    fp: int
    punta: int
    origen: Literal["tabla", "estimado", "dictado"]
    confianza: Optional[str] = None
    fuente: Optional[str] = None


class PeajesBorrador(BaseModel):
    monto: int = 0
    min: int = 0
    max: int = 0
    detalle: list[PeajeDetalle] = Field(default_factory=list)


class Borrador(BaseModel):
    id: Optional[int] = None
    estado: EstadoViaje = EstadoViaje.borrador
    viaje: ViajeBorrador = Field(default_factory=ViajeBorrador)
    ruta: RutaBorrador = Field(default_factory=RutaBorrador)
    combustible: CombustibleBorrador = Field(default_factory=CombustibleBorrador)
    peajes: PeajesBorrador = Field(default_factory=PeajesBorrador)
    dias_viaje: int = 1
    noches: int = 0
    dias_origen: Literal["calculado", "dictado"] = "calculado"
    lineas: list[LineaCotizacion] = Field(default_factory=list)
    costo_total: int = 0
    margen_pct: float = 0
    precio_cliente: int = 0
    precio_origen: Literal["calculado", "dictado"] = "calculado"
    ganancia_cotizada: int = 0
    avisos: list[str] = Field(default_factory=list)
    faltantes: list[str] = Field(default_factory=list)
    pregunta: Optional[str] = None


# --------------------------------------------------------------------------- lo que se extrae del dictado

class AjusteRegla(BaseModel):
    clave: str
    activa: Optional[bool] = None
    monto: Optional[float] = None


class ReglaViaje(BaseModel):
    clave: str
    nombre: str
    tipo_calculo: TipoCalculo
    monto: Optional[float] = None


class ExtraccionViaje(BaseModel):
    # Ruta y fecha
    origen: Optional[str] = None
    paradas: Optional[list[str]] = None
    destino: Optional[str] = None
    fecha: Optional[date] = None
    hora_salida: Optional[time] = None
    # Carga
    carga_descripcion: Optional[str] = None
    peso_t: Optional[float] = None
    incluye_retorno: Optional[bool] = None
    # Cliente
    cliente: Optional[str] = None
    requisitos_cliente: Optional[list[str]] = None
    recargo_cliente_pct: Optional[float] = None
    # Precio y días
    precio_fijado_clp: Optional[int] = None
    dias_viaje: Optional[int] = None
    margen_pct_viaje: Optional[float] = None
    # Cómo se cobra: con qué camión es el viaje
    camion_alias: Optional[str] = None
    # Ajustes
    ajustes_reglas: Optional[list[AjusteRegla]] = None
    reglas_viaje: Optional[list[ReglaViaje]] = None
    estacion_carga: Optional[str] = None


CAMPOS_VIAJE = [
    "origen", "paradas", "destino", "fecha", "hora_salida", "carga_descripcion", "peso_t",
    "incluye_retorno", "cliente", "requisitos_cliente", "recargo_cliente_pct",
]

TipoOperacion = Literal[
    "set_viaje", "set_dias", "set_precio", "quitar_precio", "set_margen_viaje", "ajustar_regla",
    "agregar_regla_viaje", "set_peaje", "set_estacion_carga", "set_camion", "aclarar",
]


class Operacion(BaseModel):
    """Una operación de un conjunto cerrado. Los campos que usa dependen de `op`:

    set_viaje {campo, valor | agregar | quitar}, set_dias {dias}, set_precio {monto}, quitar_precio,
    set_margen_viaje {pct}, ajustar_regla {clave, activa?, monto?, alcance}, agregar_regla_viaje
    {clave, nombre, tipo_calculo, monto}, set_peaje {id, monto}, set_estacion_carga {texto},
    set_camion {alias}, aclarar {pregunta, opciones}.
    """

    op: TipoOperacion
    campo: Optional[str] = None
    valor: Any = None
    agregar: Optional[list[str]] = None
    quitar: Optional[list[str]] = None
    dias: Optional[int] = None
    monto: Optional[float] = None
    pct: Optional[float] = None
    clave: Optional[str] = None
    activa: Optional[bool] = None
    alcance: Optional[Literal["viaje", "perfil"]] = None
    nombre: Optional[str] = None
    tipo_calculo: Optional[TipoCalculo] = None
    id: Optional[str] = None
    alias: Optional[str] = None
    texto: Optional[str] = None
    pregunta: Optional[str] = None
    opciones: Optional[list[str]] = None


class Correccion(BaseModel):
    operaciones: list[Operacion] = Field(default_factory=list)


# --------------------------------------------------------------------------- cuerpos y respuestas

class SolicitudTexto(BaseModel):
    texto: str


class Cambio(BaseModel):
    concepto: str
    antes: Any = None
    despues: Any = None


class EfectoTotal(BaseModel):
    antes: int
    despues: int
    diferencia: int


class Aclaracion(BaseModel):
    pregunta: str
    opciones: list[str] = Field(default_factory=list)


class RespuestaCorreccion(BaseModel):
    borrador: Borrador
    cambios: list[Cambio] = Field(default_factory=list)
    efecto_total: EfectoTotal
    aclaracion: Optional[Aclaracion] = None


class RespuestaAceptar(BaseModel):
    estado: Literal["aceptado"] = "aceptado"
    mensaje_cliente: str
    link_navegacion: str
    cotizaciones_gratis_restantes: int


class RespuestaCliente(BaseModel):
    acepto: bool


class EstadoRespuesta(BaseModel):
    estado: Literal["cliente_acepto", "cliente_rechazo"]


TIPOS_IMPREVISTO = [
    "pinchazo", "reparacion", "chofer_extra", "peaje_extra", "combustible_extra",
    "alojamiento_extra", "multa", "otro",
]


class ImprevistoExtraido(BaseModel):
    tipo: Literal["pinchazo", "reparacion", "chofer_extra", "peaje_extra", "combustible_extra",
                  "alojamiento_extra", "multa", "otro"] = "otro"
    descripcion: str = ""
    monto_clp: Optional[int] = None


class ExtraccionPostViaje(BaseModel):
    imprevistos: list[ImprevistoExtraido] = Field(default_factory=list)


class ImprevistoSalida(BaseModel):
    id: Optional[int] = None
    tipo: str
    descripcion: str
    monto_clp: int


class FilaPostViaje(BaseModel):
    concepto: str
    cotizado: int
    real: int
    diferencia: int


class RespuestaPostViaje(BaseModel):
    filas: list[FilaPostViaje]
    imprevistos: list[ImprevistoSalida]
    ganancia_cotizada: int
    ganancia_real: int


class ItemViaje(BaseModel):
    id: int
    origen: Optional[str] = None
    destino: Optional[str] = None
    fecha: Optional[date] = None
    estado: EstadoViaje
    precio_cliente: Optional[int] = None
    ganancia_cotizada: Optional[int] = None
    ganancia_real: Optional[int] = None


class VistaBorrador(Borrador):
    vista: Literal["borrador"] = "borrador"


class VistaDashboard(RespuestaPostViaje):
    vista: Literal["dashboard"] = "dashboard"
    viaje: ViajeBorrador
    ruta: RutaBorrador
