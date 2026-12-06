#!/usr/bin/env python3
"""Prueba mínima SIN clave: ruta de camión con paradas usando Valhalla público.

Uso:
    python3 spikes/ruta_valhalla.py "Santiago, Chile" "Quintero, Chile" "Papudo, Chile"

Servicios públicos de OpenStreetMap (uso razonable, no para producción):
  - Nominatim para geocodificar (máx. 1 consulta por segundo).
  - valhalla1.openstreetmap.de para la ruta con perfil de camión.

Imprime km y horas por tramo, si Valhalla marca peaje en cada tramo, y guarda la
polilínea en spikes/out/ruta.geojson para cruzarla después con las plazas de peaje.
"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
UA = "hackathon-prototipo-cotizador/0.1"


def pedir(url: str, cuerpo: dict | None = None):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(
        url, data=datos, headers={"User-Agent": UA, "Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} en {url.split('?')[0]}: {e.read().decode()[:400]}")


def geocodificar(texto: str) -> tuple[float, float, str]:
    q = urllib.parse.urlencode(
        {"q": texto, "countrycodes": "cl", "format": "json", "limit": 1}
    )
    res = pedir(f"https://nominatim.openstreetmap.org/search?{q}")
    if not res:
        sys.exit(f"No encontré '{texto}' en Chile.")
    time.sleep(1.1)  # política de uso de Nominatim
    return float(res[0]["lat"]), float(res[0]["lon"]), res[0]["display_name"]


def decodificar(poly: str, precision: int = 6) -> list[list[float]]:
    """Polilínea codificada de Valhalla (precisión 6) -> [[lon, lat], ...]."""
    coords, i, lat, lon = [], 0, 0, 0
    f = 10.0**precision
    while i < len(poly):
        for eje in (0, 1):
            desp, res = 0, 0
            while True:
                b = ord(poly[i]) - 63
                i += 1
                res |= (b & 0x1F) << desp
                desp += 5
                if b < 0x20:
                    break
            d = ~(res >> 1) if res & 1 else res >> 1
            if eje == 0:
                lat += d
            else:
                lon += d
        coords.append([lon / f, lat / f])
    return coords


def main() -> None:
    lugares = sys.argv[1:] or ["Santiago, Chile", "Quintero, Chile", "Papudo, Chile"]
    if len(lugares) < 2:
        sys.exit("Necesito al menos origen y destino.")

    puntos = []
    for lugar in lugares:
        lat, lon, etiqueta = geocodificar(lugar)
        puntos.append({"lat": lat, "lon": lon})
        print(f"  {lugar!r:26} -> {etiqueta[:60]}  ({lat:.4f}, {lon:.4f})")

    cuerpo = {
        "locations": puntos,
        "costing": "truck",
        # Valores de ejemplo de un camión de 2 ejes; ajustar al vehículo real.
        "costing_options": {"truck": {"weight": 12, "height": 3.8, "axle_count": 2}},
        "units": "kilometers",
    }
    trip = pedir("https://valhalla1.openstreetmap.de/route", cuerpo)["trip"]

    print("\nTramos:")
    linea = []
    for i, tramo in enumerate(trip["legs"], 1):
        s = tramo["summary"]
        print(f"  {i}. {lugares[i-1]} -> {lugares[i]}: {s['length']:.1f} km, "
              f"{s['time']/3600:.2f} h, peaje según Valhalla: "
              f"{'sí' if s.get('has_toll') else 'no'}")
        pts = decodificar(tramo["shape"])
        linea += pts if not linea else pts[1:]
    t = trip["summary"]
    print(f"Total: {t['length']:.1f} km, {t['time']/3600:.2f} h")

    geo = {
        "type": "Feature",
        "properties": {"lugares": lugares, "km": t["length"], "horas": t["time"] / 3600},
        "geometry": {"type": "LineString", "coordinates": linea},
    }
    salida = RAIZ / "spikes" / "out"
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "ruta.geojson").write_text(json.dumps(geo))
    print(f"Polilínea guardada en {salida / 'ruta.geojson'} ({len(linea)} puntos)")


if __name__ == "__main__":
    main()
