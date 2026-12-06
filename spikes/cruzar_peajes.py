#!/usr/bin/env python3
"""Cruza la ruta (spikes/out/ruta.geojson) con plazas y pórticos de peaje de OpenStreetMap.

Uso:
    python3 spikes/cruzar_peajes.py [radio_porticos_m] [radio_plazas_m]   (por defecto 10 y 40)

Lee spikes/out/ruta.geojson (lo genera ruta_valhalla.py), consulta Overpass (sin clave)
por barrier=toll_booth y highway=toll_gantry en el rectángulo de la ruta, y lista los
que quedan cerca de la polilínea, en el orden en que la ruta los cruza. Los pórticos del
sentido contrario están en la otra calzada (15 a 20 m), así que con 10 m se descartan.
Varias casetas del mismo peaje (una por pista) se agrupan en una sola entrada.

Esto sirve para saber QUÉ peajes cruza la ruta. Falta unir cada uno con su tarifa del MOP.
"""
import json
import math
import sys
import zlib
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "spikes" / "out"
UA = "hackathon-prototipo-cotizador/0.1"
R_TIERRA = 6371000.0


def a_metros(lon, lat, lat0):
    k = math.cos(math.radians(lat0))
    return (math.radians(lon) * R_TIERRA * k, math.radians(lat) * R_TIERRA)


def proyectar(punto, linea, lat0):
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


def consultar_overpass(linea):
    lons = [p[0] for p in linea]
    lats = [p[1] for p in linea]
    m = 0.02
    b = (min(lats) - m, min(lons) - m, max(lats) + m, max(lons) + m)
    consulta = (
        "[out:json][timeout:60];("
        'node["barrier"="toll_booth"]({0},{1},{2},{3});'
        'way["barrier"="toll_booth"]({0},{1},{2},{3});'
        'node["highway"="toll_gantry"]({0},{1},{2},{3});'
        ");out center tags;"
    ).format(*b)
    # Si existe el volcado de todo Chile (overpass_chile.json), se filtra localmente: las rutas
    # largas piden rectángulos enormes que el Overpass público rechaza con 504.
    chile = SALIDA / "overpass_chile.json"
    if chile.exists():
        def pos(e):
            c = e.get("center") or e
            return c.get("lat"), c.get("lon")
        return [e for e in json.loads(chile.read_text())["elements"]
                if None not in pos(e) and b[0] <= pos(e)[0] <= b[2] and b[1] <= pos(e)[1] <= b[3]]
    # Caché por rectángulo: Overpass público falla a ratos (502/504) y no hace falta repetirlo.
    cache = SALIDA / f"overpass_{abs(zlib.crc32(consulta.encode())) % 10**8}.json"
    if cache.exists():
        return json.loads(cache.read_text())["elements"]
    espejos = ["https://overpass-api.de/api/interpreter",
               "https://overpass.kumi.systems/api/interpreter"]
    error = None
    for intento in range(4):
        url = espejos[intento % len(espejos)]
        req = urllib.request.Request(
            url,
            data=urllib.parse.urlencode({"data": consulta}).encode(),
            headers={"User-Agent": UA},
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                datos = json.load(r)
            cache.write_text(json.dumps(datos))
            return datos["elements"]
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            error = e
            time.sleep(3 * (intento + 1))
    sys.exit(f"Overpass no respondió tras 4 intentos: {error}")


def main() -> None:
    r_port = float(sys.argv[1]) if len(sys.argv) > 1 else 10.0
    r_plaza = float(sys.argv[2]) if len(sys.argv) > 2 else 40.0
    ruta = json.loads((SALIDA / "ruta.geojson").read_text())
    linea = ruta["geometry"]["coordinates"]
    lat0 = sum(p[1] for p in linea) / len(linea)

    cerca, descartados = [], []
    for e in consultar_overpass(linea):
        lat = e.get("lat") or e["center"]["lat"]
        lon = e.get("lon") or e["center"]["lon"]
        d, pos = proyectar((lon, lat), linea, lat0)
        t = e["tags"]
        tipo = "pórtico" if t.get("highway") == "toll_gantry" else "plaza"
        nombre = t.get("name") or t.get("operator") or "(sin nombre en OSM)"
        if d > 60:
            continue
        if d > (r_port if tipo == "pórtico" else r_plaza):
            descartados.append(f"km {pos/1000:.1f} {tipo} {nombre} (a {d:.0f} m)")
        else:
            cerca.append({"pos": pos, "dist": d, "tipo": tipo, "nombre": nombre,
                          "ref": t.get("ref"), "lat": lat, "lon": lon, "osm": f"{e['type']}/{e['id']}"})
    cerca.sort(key=lambda x: x["pos"])

    # Agrupar casetas del mismo peaje: mismo nombre y a menos de 500 m a lo largo de la ruta.
    grupos = []
    for c in cerca:
        if grupos and grupos[-1]["nombre"] == c["nombre"] and c["pos"] - grupos[-1]["pos"] < 500:
            grupos[-1]["n"] += 1
        else:
            grupos.append({**c, "n": 1})

    print(f"Ruta: {ruta['properties']['km']:.1f} km. Peajes en la ruta (pórticos <= {r_port:.0f} m, "
          f"plazas <= {r_plaza:.0f} m): {len(grupos)} (de {len(cerca)} elementos OSM)\n")
    for g in grupos:
        ref = f" [{g['ref']}]" if g["ref"] else ""
        print(f"  km {g['pos']/1000:6.1f}  {g['tipo']:8} {g['nombre']}{ref}  "
              f"({g['lat']:.4f}, {g['lon']:.4f}, a {g['dist']:.0f} m, {g['n']} elem.)")

    print(f"\nDescartados por estar en otra calzada o lejos ({len(descartados)}):")
    for x in sorted(descartados):
        print("  -", x)
    (SALIDA / "peajes_en_ruta.json").write_text(json.dumps(grupos, ensure_ascii=False, indent=1))
    print(f"\nGuardado en {SALIDA / 'peajes_en_ruta.json'}")


if __name__ == "__main__":
    main()
