#!/usr/bin/env python3
"""Descarga una vez los puntos de cobro de OpenStreetMap de todo Chile a data/overpass_chile.json.

El Overpass público responde 502/504 con rutas largas, así que el backend prefiere este volcado
(ver `peajes.elementos_osm`). Se baja por franjas de latitud para no pedir un rectángulo enorme;
si una franja falla tras varios intentos queda anotada en `_faltan` y se puede repetir.

Uso (desde backend/):
    .venv/bin/python scripts/bajar_overpass_chile.py [--salida data/overpass_chile.json]

Datos © colaboradores de OpenStreetMap, licencia ODbL.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ESPEJOS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
UA = "fletexible-backend/0.1 (descarga unica de peajes)"
SUR, NORTE, OESTE, ESTE = -56.0, -17.0, -76.0, -66.0
PASO_LAT = 3.0
INTENTOS = 5


def consulta(sur: float, norte: float) -> str:
    caja = f"{sur},{OESTE},{norte},{ESTE}"
    return (
        "[out:json][timeout:180];("
        f'node["barrier"="toll_booth"]({caja});'
        f'way["barrier"="toll_booth"]({caja});'
        f'node["highway"="toll_gantry"]({caja});'
        ");out center tags;"
    )


def bajar_franja(http: httpx.Client, sur: float, norte: float) -> list[dict] | None:
    for intento in range(INTENTOS):
        try:
            r = http.post(ESPEJOS[intento % len(ESPEJOS)], data={"data": consulta(sur, norte)},
                          headers={"User-Agent": UA}, timeout=httpx.Timeout(200.0, connect=15.0))
            r.raise_for_status()
            return r.json()["elements"]
        except (httpx.HTTPError, ValueError, KeyError) as e:
            print(f"  franja {sur}..{norte}: intento {intento + 1} falló ({type(e).__name__})", file=sys.stderr)
            time.sleep(5 * (intento + 1))
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--salida", type=Path, default=Path(__file__).resolve().parent.parent / "data" / "overpass_chile.json")
    args = ap.parse_args()

    elementos: dict[str, dict] = {}
    faltan: list[str] = []
    with httpx.Client() as http:
        sur = SUR
        while sur < NORTE:
            norte = min(sur + PASO_LAT, NORTE)
            print(f"Bajando {sur}..{norte}")
            franja = bajar_franja(http, sur, norte)
            if franja is None:
                faltan.append(f"{sur},{norte}")
            else:
                for e in franja:  # un elemento en el borde puede venir en dos franjas
                    elementos[f"{e['type']}/{e['id']}"] = e
            sur = norte

    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(json.dumps({"elements": list(elementos.values()), "_faltan": faltan}, ensure_ascii=False))
    print(f"{len(elementos)} puntos de cobro guardados en {args.salida}")
    if faltan:
        print(f"Faltan franjas (repite el script): {faltan}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
