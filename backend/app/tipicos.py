"""Carga y valida data/tipicos.json (valores típicos con fuente para precargar el perfil)."""
from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from .config import DATOS
from .esquemas import Origen, TipoCalculo

POR_INVESTIGAR = "por investigar"


class TipicoRegla(BaseModel):
    clave: str
    nombre: str
    tipo_calculo: TipoCalculo
    monto: float | None
    min_dias: int | None = None
    activa_por_defecto: bool
    origen: Origen
    fuente: str
    detalle: dict | None = None


class TipicoValor(BaseModel):
    valor: float
    rango: tuple[float, float] | None = None
    origen: Origen
    fuente: str


class Tipicos(BaseModel):
    reglas: list[TipicoRegla]
    camion: dict[str, TipicoValor]

    def regla(self, clave: str) -> TipicoRegla:
        return next(r for r in self.reglas if r.clave == clave)


def cargar_tipicos(ruta: Path | None = None) -> Tipicos:
    return Tipicos.model_validate(json.loads((ruta or DATOS / "tipicos.json").read_text()))
