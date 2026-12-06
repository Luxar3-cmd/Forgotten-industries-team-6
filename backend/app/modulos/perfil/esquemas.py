"""Contrato del perfil: camionero, flota de camiones y reglas de costo.

Las reglas globales del camionero (viático, alojamiento, chofer extra) viven en `reglas`; las de
cada camión (seguro, neumáticos, permiso, mantención, etc.) viven dentro de su `CamionPerfil.reglas`.
Los campos que el camionero puede no haber dicho todavía (propuesta de `/perfil/extraer`) son
opcionales aquí; `servicio.validar` exige lo indispensable antes de guardar con el `PUT`.
"""
from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field, field_serializer

from ...esquemas import Origen, OrigenCampo, TipoCalculo


def _monto_limpio(valor: float | None) -> float | int | None:
    """50000.0 se muestra como 50000; las fracciones (0.05) quedan como están."""
    if valor is not None and float(valor).is_integer():
        return int(valor)
    return valor


class CamionPerfil(BaseModel):
    id: Optional[int] = None
    alias: Optional[str] = None  # nombre corto que dice el camionero: "el 3/4", "la rampla"
    marca: str = ""
    modelo: str = ""
    anio: Optional[int] = None
    ejes: Optional[int] = None
    rendimiento_cargado_km_l: Optional[float] = None
    rendimiento_vacio_km_l: Optional[float] = None
    peso_bruto_t: Optional[float] = None
    altura_m: Optional[float] = None
    es_principal: bool = False
    # campo -> {"origen", "fuente"}
    origenes: dict[str, OrigenCampo] = Field(default_factory=dict)
    reglas: list[ReglaPerfil] = Field(default_factory=list)


class ReglaPerfil(BaseModel):
    id: Optional[int] = None
    clave: str
    nombre: str
    tipo_calculo: TipoCalculo
    monto: Optional[float] = None
    min_dias: Optional[int] = None
    activa_por_defecto: bool = True
    origen: Origen
    fuente: Optional[str] = None

    @field_serializer("monto")
    def _serializar_monto(self, valor: float | None) -> float | int | None:
        return _monto_limpio(valor)


class Perfil(BaseModel):
    nombre: str = ""
    margen_pct: Optional[float] = None  # 0.35 = 35 %
    horas_manejo_dia: Optional[float] = None
    camiones: list[CamionPerfil] = Field(default_factory=list)
    reglas: list[ReglaPerfil] = Field(default_factory=list)  # globales del camionero
    # Solo lectura: se calcula en el servidor y se ignora si viene en el PUT.
    cotizaciones_gratis_restantes: int = 0
    suscrito: bool = False
