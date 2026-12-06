#!/usr/bin/env python3
"""Corre cada caso de tests/casos_reales/ contra las APIs reales y compara con lo que cobraría el camionero.

Uso (desde backend/):
    .venv/bin/python scripts/validar_casos.py [--caso ID] [--dir tests/casos_reales]

Necesita MISTRAL_API_KEY y ORS_API_KEY en el entorno o en .env, y CNE_EMAIL / CNE_PASSWORD (o
DIESEL_PRECIO_RESPALDO_CLP) para el diésel. Lee el perfil guardado en la base del backend, pero
cotiza sobre una base temporal: no deja viajes ni cambia el perfil. Los casos con
`confirmado: false` no se corren.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session  # noqa: E402

from app.config import Config  # noqa: E402
from app.db import crear_motor, crear_tablas  # noqa: E402
from app.errores import ErrorNegocio  # noqa: E402
from app.main import crear_app  # noqa: E402
from app.modulos.perfil import servicio as perfil_servicio  # noqa: E402

CASOS = Path(__file__).resolve().parent.parent / "tests" / "casos_reales"


def clp(n: int | None) -> str:
    return "—" if n is None else f"${n:,}".replace(",", ".")


def cargar_casos(carpeta: Path, solo: str | None) -> list[dict]:
    casos = [json.loads(p.read_text()) for p in sorted(carpeta.glob("*.json"))]
    return [c for c in casos if solo is None or c["id"] == solo]


def perfil_guardado(config: Config):
    motor = crear_motor(config.db_url)
    with Session(motor) as s:
        try:
            return perfil_servicio.obtener_perfil(s, config)
        except ErrorNegocio:
            return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--caso")
    ap.add_argument("--dir", type=Path, default=CASOS)
    args = ap.parse_args()

    config = Config.cargar()
    casos = cargar_casos(args.dir, args.caso)
    if not casos:
        print("No hay casos que correr.", file=sys.stderr)
        return 1
    pendientes = [c for c in casos if not c.get("confirmado")]
    for c in pendientes:
        print(f"Pendiente de confirmar con el camionero: {c['id']} ({c.get('nota', '')})")
    a_correr = [c for c in casos if c.get("confirmado") and c.get("texto") and c.get("precio_camionero_clp")]
    if not a_correr:
        print("Ningún caso confirmado para correr.", file=sys.stderr)
        return 1

    perfil = perfil_guardado(config)
    if perfil is None:
        print("No hay perfil guardado en la base del backend. Guárdalo con PUT /perfil primero.", file=sys.stderr)
        return 1

    motor = crear_motor("sqlite://")
    crear_tablas(motor)
    filas = []
    with TestClient(crear_app(config, motor=motor)) as api:
        api.put("/perfil", json=perfil.model_dump(mode="json"))
        for c in a_correr:
            r = api.post("/borradores", json={"texto": c["texto"]})
            propio = c["precio_camionero_clp"]
            if r.status_code != 201:
                filas.append((c["id"], c.get("ruta", ""), None, propio, f"{r.status_code}: {r.json().get('detalle')}"))
                continue
            b = r.json()
            avisos = f"{len(b['avisos'])} aviso(s)" if b["avisos"] else ""
            filas.append((c["id"], c.get("ruta", ""), b["precio_cliente"], propio, avisos))

    print(f"\n{'caso':14} {'ruta':26} {'app':>12} {'camionero':>12} {'diferencia':>12} {'%':>7}  notas")
    for id_, ruta, app_, propio, nota in filas:
        if app_ is None:
            print(f"{id_:14} {ruta[:26]:26} {'—':>12} {clp(propio):>12} {'—':>12} {'—':>7}  {nota}")
            continue
        dif = app_ - propio
        print(f"{id_:14} {ruta[:26]:26} {clp(app_):>12} {clp(propio):>12} {clp(dif):>12} {dif / propio:>+7.0%}  {nota}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
