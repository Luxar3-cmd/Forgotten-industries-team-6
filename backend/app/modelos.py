"""Tablas SQLModel de fletazo.

Reglas de uso:
- Las columnas JSON no detectan cambios hechos en el sitio (`viaje.paradas.append(...)`).
  Se reasigna el valor completo (`viaje.paradas = [*viaje.paradas, nueva]`).
- Los montos en pesos van como `int`; kilómetros, horas, litros y porcentajes como `float`.
- Las fechas de creación y actualización son UTC con zona horaria (SQLModel lo exige).
"""
from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, SQLModel

from .esquemas import EstadoViaje, TipoCalculo


def ahora() -> datetime:
    return datetime.now(timezone.utc)


def _json(tipo):
    """Campo con valor por defecto vacío, guardado como JSON."""
    return Field(default_factory=tipo, sa_column=Column(JSON, nullable=False))


class Camionero(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    nombre: str
    margen_pct: float  # 0.35 = 35 %
    horas_manejo_dia: float
    suscrito: bool = False
    creado: datetime = Field(default_factory=ahora)


class Camion(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    camionero_id: int = Field(foreign_key="camionero.id", index=True)
    marca: str
    modelo: str
    anio: Optional[int] = None
    ejes: int
    rendimiento_cargado_km_l: Optional[float] = None
    rendimiento_vacio_km_l: Optional[float] = None
    peso_bruto_t: Optional[float] = None
    altura_m: Optional[float] = None
    alias: Optional[str] = None  # nombre corto que dice el camionero: "el 3/4", "la rampla"
    es_principal: bool = False
    # campo -> {"origen": Origen, "fuente": str | None}
    origenes: dict[str, Any] = _json(dict)


class ReglaCosto(SQLModel, table=True):
    """Regla de costo. Tres alcances: global del camionero (`camionero_id`), de un camión
    (`camion_id`) o solo de un viaje (`viaje_id`). Nunca más de un alcance por regla.

    `monto` va en pesos o en fracción, según `tipo_calculo` (pct_subtotal usa fracción: 0.05 = 5 %).
    """

    id: Optional[int] = Field(default=None, primary_key=True)
    camionero_id: Optional[int] = Field(default=None, foreign_key="camionero.id", index=True)
    camion_id: Optional[int] = Field(default=None, foreign_key="camion.id", index=True)
    viaje_id: Optional[int] = Field(default=None, foreign_key="viaje.id", index=True)
    clave: str  # slug estable: viatico, alojamiento, mantencion, neumaticos, soap...
    nombre: str
    tipo_calculo: TipoCalculo
    monto: Optional[float] = None
    min_dias: Optional[int] = None  # aplica solo si el viaje dura al menos esos días
    activa_por_defecto: bool = True
    origen: str
    fuente: Optional[str] = None


class Viaje(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    camionero_id: int = Field(foreign_key="camionero.id", index=True)
    camion_id: int = Field(foreign_key="camion.id")
    estado: EstadoViaje = EstadoViaje.borrador

    # Ruta
    origen: Optional[str] = None
    paradas: list[str] = _json(list)
    destino: Optional[str] = None
    fecha: Optional[date] = None
    hora_salida: Optional[time] = None

    # Carga
    carga_descripcion: Optional[str] = None
    peso_t: Optional[float] = None
    incluye_retorno: bool = False

    # Cliente
    cliente: Optional[str] = None
    requisitos_cliente: list[str] = _json(list)
    recargo_cliente_pct: Optional[float] = None

    # Precio y días
    precio_fijado_clp: Optional[int] = None   # el camionero dictó el precio
    margen_pct_viaje: Optional[float] = None  # pisa el margen del perfil solo para este viaje
    dias_viaje: Optional[int] = None          # None = lo propone el cálculo

    # Ajustes
    ajustes_reglas: dict[str, Any] = _json(dict)   # {clave: {"activa"?: bool, "monto"?: float}}
    peajes_manual: dict[str, Any] = _json(dict)    # {id_peaje: monto}
    estacion_carga: Optional[str] = None           # texto dictado

    # Historial
    conversacion: list[dict[str, Any]] = _json(list)  # [{"texto", "cuando", "operaciones"}]
    creado: datetime = Field(default_factory=ahora)
    actualizado: datetime = Field(default_factory=ahora)


class Cotizacion(SQLModel, table=True):
    """Una por viaje; se sobrescribe en cada recálculo."""

    id: Optional[int] = Field(default=None, primary_key=True)
    viaje_id: int = Field(foreign_key="viaje.id", unique=True, index=True)

    distancia_km: float
    duracion_h: float
    distancia_retorno_km: Optional[float] = None
    precio_diesel_clp: int
    litros: float

    combustible: int
    peajes: int  # el monto usado, en punta
    peajes_min: int
    peajes_max: int
    peajes_detalle: list[dict[str, Any]] = _json(list)
    # [{"clave", "nombre", "monto", "origen", "fuente", "formula"}]
    lineas: list[dict[str, Any]] = _json(list)

    dias_viaje: int
    noches: int
    costo_total: int
    margen_pct_aplicado: float
    precio_cliente: int
    ganancia_cotizada: int

    detalle_ruta: dict[str, Any] = _json(dict)  # GeoJSON de la polilínea y puntos geocodificados
    avisos: list[str] = _json(list)


class Imprevisto(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    viaje_id: int = Field(foreign_key="viaje.id", index=True)
    tipo: str
    descripcion: str
    monto_clp: int
    creado: datetime = Field(default_factory=ahora)
