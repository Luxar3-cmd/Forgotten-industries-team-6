"""Ruta de camión con paradas usando OpenRouteService (desde spikes/ors_ruta.py).

Mismo comportamiento que el spike:
  1. Geocodifica cada nombre con Pelias (api.heigit.org), restringido a Chile.
  2. Pide la ruta con perfil de camión (driving-hgv), pasando por las paradas en orden.
  3. Entrega distancia y tiempo por tramo y el total, y la polilínea como GeoJSON.

Diferencias con el spike: no hace `sys.exit`, lee la clave de la configuración, recibe el
cliente HTTP para simularlo en los tests y cachea en memoria la geocodificación y las rutas,
así una corrección que no toca la ruta no vuelve a llamar a ORS.

`restrictions` (peso y altura) se manda solo si el camión las tiene: no se inventan valores.
api.openrouteservice.org dejó de existir el 2026-11-24 (responde 410).
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any
from urllib.parse import quote

import httpx

from ...errores import datos_faltantes, servicio_no_disponible

log = logging.getLogger("fletexible.ruta")

BASE = "https://api.heigit.org/openrouteservice"
BASE_GEOCODE = "https://api.heigit.org/pelias/v1"
TIMEOUT = httpx.Timeout(30.0, connect=10.0)

AVISO_SIN_RESTRICCIONES = "No sé el peso ni el alto de tu camión: armé la ruta sin esas restricciones."  # lo agrega servicio.py


class LugarNoEncontrado(LookupError):
    """El geocodificador no conoce ese lugar."""

    def __init__(self, texto: str):
        super().__init__(texto)
        self.texto = texto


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
    avisos: list[str] = field(default_factory=list)
    feature: dict[str, Any] = field(default_factory=dict)  # Feature GeoJSON completo

    def a_detalle_ruta(self) -> dict[str, Any]:
        """Polilínea y puntos geocodificados (parte de Cotizacion.detalle_ruta)."""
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


def _normalizar(texto: str) -> str:
    sin = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return " ".join(sin.split())


# Capas de Pelias que son un área grande: su punto es un centroide (a veces en medio del campo, sin
# calle apta para camión). Se usan solo si no hay nada mejor.
CAPAS_GRANDES = {"region", "macroregion", "county", "macrocounty", "country", "dependency",
                 "continent", "empire", "marinearea", "ocean"}
CANDIDATOS_GEOCODIFICADOR = 5

# Cómo lo dice un camionero y Pelias no lo entiende. "puerto de Valparaíso" caía en una calle de
# Quilicura y "puerto de San Antonio" en un pasaje de Algarrobo: se busca la ciudad, que es lo que
# necesita la ruta. Las ciudades que empiezan con "Puerto" (Puerto Montt) no llevan "de", no se tocan.
_PREFIJO_PUERTO = re.compile(r"^(?:(?:el|al)\s+)?puerto\s+(?:de|del)\s+(?=\S)")
JERGA_LUGARES = {            # en minúsculas y sin tildes
    "con con": "Concón",
    "valpo": "Valparaíso",
    "stgo": "Santiago",
    "vina": "Viña del Mar",
}


def consulta_geocodificador(texto: str) -> str:
    """Lo que se le pregunta a Pelias: el lugar dictado sin «el puerto de» y con la jerga resuelta."""
    claro = _normalizar(texto)
    sin_puerto = _PREFIJO_PUERTO.sub("", claro)
    if sin_puerto in JERGA_LUGARES:
        return JERGA_LUGARES[sin_puerto]
    if sin_puerto != claro:
        resto = re.sub(r"^(?:(?:el|al)\s+)?puerto\s+(?:de|del)\s+", "", texto.strip(), flags=re.IGNORECASE)
        return resto or texto
    return texto


def elegir_resultado(texto: str, features: list[dict]) -> dict | None:
    """El mejor resultado de Pelias para lo dictado (el primero no siempre lo es).

    Con `size=1`, "Valparaíso" devolvía la región (un punto rural cerca de Los Andes) y la ruta
    fallaba con "no hay punto ruteable", y "Viña del Mar" devolvía Valparaíso. Se prefiere, en este orden:
    que no sea un área grande, que su nombre aparezca en lo dictado y el orden que dio Pelias
    (que pone la localidad antes que la comuna, cuyo centroide puede quedar fuera de la ciudad).
    """
    if not features:
        return None
    dictado = _normalizar(texto)

    def clave(par: tuple[int, dict]) -> tuple[bool, bool, int]:
        i, f = par
        props = f.get("properties", {})
        nombre = _normalizar(props.get("name") or "")
        return (props.get("layer") in CAPAS_GRANDES, not (nombre and nombre in dictado), i)

    return min(enumerate(features), key=clave)[1]


def link_navegacion(origen: str, paradas: list[str], destino: str) -> str:
    """URL de Google Maps Directions (api=1) con las paradas como waypoints."""
    partes = [
        "https://www.google.com/maps/dir/?api=1",
        f"origin={quote(origen)}",
        f"destination={quote(destino)}",
        "travelmode=driving",
    ]
    if paradas:
        partes.append("waypoints=" + quote("|".join(paradas), safe=""))
    return "&".join(partes)


class ClienteORS:
    def __init__(self, clave: str | None, http: httpx.Client | None = None,
                 base: str = BASE, base_geocode: str = BASE_GEOCODE):
        self.clave = clave
        self.http = http or httpx.Client()
        self.base = base
        self.base_geocode = base_geocode
        self._lugares: dict[str, Lugar] = {}
        self._rutas: dict[tuple, Ruta] = {}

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
        """Lugar de Chile para el texto dictado. Lanza LugarNoEncontrado si no existe."""
        clave = _normalizar(texto)
        if clave in self._lugares:
            return self._lugares[clave]
        consulta = consulta_geocodificador(texto)
        res = self._pedir(
            "GET", f"{self.base_geocode}/search",
            params={"text": consulta, "boundary.country": "CL", "size": CANDIDATOS_GEOCODIFICADOR},
        )
        f = elegir_resultado(consulta, res.get("features") or [])
        if f is None:
            raise LugarNoEncontrado(texto)
        lon, lat = f["geometry"]["coordinates"]
        lugar = Lugar(texto, lon, lat, f["properties"].get("label", texto))
        self._lugares[clave] = lugar
        return lugar

    def calcular_ruta(self, puntos: list[Lugar], camion: Any = None) -> Ruta:
        """Ruta de camión por los puntos, en orden. `camion` trae `peso_bruto_t` y `altura_m` (o None)."""
        if len(puntos) < 2:
            raise datos_faltantes("Necesito al menos origen y destino.", "Dime origen y destino.", "ruta_incompleta")
        peso = getattr(camion, "peso_bruto_t", None) or None
        altura = getattr(camion, "altura_m", None) or None
        llave = (tuple((round(p.lon, 5), round(p.lat, 5)) for p in puntos), peso, altura)
        if llave in self._rutas:
            return self._rutas[llave]

        cuerpo: dict[str, Any] = {
            "coordinates": [[p.lon, p.lat] for p in puntos],
            "instructions": True,  # con False ORS omite "segments" (distancia/tiempo por tramo)
            # Por defecto ORS busca calle apta para camión a 350 m del punto; en centros urbanos
            # (p. ej. Valparaíso) falla. -1 = sin límite de radio.
            "radiuses": [-1] * len(puntos),
            "extra_info": ["tollways"],
        }
        restricciones = {k: v for k, v in (("weight", peso), ("height", altura)) if v}
        if restricciones:
            cuerpo["options"] = {"profile_params": {"restrictions": restricciones}}
        res = self._pedir("POST", f"{self.base}/v2/directions/driving-hgv/geojson", json=cuerpo)
        ruta = interpretar_respuesta(res, puntos)
        self._rutas[llave] = ruta
        return ruta

    def ruta(self, nombres: list[str], peso_t: float | None = None, altura_m: float | None = None) -> Ruta:
        """Geocodifica los nombres y arma la ruta. Un lugar desconocido responde 422."""
        if len(nombres) < 2:
            raise datos_faltantes("Necesito al menos origen y destino.", "Dime origen y destino.", "ruta_incompleta")
        try:
            lugares = [self.geocodificar(n) for n in nombres]
        except LugarNoEncontrado as e:
            raise datos_faltantes(
                f"No encontré «{e.texto}» en Chile.", "¿Me lo dices de otra forma?", "lugar_no_encontrado"
            ) from e

        return self.calcular_ruta(lugares, SimpleNamespace(peso_bruto_t=peso_t, altura_m=altura_m))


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
