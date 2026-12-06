#!/usr/bin/env python3
"""Prueba mínima: ruta de camión con paradas usando OpenRouteService.

Uso:
    python3 spikes/ors_ruta.py "Santiago, Chile" "Quintero, Chile" "Papudo, Chile"

La clave se lee de ORS_API_KEY (entorno o archivo .env en la raíz del repo, que está
ignorado por git). Nunca la pegues en el código.

Qué hace:
  1. Geocodifica cada nombre (restringido a Chile).
  2. Pide la ruta con perfil de camión (driving-hgv), pasando por las paradas en orden.
  3. Imprime distancia y tiempo por tramo y el total.
  4. Pide extra_info "tollways" y muestra cuántos km de la ruta ORS marca como peaje.
  5. Guarda la polilínea en spikes/out/ruta.geojson (para cruzar después con las plazas).
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# api.openrouteservice.org dejó de existir el 2026-11-24 (responde 410); el servicio vive en api.heigit.org.
BASE = "https://api.heigit.org/openrouteservice"
BASE_GEOCODE = "https://api.heigit.org/pelias/v1"  # antes: /geocode
RAIZ = Path(__file__).resolve().parent.parent


def cargar_clave() -> str:
    clave = os.environ.get("ORS_API_KEY")
    env = RAIZ / ".env"
    if not clave and env.exists():
        for linea in env.read_text().splitlines():
            if linea.startswith("ORS_API_KEY="):
                clave = linea.split("=", 1)[1].strip().strip('"').strip("'")
    if not clave:
        sys.exit("Falta ORS_API_KEY (entorno o .env). Ver instrucciones en el chat.")
    return clave


def llamar(url: str, clave: str, cuerpo: dict | None = None) -> dict:
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(
        url,
        data=datos,
        headers={"Authorization": clave, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} en {url.split('?')[0]}: {e.read().decode()[:500]}")


def geocodificar(texto: str, clave: str) -> tuple[float, float, str]:
    q = urllib.parse.urlencode({"text": texto, "boundary.country": "CL", "size": 1})
    res = llamar(f"{BASE_GEOCODE}/search?{q}", clave)
    if not res.get("features"):
        sys.exit(f"No encontré '{texto}' en Chile.")
    f = res["features"][0]
    lon, lat = f["geometry"]["coordinates"]
    return lon, lat, f["properties"].get("label", texto)


def main() -> None:
    lugares = sys.argv[1:] or ["Santiago, Chile", "Quintero, Chile", "Papudo, Chile"]
    if len(lugares) < 2:
        sys.exit("Necesito al menos origen y destino.")
    clave = cargar_clave()

    puntos = []
    for lugar in lugares:
        lon, lat, etiqueta = geocodificar(lugar, clave)
        puntos.append([lon, lat])
        print(f"  {lugar!r:28} -> {etiqueta}  ({lat:.4f}, {lon:.4f})")

    cuerpo = {
        "coordinates": puntos,
        "instructions": True,  # con False ORS omite "segments" (distancia/tiempo por tramo)
        # Por defecto ORS busca calle apta para camión a 350 m del punto; en centros urbanos
        # (p. ej. Valparaíso) falla. -1 = sin límite de radio.
        "radiuses": [-1] * len(puntos),
        "extra_info": ["tollways"],
        # Valores de ejemplo de un camión de 2 ejes; ajustar al vehículo real.
        "options": {"profile_params": {"restrictions": {"weight": 12.0, "height": 3.8}}},
    }
    ruta = llamar(f"{BASE}/v2/directions/driving-hgv/geojson", clave, cuerpo)
    feat = ruta["features"][0]
    props = feat["properties"]

    print("\nTramos:")
    for i, seg in enumerate(props["segments"], 1):
        print(f"  {i}. {lugares[i-1]} -> {lugares[i]}: "
              f"{seg['distance']/1000:.1f} km, {seg['duration']/3600:.2f} h")
    tot = props["summary"]
    print(f"Total: {tot['distance']/1000:.1f} km, {tot['duration']/3600:.2f} h")

    # extra_info.tollways.values = [[desde_idx, hasta_idx, valor], ...]; valor 1 = peaje
    toll = props.get("extras", {}).get("tollways")
    if toll:
        n = len(feat["geometry"]["coordinates"])
        tramos = [v for v in toll["values"] if v[2] == 1]
        print(f"tollways: {len(tramos)} tramo(s) marcado(s) como peaje "
              f"({sum(v[1]-v[0] for v in tramos)} de {n} puntos de la polilínea)")
    else:
        print("tollways: ORS no devolvió el dato para esta ruta.")

    salida = RAIZ / "spikes" / "out"
    salida.mkdir(parents=True, exist_ok=True)
    # Mismo formato que ruta_valhalla.py (un Feature con lugares/km/horas), para que
    # cruzar_peajes.py lea cualquiera de los dos sin cambios.
    feat["properties"].update(
        {"lugares": lugares, "km": tot["distance"] / 1000, "horas": tot["duration"] / 3600}
    )
    (salida / "ruta.geojson").write_text(json.dumps(feat))
    print(f"Polilínea guardada en {salida / 'ruta.geojson'} "
          f"({len(feat['geometry']['coordinates'])} puntos)")


if __name__ == "__main__":
    main()
