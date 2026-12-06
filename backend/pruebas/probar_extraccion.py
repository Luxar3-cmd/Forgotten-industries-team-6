#!/usr/bin/env python3
"""Prueba de la extracción contra Mistral de verdad, con frases típicas de camionero.

Uso, desde backend/ y con MISTRAL_API_KEY en el entorno o en .env (raíz del repo):
    python3 pruebas/probar_extraccion.py            # todas
    python3 pruebas/probar_extraccion.py viaje      # solo pedidos (o: correccion, imprevistos)

Por cada frase muestra lo que entendió y marca con ✗ lo que no calza con lo esperado.
Cuesta unas 14 llamadas cortas a Mistral.
"""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from servicios.extraccion import (  # noqa: E402
    ErrorExtraccion, extraer_viaje, interpretar_correccion, extraer_imprevistos,
)

HOY = date(2026, 12, 6)  # domingo

# (frase, lo esperado: solo las claves que se revisan)
VIAJES = [
    ("Flete de Santiago a La Serena, 3 toneladas, cliente Juan",
     {"origen": "Santiago", "destino": "La Serena", "cliente": "Juan", "incluye_retorno": True}),
    ("Tengo que llevar 10 toneladas de Santiago a Papudo pasando por Quintero, es pa la Rosa",
     {"origen": "Santiago", "destino": "Papudo", "paradas": ["Quintero"], "cliente": "Rosa"}),
    ("oye cotízame un viaje de Concón a Concepción el viernes, carga seca, vuelvo vacío",
     {"origen": "Concón", "destino": "Concepción", "incluye_retorno": True, "fecha": "2026-12-11"}),
    ("de santiago a la cerena mañana, solo ida porque me traigo carga de vuelta",
     {"destino": "La Serena", "incluye_retorno": False, "fecha": "2026-12-07"}),
    ("llevo unos fierros a Talca para Ferretería Sur, es frágil y necesitan factura",
     {"destino": "Talca", "cliente": "Ferretería Sur", "faltan": ["origen"]}),
    ("Quilicura a Puerto Montt con parada en Temuco, 25 toneladas de cemento",
     {"origen": "Quilicura", "destino": "Puerto Montt", "paradas": ["Temuco"]}),
]

BORRADOR = {
    "datos": {"origen": "Santiago", "paradas": [], "destino": "La Serena", "carga": "3 t",
              "cliente": "Juan", "incluye_retorno": True, "dias_viaje": {"valor": 2, "origen": "propuesto_ia"}},
    "costos": {"alojamiento": {"valor": 50000}, "comida": {"valor": 30000}},
    "precio_cliente": {"valor": 727000, "origen": "margen_camionero"},
}
CORRECCIONES = [
    ("son 3 días, no 2", {"cambios": {"dias_viaje": 3}}),
    ("le voy a cobrar 900 lucas", {"cambios": {"precio_cliente": 900000}}),
    ("son 3 días y le cobro un palo", {"cambios": {"dias_viaje": 3, "precio_cliente": 1000000}}),
    ("no, es solo ida, me vengo con carga", {"cambios": {"incluye_retorno": False}}),
    ("el hotel me sale 35 mil la noche", {"cambios": {"alojamiento_dia": 35000}}),
    ("cámbialo a 40", {"no_entendi": False}),  # debería ser ambiguo
    ("qué hora es", {"no_entendi": True}),
]

IMPREVISTOS = [
    ("pinché una rueda, 45 lucas, y el diésel me salió 20 lucas más caro",
     {"n_imprevistos": 1, "monto_0": 45000, "diesel": 220000, "peajes_igual": True}),
    ("tuve que contratar otro chofer por dos días, 120 mil, y me pasaron un parte de 80 lucas",
     {"n_imprevistos": 2, "sin_ajustes": True}),
]


def revisar(obtenido: dict, esperado: dict) -> list[str]:
    malos = []
    for k, v in esperado.items():
        if k == "n_imprevistos":
            real = len(obtenido["imprevistos"])
        elif k == "monto_0":
            real = obtenido["imprevistos"][0]["monto_clp"] if obtenido["imprevistos"] else None
        elif k == "peajes_igual":
            real = "peajes" not in obtenido["ajustes_reales"]
        elif k == "sin_ajustes":
            real = not obtenido["ajustes_reales"]
        elif k in ("diesel",):
            real = obtenido["ajustes_reales"].get(k)
        elif k == "cambios":
            real = obtenido["cambios"]
        else:
            real = obtenido.get(k)
        if real != v:
            malos.append(f"{k}: esperaba {v!r}, salió {real!r}")
    return malos


def correr(nombre, casos, fn):
    print(f"\n=== {nombre} ===")
    fallas = 0
    for frase, esperado in casos:
        try:
            res = fn(frase)
        except ErrorExtraccion as e:
            print(f"✗ «{frase}»\n    ERROR: {e}")
            fallas += 1
            continue
        malos = revisar(res, esperado)
        fallas += bool(malos)
        print(f"{'✗' if malos else '✓'} «{frase}»\n    {json.dumps(res, ensure_ascii=False)}")
        for m in malos:
            print(f"    ✗ {m}")
    return fallas


def main():
    solo = sys.argv[1] if len(sys.argv) > 1 else None
    total = 0
    if solo in (None, "viaje"):
        total += correr("Pedidos", VIAJES, lambda t: extraer_viaje(t, HOY))
    if solo in (None, "correccion"):
        total += correr("Correcciones", CORRECCIONES, lambda t: interpretar_correccion(t, BORRADOR))
    if solo in (None, "imprevistos"):
        cotizado = {"diesel": 200000, "peajes": 42000}
        total += correr("Post viaje", IMPREVISTOS, lambda t: extraer_imprevistos(t, cotizado))
    print(f"\n{total} frase(s) con diferencias.")


if __name__ == "__main__":
    main()
