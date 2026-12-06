"""Ruta de camión con paradas usando OpenRouteService (desde spikes/ors_ruta.py).

Mismo comportamiento que el spike:
  1. Geocodifica cada nombre, restringido a Chile.
  2. Pide la ruta con perfil de camión (driving-hgv), pasando por las paradas en orden.
  3. Entrega distancia y tiempo por tramo y el total, y la polilínea como GeoJSON.

Diferencias con el spike: no hace `sys.exit` (lanza ErrorNegocio), lee la clave de la
configuración y recibe el cliente HTTP para poder simularlo en los tests.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from ...errores import datos_faltantes, servicio_no_disponible

# api.openrouteservice.org dejó de existir el 2026-11-24 (responde 410); el servicio vive en api.heigit.org.
BASE = "https://api.heigit.org/openrouteservice"
BASE_GEOCODE = "https://api.heigit.org/pelias/v1"  # antes: /geocode
TIMEOUT = httpx.Timeout(30.0, connect=10.0)

# Valores de ejemplo de un camión de 2 ejes del spike, para cuando el camión no trae peso ni altura.
PESO_DEFECTO_T = 12.0
ALTURA_DEFECTO_M = 3.8


@dataclass
class Lugar:
    texto: str      # lo que se dijo
    lon: float
    lat: float
    etiqueta: str   # nombre completo que devolvió el geocodificador


@dataclass
class Tramo:
    desde: str
    hasta: str
    km: float
    horas: float


@dataclass
class Ruta:
    distancia_km: float
    duracion_h: float
    tramos: list[Tramo]
    polilinea: list[list[float]]           # [[lon, lat], ...]
    lugares: list[Lugar]
    puntos_peaje_ors: int | None = None    # puntos de la polilínea que ORS marca como peaje (referencia, no es tarifa)
    feature: dict[str, Any] = field(default_factory=dict)  # Feature GeoJSON completo

    def a_detalle_ruta(self) -> dict[str, Any]:
        """Lo que se guarda en Cotizacion.detalle_ruta: polilínea y puntos geocodificados."""
        return {
            "geojson": {
                "type": "Feature",
                "geometry": {"type": "LineString", "coordinates": self.polilinea},
                "properties": {"km": self.distancia_km, "horas": self.duracion_h},
            },
            "puntos": [
                {"texto": p.texto, "etiqueta": p.etiqueta, "lon": p.lon, "lat": p.lat} for p in self.lugares
            ],
        }


class ClienteORS:
    def __init__(self, clave: str | None, http: httpx.Client | None = None,
                 base: str = BASE, base_geocode: str = BASE_GEOCODE):
        self.clave = clave
        self.http = http or httpx.Client()
        self.base = base
        self.base_geocode = base_geocode

    def _pedir(self, metodo: str, url: str, **kw) -> dict:
        if not self.clave:
            raise servicio_no_disponible("Me falta conectar el mapa. Avísale a quien arma la app.", "mapa_sin_clave")
        try:
            r = self.http.request(metodo, url, headers={"Authorization": self.clave}, timeout=TIMEOUT, **kw)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            raise servicio_no_disponible("No pude armar la ruta ahora.", "mapa_fallo") from e

    def geocodificar(self, texto: str) -> Lugar:
        res = self._pedir(
            "GET", f"{self.base_geocode}/search",
            params={"text": texto, "boundary.country": "CL", "size": 1},
        )
        if not res.get("features"):
            raise datos_faltantes(
                f"No encontré «{texto}» en Chile.",
                "¿Me lo dices de otra forma?",
                "lugar_no_encontrado",
            )
        f = res["features"][0]
        lon, lat = f["geometry"]["coordinates"]
        return Lugar(texto, lon, lat, f["properties"].get("label", texto))

    def ruta(self, nombres: list[str], peso_t: float | None = None, altura_m: float | None = None) -> Ruta:
        if len(nombres) < 2:
            raise datos_faltantes("Necesito al menos origen y destino.", "Dime origen y destino.", "ruta_incompleta")
        lugares = [self.geocodificar(n) for n in nombres]
        cuerpo = {
            "coordinates": [[p.lon, p.lat] for p in lugares],
            "instructions": True,  # con False ORS omite "segments" (distancia/tiempo por tramo)
            # Por defecto ORS busca calle apta para camión a 350 m del punto; en centros urbanos
            # (p. ej. Valparaíso) falla. -1 = sin límite de radio.
            "radiuses": [-1] * len(lugares),
            "extra_info": ["tollways"],
            "options": {"profile_params": {"restrictions": {
                "weight": peso_t or PESO_DEFECTO_T,
                "height": altura_m or ALTURA_DEFECTO_M,
            }}},
        }
        res = self._pedir("POST", f"{self.base}/v2/directions/driving-hgv/geojson", json=cuerpo)
        return interpretar_respuesta(res, lugares)


def interpretar_respuesta(res: dict, lugares: list[Lugar]) -> Ruta:
    """Convierte la respuesta GeoJSON de ORS en una Ruta (función pura, probada con fixtures)."""
    try:
        feat = res["features"][0]
        props = feat["properties"]
        tot = props["summary"]
    except (KeyError, IndexError) as e:
        raise servicio_no_disponible("No pude armar la ruta ahora.", "mapa_respuesta_inesperada") from e

    tramos = [
        Tramo(lugares[i].texto, lugares[i + 1].texto, seg["distance"] / 1000, seg["duration"] / 3600)
        for i, seg in enumerate(props.get("segments", []))
        if i + 1 < len(lugares)
    ]
    coords = feat["geometry"]["coordinates"]

    # extra_info.tollways.values = [[desde_idx, hasta_idx, valor], ...]; valor 1 = peaje
    puntos_peaje = None
    toll = props.get("extras", {}).get("tollways")
    if toll:
        puntos_peaje = sum(v[1] - v[0] for v in toll["values"] if v[2] == 1)

    return Ruta(
        distancia_km=tot["distance"] / 1000,
        duracion_h=tot["duration"] / 3600,
        tramos=tramos,
        polilinea=coords,
        lugares=lugares,
        puntos_peaje_ors=puntos_peaje,
        feature=feat,
    )
