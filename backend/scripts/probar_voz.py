#!/usr/bin/env python3
"""Prueba manual de /voz/transcribir contra Voxtral de verdad (gasta créditos de Mistral).

Uso, desde la carpeta backend/:
    .venv/bin/python scripts/probar_voz.py ~/Downloads/nota.m4a
    .venv/bin/python scripts/probar_voz.py nota.m4a --palabras lucas,Quintero,Actros

Pasa el audio por el mismo camino que el endpoint (tipo de audio, tamaño, duración, ruido,
timeout y reintento), con el cliente real de Mistral, e imprime lo que el endpoint respondería.
Úsalo con un audio grabado en el iPhone (Notas de voz da .m4a; el micrófono de Safari da
audio/mp4) y con jerga real: «lucas», «Quintero», «el Actros».

`--palabras` lista palabras que esperas oír, separadas por comas, y dice cuáles aparecen en el
texto (sin distinguir mayúsculas ni tildes). El texto transcrito se imprime aquí en tu terminal;
el backend, en cambio, nunca lo deja en los logs.

La clave se lee de MISTRAL_API_KEY (entorno, backend/.env o .env en la raíz del repo).
"""
from __future__ import annotations

import argparse
import asyncio
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import Config  # noqa: E402
from app.errores import ErrorNegocio  # noqa: E402
from app.llm import ClienteMistral  # noqa: E402
from app.modulos.voz import servicio  # noqa: E402

TIPOS = {
    ".webm": "audio/webm",
    ".ogg": "audio/ogg",
    ".oga": "audio/ogg",
    ".mp4": "audio/mp4",
    ".m4a": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".mpeg": "audio/mpeg",
    ".wav": "audio/wav",
}


def sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("archivo", type=Path)
    ap.add_argument("--tipo", help="tipo de audio si la extensión no alcanza (p. ej. audio/mp4)")
    ap.add_argument("--palabras", default="", help="palabras esperadas, separadas por comas")
    args = ap.parse_args()

    if not args.archivo.is_file():
        print(f"No encuentro {args.archivo}.", file=sys.stderr)
        return 2
    tipo = args.tipo or TIPOS.get(args.archivo.suffix.lower())
    if not tipo:
        print(f"No sé qué tipo es «{args.archivo.suffix}». Pasa --tipo audio/mp4, por ejemplo.", file=sys.stderr)
        return 2
    config = Config.cargar()
    if not config.mistral_api_key:
        print("Falta MISTRAL_API_KEY (entorno, backend/.env o .env en la raíz).", file=sys.stderr)
        return 2

    audio = args.archivo.read_bytes()
    print(f"Audio: {args.archivo.name}, {len(audio) / 1024:.0f} KB, tipo {tipo}, modelo {config.mistral_modelo_transcripcion}")

    inicio = time.monotonic()
    try:
        r = asyncio.run(servicio.transcribir_audio(audio, tipo, ClienteMistral(config)))
    except ErrorNegocio as e:
        print(f"\nEl endpoint respondería {e.status}: {e.detalle} {e.pregunta or ''}".rstrip() + f"  [{e.codigo}]")
        return 1
    seg = time.monotonic() - inicio

    print(f"\nEl endpoint respondería 200 en {seg:.1f} s (duracion_s={r.duracion_s}):\n")
    print(f"  «{r.texto}»\n")

    esperadas = [p.strip() for p in args.palabras.split(",") if p.strip()]
    if esperadas:
        texto = sin_tildes(r.texto)
        for p in esperadas:
            print(f"  {'sí ' if sin_tildes(p) in texto else 'NO '} {p}")
        return 0 if all(sin_tildes(p) in texto for p in esperadas) else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
