"""Peajes de la ruta y su tarifa (desde spikes/cruzar_peajes.py y spikes/cotizar_peajes.py).

Mismo comportamiento que los spikes:
  1. Cruza la polilínea con plazas y pórticos de OpenStreetMap (barrier=toll_booth y
     highway=toll_gantry). Los pórticos del sentido contrario están en la otra calzada
     (15 a 20 m), así que con 10 m se descartan. Varias casetas del mismo peaje (una por
     pista) se agrupan en una sola entrada.
  2. Une cada peaje con su tarifa de data/tarifas_peajes_2026.json (transcrita de los PDF
     del MOP). Como aún no se sabe a qué hora se cruza cada peaje, entrega dos totales:
     todo fuera de punta (mínimo) y todo en punta (máximo). Lo que no tiene tarifa se lista
     aparte y NO suma: el total es entonces un piso, no el valor completo.

Encima de eso, `peajes_en_ruta(polilinea, ejes)` entrega el detalle listo para cotizar: tarifa
punta y rango, promedio de los peajes troncales (o de los urbanos, para un pórtico urbano) para los que
no tienen tarifa (`origen: "estimado"`)
y el monto dictado por el camionero cuando lo hay (`resolver_peajes`, `origen: "dictado"`).
Un peaje lateral (de enlace) se cobra solo si la ruta pasa por él, es decir, si entra o sale por ese
enlace: de paso por la autopista queda en la rampa, fuera de la ruta (`LATERAL_EN_LA_RUTA_M`).

Fuente de los puntos de cobro: `data/overpass_chile.json`, volcado de OSM de todo Chile
(© colaboradores de OpenStreetMap, ODbL). Si no existe, se consulta Overpass con un caché
por rectángulo en `data/cache/`. Las rutas largas piden rectángulos que el Overpass público
rechaza con 504, por eso se prefiere el volcado.
"""
from __future__ import annotations

import json
import math
import re
import time
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ...config import DATOS
from ...errores import servicio_no_disponible

R_TIERRA = 6371000.0
SIN_NOMBRE = "(sin nombre en OSM)"
MISMO_PUNTO_M = 50.0
PORTICO_DE_PLAZA_M = 500.0   # pórtico sin nombre junto a una plaza con nombre (Lo Prado, Zapata): es el mismo cobro
RADIO_PORTICO_M = 10.0
# Un peaje lateral (de enlace o salida) se cobra solo si la ruta pasa por él: entra o sale por ese enlace.
# De paso por la autopista la caseta queda en la rampa, a 25-31 m (Ruta 68); por su vía, a 0 m.
LATERAL_EN_LA_RUTA_M = 10.0
RADIO_PLAZA_M = 40.0
UA = "fletazo-backend/0.1"
ESPEJOS_OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]


# --------------------------------------------------------------------------- geometría

def a_metros(lon: float, lat: float, lat0: float) -> tuple[float, float]:
    k = math.cos(math.radians(lat0))
    return (math.radians(lon) * R_TIERRA * k, math.radians(lat) * R_TIERRA)


def proyectar(punto: tuple[float, float], linea: list, lat0: float) -> tuple[float, float]:
    """Distancia mínima (m) del punto a la polilínea y metros recorridos hasta ese punto."""
    px, py = a_metros(punto[0], punto[1], lat0)
    mejor, mejor_pos, acum = float("inf"), 0.0, 0.0
    ax, ay = a_metros(linea[0][0], linea[0][1], lat0)
    for lon, lat in linea[1:]:
        bx, by = a_metros(lon, lat, lat0)
        dx, dy = bx - ax, by - ay
        largo2 = dx * dx + dy * dy
        t = 0.0 if largo2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / largo2))
        d = math.hypot(px - (ax + t * dx), py - (ay + t * dy))
        if d < mejor:
            mejor, mejor_pos = d, acum + t * math.sqrt(largo2)
        acum += math.sqrt(largo2)
        ax, ay = bx, by
    return mejor, mejor_pos


def rectangulo(linea: list, margen: float = 0.02) -> tuple[float, float, float, float]:
    """(sur, oeste, norte, este) de la polilínea con un margen en grados."""
    lons = [p[0] for p in linea]
    lats = [p[1] for p in linea]
    return (min(lats) - margen, min(lons) - margen, max(lats) + margen, max(lons) + margen)


# --------------------------------------------------------------------------- puntos de cobro (OSM)

def _centro(e: dict) -> tuple[float | None, float | None]:
    c = e.get("center") or e
    return c.get("lat"), c.get("lon")


def elementos_osm(linea: list, *, ruta_volcado: Path | None = None, http: httpx.Client | None = None,
                  dir_cache: Path | None = None) -> list[dict]:
    """Elementos OSM de peajes dentro del rectángulo de la ruta."""
    b = rectangulo(linea)
    volcado = ruta_volcado if ruta_volcado is not None else DATOS / "overpass_chile.json"
    if volcado.exists():
        return [
            e for e in json.loads(volcado.read_text())["elements"]
            if None not in _centro(e) and b[0] <= _centro(e)[0] <= b[2] and b[1] <= _centro(e)[1] <= b[3]
        ]

    consulta = (
        "[out:json][timeout:60];("
        'node["barrier"="toll_booth"]({0},{1},{2},{3});'
        'way["barrier"="toll_booth"]({0},{1},{2},{3});'
        'node["highway"="toll_gantry"]({0},{1},{2},{3});'
        ");out center tags;"
    ).format(*b)
    cache_dir = dir_cache if dir_cache is not None else DATOS / "cache"
    cache = cache_dir / f"overpass_{abs(zlib.crc32(consulta.encode())) % 10**8}.json"
    if cache.exists():
        return json.loads(cache.read_text())["elements"]

    cliente = http or httpx.Client()
    error: Exception | None = None
    for intento in range(4):
        try:
            r = cliente.post(ESPEJOS_OVERPASS[intento % len(ESPEJOS_OVERPASS)], data={"data": consulta},
                             headers={"User-Agent": UA}, timeout=httpx.Timeout(90.0, connect=10.0))
            r.raise_for_status()
            datos = r.json()
            cache_dir.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(datos))
            return datos["elements"]
        except (httpx.HTTPError, ValueError) as e:
            error = e
            time.sleep(3 * (intento + 1))
    raise servicio_no_disponible("No pude revisar los peajes ahora.", "peajes_fallo") from error


def _portico_de_plaza(a: dict, b: dict) -> bool:
    """Uno es un pórtico sin nombre y el otro una plaza con nombre."""
    return any(x["tipo"] == "pórtico" and x["nombre"] == SIN_NOMBRE and y["tipo"] == "plaza" and y["nombre"] != SIN_NOMBRE
               for x, y in ((a, b), (b, a)))


def cruzar_peajes(linea: list, elementos: list[dict], r_portico: float = RADIO_PORTICO_M,
                   r_plaza: float = RADIO_PLAZA_M) -> list[dict[str, Any]]:
    """Peajes que cruza la ruta, en el orden en que los cruza (función pura).

    Cada uno: {pos (m desde el inicio), dist, tipo, nombre, ref, lat, lon, osm, n}.
    """
    lat0 = sum(p[1] for p in linea) / len(linea)
    cerca: list[dict] = []
    for e in elementos:
        lat = e.get("lat") or e["center"]["lat"]
        lon = e.get("lon") or e["center"]["lon"]
        d, pos = proyectar((lon, lat), linea, lat0)
        t = e["tags"]
        tipo = "pórtico" if t.get("highway") == "toll_gantry" else "plaza"
        nombre = t.get("name") or t.get("operator") or SIN_NOMBRE
        if d > 60 or d > (r_portico if tipo == "pórtico" else r_plaza):
            continue
        cerca.append({"pos": pos, "dist": d, "tipo": tipo, "nombre": nombre, "ref": t.get("ref"),
                      "lat": lat, "lon": lon, "osm": f"{e['type']}/{e['id']}"})
    cerca.sort(key=lambda x: x["pos"])

    # Agrupar casetas del mismo peaje: mismo nombre y a menos de 500 m a lo largo de la ruta.
    # También si están en el mismo punto (a menos de MISMO_PUNTO_M) y uno no tiene nombre en OSM: es la
    # plaza y su pórtico (Túnel El Melón, Pichidangui), que si no se cobrarían dos veces. Se queda el nombrado.
    # Un pórtico sin nombre a menos de PORTICO_DE_PLAZA_M de una plaza con nombre también es esa plaza (en la
    # Ruta 68 el pórtico queda a unos 400 m de Lo Prado y de Zapata). Una plaza sin nombre a esa distancia no:
    # puede ser un lateral (el Lateral Zapata está a 1 km de la troncal).
    grupos: list[dict] = []
    for c in cerca:
        g = grupos[-1] if grupos else None
        if g and g["nombre"] == c["nombre"] and c["pos"] - g["pos"] < 500:
            g["n"] += 1
        elif g and c["pos"] - g["pos"] < MISMO_PUNTO_M and SIN_NOMBRE in (g["nombre"], c["nombre"]) \
                or g and c["pos"] - g["pos"] < PORTICO_DE_PLAZA_M and _portico_de_plaza(g, c):
            if g["nombre"] == SIN_NOMBRE and c["nombre"] != SIN_NOMBRE:
                g.update({k: c[k] for k in ("tipo", "nombre", "ref", "lat", "lon", "osm")})
            g["n"] += 1
        else:
            grupos.append({**c, "n": 1})
    return grupos


# --------------------------------------------------------------------------- tarifas

def cargar_tarifas(ruta: Path | None = None) -> list[dict]:
    return json.loads((ruta or DATOS / "tarifas_peajes_2026.json").read_text())["peajes"]


def metros(a: tuple[float, float], b: tuple[float, float]) -> float:
    k = math.cos(math.radians(a[0]))
    dx = math.radians(b[1] - a[1]) * R_TIERRA * k
    dy = math.radians(b[0] - a[0]) * R_TIERRA
    return math.hypot(dx, dy)


def buscar_tarifa(peaje: dict, tabla: list[dict]) -> dict | None:
    texto = f"{peaje['nombre']} {peaje.get('ref') or ''}".lower()
    for t in tabla:
        m = t["match"]
        if "texto" in m and m["texto"].lower() in texto:
            return t
        # Para códigos cortos (PA1 no debe calzar con PA14): expresión regular con límites.
        if "regex" in m and re.search(m["regex"], texto, re.I):
            return t
        if "coords" in m and metros(m["coords"], (peaje["lat"], peaje["lon"])) <= m["radio_m"]:
            return t
    return None


def categoria_por_ejes(ejes: int) -> str:
    """2 ejes -> camion_2_ejes; más de 2 -> camion_mas_2_ejes."""
    return "camion_2_ejes" if ejes <= 2 else "camion_mas_2_ejes"


@dataclass
class PeajesCotizados:
    categoria: str
    fuera_punta: float = 0.0
    punta: float = 0.0
    detalle: list[dict] = field(default_factory=list)      # un item por peaje, con o sin tarifa
    sin_tarifa: list[dict] = field(default_factory=list)   # NO suman: el total es un piso
    dudosos: list[str] = field(default_factory=list)       # tarifas con confianza media
    de_paso: list[dict] = field(default_factory=list)      # laterales junto a la ruta que no se pagan de paso


def cotizar_peajes(peajes: list[dict], tabla: list[dict], ejes: int = 2) -> PeajesCotizados:
    cat = categoria_por_ejes(ejes)
    res = PeajesCotizados(categoria=cat)
    for p in peajes:
        base = {"km": round(p["pos"] / 1000, 1), "tipo": p["tipo"], "nombre_osm": p["nombre"],
                "ref": p.get("ref"), "osm": p.get("osm"), "lat": p["lat"], "lon": p["lon"]}
        t = buscar_tarifa(p, tabla)
        if t and t.get("tipo") == "lateral" and p.get("dist", 0.0) > LATERAL_EN_LA_RUTA_M:
            res.de_paso.append({**base, "id": t["id"], "nombre": t["nombre"], "dist": round(p["dist"], 1)})
            continue
        if not t:
            res.sin_tarifa.append(p)
            res.detalle.append({**base, "id": None, "nombre": p["nombre"], "fp": None, "punta": None,
                                "origen": None, "fuente": None, "confianza": None})
            continue
        a, b = t[cat]["fp"], t[cat]["punta"]
        res.fuera_punta += a
        res.punta += b
        if t["confianza"] != "alta":
            res.dudosos.append(t["nombre"])
        res.detalle.append({**base, "id": t["id"], "nombre": t["nombre"], "fp": a, "punta": b,
                            "origen": "tabla", "fuente": t.get("fuente"), "confianza": t["confianza"]})
    return res


# --------------------------------------------------------------------------- detalle para la cotización

def promedio_por_tipo(tabla: list[dict], categoria: str, tipo: str) -> tuple[float, float] | None:
    """Promedio (fuera de punta, punta) de los peajes de ese `tipo` en la categoría."""
    filas = [t[categoria] for t in tabla if t.get("tipo") == tipo and categoria in t]
    if not filas:
        return None
    return (sum(t["fp"] for t in filas) / len(filas), sum(t["punta"] for t in filas) / len(filas))


def promedio_troncal(tabla: list[dict], categoria: str) -> tuple[float, float] | None:
    """Promedio (fuera de punta, punta) de los peajes `tipo == "troncal"` de la categoría.

    Los de `tipo` null (sin clasificar) y los urbanos o laterales no entran.
    """
    return promedio_por_tipo(tabla, categoria, "troncal")


# Código de pórtico de autopista urbana: «P05», «P6.1», «PA16», «P09 ...» (en el nombre o en la ref de OSM).
CODIGO_URBANO = re.compile(r"^P[A-Z]?\d+(\.\d+)?\b", re.I)


def es_portico_urbano(peaje: dict) -> bool:
    """Pórtico con código de autopista urbana: sin tarifa se estima con los urbanos, no con los troncales."""
    return peaje.get("tipo") == "pórtico" and any(
        CODIGO_URBANO.match(x or "") for x in (peaje.get("ref"), peaje.get("nombre_osm"), peaje.get("nombre")))


def peajes_en_ruta(polilinea: list, ejes: int, sentido: str = "ida", *, elementos: list[dict] | None = None,
                   tabla: list[dict] | None = None, ruta_volcado: Path | None = None,
                   http: httpx.Client | None = None, dir_cache: Path | None = None) -> list[dict]:
    """Peajes que cruza la ruta, ordenados por km, con su tarifa base (sin montos dictados).

    Cada uno: {id, nombre, km, sentido, fp, punta, origen ("tabla" | "estimado"), confianza, fuente}.
    Sin tarifa en la tabla se estima con el promedio de los troncales (o de los urbanos, si es un pórtico con
    código de autopista urbana), y queda como `estimado`.
    """
    if elementos is None:
        elementos = elementos_osm(polilinea, ruta_volcado=ruta_volcado, http=http, dir_cache=dir_cache)
    tabla = tabla if tabla is not None else cargar_tarifas()
    cotizados = cotizar_peajes(cruzar_peajes(polilinea, elementos), tabla, ejes)
    estimaciones = {
        tipo: (promedio, fuente) for tipo, fuente in (("troncal", "Promedio de los peajes troncales de la tabla"),
                                                      ("urbano", "Promedio de los pórticos urbanos de la tabla"))
        if (promedio := promedio_por_tipo(tabla, cotizados.categoria, tipo))
    }

    salida = []
    for d in cotizados.detalle:
        if d["id"] is not None:
            salida.append({"id": d["id"], "nombre": d["nombre"], "km": d["km"], "sentido": sentido,
                           "fp": round(d["fp"]), "punta": round(d["punta"]), "origen": "tabla",
                           "confianza": d["confianza"], "fuente": d["fuente"]})
        else:
            tipo = "urbano" if es_portico_urbano(d) and "urbano" in estimaciones else "troncal"
            promedio, fuente = estimaciones.get(tipo, (None, None))
            salida.append({"id": "OSM-" + str(d["osm"]).replace("/", "-"), "nombre": d["nombre"], "km": d["km"],
                           "sentido": sentido, "fp": round(promedio[0]) if promedio else 0,
                           "punta": round(promedio[1]) if promedio else 0, "origen": "estimado",
                           "confianza": "baja", "fuente": fuente})
    return sorted(salida, key=lambda x: x["km"])


def resolver_peajes(base: list[dict], manual: dict[str, Any] | None = None) -> dict[str, Any]:
    """Aplica los montos dictados (`peajes_manual`: id -> monto) y suma.

    Devuelve {"monto" (punta), "min" (fuera de punta), "max" (punta), "detalle"}. Un peaje dictado
    manda en ambos rangos y queda con `origen: "dictado"`; `origen_base` guarda el de la tarifa.
    """
    manual = manual or {}
    detalle, minimo, maximo = [], 0.0, 0.0
    for p in base:
        base_origen = p.get("origen_base", p["origen"])
        if p["id"] in manual and manual[p["id"]] is not None:
            monto = round(manual[p["id"]])
            minimo, maximo = minimo + monto, maximo + monto
            detalle.append({**p, "monto": monto, "origen": "dictado", "origen_base": base_origen})
        else:
            minimo, maximo = minimo + p["fp"], maximo + p["punta"]
            detalle.append({**p, "monto": p["punta"], "origen": base_origen, "origen_base": base_origen})
    return {"monto": round(maximo), "min": round(minimo), "max": round(maximo), "detalle": detalle}
