"""Clientes externos del cotizador (ORS, CNE, OSM, Mistral y clima), tomados de `app.state`.

Se crean al primer uso con la configuración. Los tests dejan versiones falsas en
`app.state.cliente_ors`, `cliente_cne`, `fuente_osm` y `cliente_llm`. El clima queda apagado
si la configuración no lo activa (`Config()` de los tests), o se reemplaza con `app.state.fuente_clima`.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from fastapi import Request

from ... import llm
from ...config import Config
from ..voz.rutas import cliente_llm
from . import clima, diesel, peajes, ruta

FuenteOSM = Callable[[list], list[dict]]
FuenteClima = Callable[..., list[str]]  # (polilinea, fecha, origen, destino) -> avisos


@dataclass
class Dependencias:
    config: Config
    llm: llm.ClienteLLM
    ors: ruta.ClienteORS
    cne: diesel.ClienteCNE
    osm: FuenteOSM
    clima: Optional[FuenteClima] = None


def obtener_dependencias(request: Request) -> Dependencias:
    estado = request.app.state
    config: Config = estado.config
    if getattr(estado, "cliente_ors", None) is None:
        estado.cliente_ors = ruta.ClienteORS(config.ors_api_key)
    if getattr(estado, "cliente_cne", None) is None:
        estado.cliente_cne = diesel.ClienteCNE(config.cne_email, config.cne_password)
    if getattr(estado, "fuente_osm", None) is None:
        estado.fuente_osm = peajes.elementos_osm
    if getattr(estado, "fuente_clima", None) is None and config.clima_activo:
        estado.fuente_clima = clima.avisos_clima
    return Dependencias(config, cliente_llm(request), estado.cliente_ors, estado.cliente_cne, estado.fuente_osm,
                        getattr(estado, "fuente_clima", None))
