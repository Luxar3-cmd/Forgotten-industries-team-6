#!/usr/bin/env python3
"""Pone tarifa a los peajes que cruza la ruta (spikes/out/peajes_en_ruta.json).

Uso:
    python3 spikes/cotizar_peajes.py [--ejes 2|3]

--ejes 2  camión de 2 ejes (por defecto)
--ejes 3  camión de más de 2 ejes (en algunas autopistas, 'con remolque'; ver tarifas_peajes_2026.json)

Une cada peaje detectado con su tarifa de spikes/tarifas_peajes_2026.json (transcrita de los
PDF del MOP) y suma. Como aún no se sabe a qué hora se cruza cada peaje, entrega dos totales:
todo fuera de punta (mínimo) y todo en punta (máximo). Lo que no tiene tarifa se lista aparte
y NO suma: el total es entonces un piso, no el valor completo.
"""
import json
import math
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
SPIKES = RAIZ / "spikes"


def metros(a, b):
    k = math.cos(math.radians(a[0]))
    dx = math.radians(b[1] - a[1]) * 6371000 * k
    dy = math.radians(b[0] - a[0]) * 6371000
    return math.hypot(dx, dy)


def buscar(peaje, tabla):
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


def main() -> None:
    cat = "camion_mas_2_ejes" if "--ejes" in sys.argv and sys.argv[sys.argv.index("--ejes") + 1] == "3" \
        else "camion_2_ejes"
    tabla = json.loads((SPIKES / "tarifas_peajes_2026.json").read_text())["peajes"]
    peajes = json.loads((SPIKES / "out" / "peajes_en_ruta.json").read_text())

    fp = punta = 0.0
    sin_tarifa, dudosos = [], []
    print(f"Categoría: {cat}. Tarifas MOP 2026, pesos chilenos.\n")
    print(f"  {'km':>5}  {'peaje':62} {'fuera punta':>11} {'punta':>9}  confianza")
    for p in peajes:
        t = buscar(p, tabla)
        if not t:
            sin_tarifa.append(p)
            print(f"  {p['pos']/1000:5.1f}  {p['nombre'][:60]:62} {'sin tarifa':>11} {'':>9}  -")
            continue
        a, b = t[cat]["fp"], t[cat]["punta"]
        fp += a
        punta += b
        if t["confianza"] != "alta":
            dudosos.append(t["nombre"])
        print(f"  {p['pos']/1000:5.1f}  {t['nombre'][:60]:62} {a:>11,.0f} {b:>9,.0f}  {t['confianza']}")

    print(f"\nTotal de peajes con tarifa: ${fp:,.0f} (todo fuera de punta) a ${punta:,.0f} (todo en punta)")
    if sin_tarifa:
        print(f"\nOJO: {len(sin_tarifa)} punto(s) de cobro sin tarifa asignada, NO incluidos en el total:")
        for p in sin_tarifa:
            print(f"  - km {p['pos']/1000:.1f}, ({p['lat']:.4f}, {p['lon']:.4f}), {p['tipo']}")
    if dudosos:
        print("\nTarifas asignadas con confianza media (por confirmar):")
        for n in dudosos:
            print(f"  - {n}")


if __name__ == "__main__":
    main()
