"""Servicios externos falsos para probar el cotizador sin red: ORS, CNE, OSM y Mistral."""
from __future__ import annotations

import copy
import unicodedata
from dataclasses import replace
from datetime import date

from app.llm import ClienteFalso
from app.modulos.cotizador.ruta import Lugar, LugarNoEncontrado, interpretar_respuesta
from tests.conftest import fixture_json

LUGARES = {"santiago": (-70.65, -33.44), "quintero": (-71.53, -32.78), "papudo": (-71.45, -32.51),
           "los andes": (-70.60, -32.83), "valparaiso": (-71.62, -33.05), "arica": (-70.31, -18.48)}


class ORSFalso:
    """Siempre devuelve la ruta Santiago - Los Andes guardada (80 km); cuenta las llamadas."""

    def __init__(self, desconocidos: set[str] = frozenset()):
        self.desconocidos = {d.lower() for d in desconocidos}
        self.geocodificaciones: list[str] = []
        self.rutas: list[list[str]] = []
        self.camiones: list = []
        self._res = fixture_json("ors_ruta_santiago_losandes.geojson")

    def geocodificar(self, texto: str) -> Lugar:
        self.geocodificaciones.append(texto)
        clave = "".join(c for c in unicodedata.normalize("NFD", texto.lower().split(",")[0].strip())
                        if unicodedata.category(c) != "Mn")
        if clave in self.desconocidos or clave not in LUGARES:
            raise LugarNoEncontrado(texto)
        lon, lat = LUGARES[clave]
        return Lugar(texto, lon, lat, f"{texto}, Chile")

    def calcular_ruta(self, puntos, camion=None):
        self.rutas.append([p.texto for p in puntos])
        self.camiones.append(camion)
        ruta = interpretar_respuesta(copy.deepcopy(self._res), puntos)
        if puntos[0].texto.lower().startswith(("los andes", "papudo", "quintero")) and len(puntos) == 2:
            ruta = replace(ruta, polilinea=list(reversed(ruta.polilinea)))
        return ruta


class CNEFalso:
    """Estaciones de la fixture con fechas de hoy (así el filtro de antigüedad no caduca)."""

    def __init__(self):
        self.llamadas = 0
        hoy = date.today().isoformat()
        self.datos = copy.deepcopy(fixture_json("cne_estaciones_sintetico.json")["data"])
        for e in self.datos:
            p = e["precios"]
            for d in (p.values() if isinstance(p, dict) else p):
                if d.get("fecha_actualizacion", "").startswith("2026-12"):
                    d["fecha_actualizacion"] = hoy

    def estaciones(self, refrescar: bool = False):
        self.llamadas += 1
        return self.datos


class OSMFalso:
    def __init__(self):
        self.llamadas = 0
        self._el = fixture_json("osm_peajes_santiago_losandes.json")["elements"]

    def __call__(self, linea):
        self.llamadas += 1
        return self._el


class Prohibido:
    """Cliente que falla si alguien lo llama (para probar endpoints que solo leen lo guardado)."""

    def __getattr__(self, nombre):
        def _(*a, **k):
            raise AssertionError(f"No debía llamarse a {nombre}")
        return _

    def __call__(self, *a, **k):
        raise AssertionError("No debía llamarse")


def llm_falso(*respuestas) -> ClienteFalso:
    return ClienteFalso(respuestas=list(respuestas))
