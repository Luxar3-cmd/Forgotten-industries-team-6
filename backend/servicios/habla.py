"""Texto a voz con ElevenLabs: la app le responde hablando al camionero.

El frontend arma la frase ("Santiago a La Serena: 727 mil. ¿Lo fletamos?") y la manda a
POST /voz/hablar; el backend llama a ElevenLabs y devuelve el audio MP3. La clave queda
en el servidor, nunca en el navegador.

Solo usa la biblioteca estándar. Configuración (entorno o .env en la raíz del repo, ignorado por git):
    ELEVENLABS_API_KEY=...
    ELEVENLABS_VOICE_ID=...            # voz elegida; ver pruebas/probar_habla.py voces
    ELEVENLABS_MODEL=eleven_multilingual_v2   # opcional
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

URL_BASE = "https://api.elevenlabs.io/v1"
MODELO_POR_DEFECTO = "eleven_multilingual_v2"
FORMATO = "mp3_44100_128"
MAX_CARACTERES = 400  # frases cortas: cuidan los créditos y suenan más naturales
RAIZ = Path(__file__).resolve().parents[2]
CACHE = RAIZ / "backend" / "cache_voz"  # mismas frases no se vuelven a cobrar


class ErrorHabla(Exception):
    """Falló ElevenLabs. El endpoint responde 502 y el frontend usa la voz del navegador."""


def _leer_env(nombre: str) -> str | None:
    valor = os.environ.get(nombre)
    env = RAIZ / ".env"
    if not valor and env.exists():
        for linea in env.read_text().splitlines():
            if linea.startswith(nombre + "="):
                valor = linea.split("=", 1)[1].strip().strip('"').strip("'")
    return valor or None


def _llamar(metodo: str, ruta: str, cuerpo: dict | None = None, aceptar: str = "application/json") -> bytes:
    clave = _leer_env("ELEVENLABS_API_KEY")
    if not clave:
        raise ErrorHabla("Falta ELEVENLABS_API_KEY (entorno o .env en la raíz del repo).")
    req = urllib.request.Request(
        URL_BASE + ruta,
        method=metodo,
        data=json.dumps(cuerpo).encode() if cuerpo is not None else None,
        headers={"xi-api-key": clave, "Content-Type": "application/json", "Accept": aceptar},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise ErrorHabla(f"ElevenLabs respondió HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from e
    except (urllib.error.URLError, TimeoutError) as e:
        raise ErrorHabla(f"No pude conectar con ElevenLabs: {e}") from e


def preparar_texto(texto: str) -> str:
    """Deja la frase lista para leerse en voz alta: sin símbolos raros y con montos legibles."""
    t = " ".join(str(texto).split())
    # "$ 727.000" -> "727 mil pesos"; "$ 1.250.000" -> "1 millón 250 mil pesos"
    t = re.sub(r"\$\s*([\d.]+)", lambda m: _monto_hablado(int(m.group(1).replace(".", ""))), t)
    t = t.replace("·", ",").replace("—", ",")
    return t[:MAX_CARACTERES]


def _monto_hablado(n: int) -> str:
    millones, resto = divmod(n, 1_000_000)
    miles, unidades = divmod(resto, 1000)
    partes = []
    if millones:
        partes.append("un millón" if millones == 1 else f"{millones} millones")
    if miles:
        partes.append(f"{miles} mil")
    if unidades:
        partes.append(str(unidades))
    if not partes:
        return "0 pesos"
    return " ".join(partes) + (" de pesos" if millones and not miles and not unidades else " pesos")


def sintetizar(texto: str) -> bytes:
    """Frase -> audio MP3. Usa caché en disco para no pagar dos veces la misma frase."""
    voz = _leer_env("ELEVENLABS_VOICE_ID")
    if not voz:
        raise ErrorHabla("Falta ELEVENLABS_VOICE_ID. Elige una con: python3 pruebas/probar_habla.py voces")
    modelo = _leer_env("ELEVENLABS_MODEL") or MODELO_POR_DEFECTO
    frase = preparar_texto(texto)
    if not frase:
        raise ErrorHabla("No hay texto para leer.")

    llave = hashlib.sha1(f"{voz}|{modelo}|{frase}".encode()).hexdigest()
    archivo = CACHE / f"{llave}.mp3"
    if archivo.exists():
        return archivo.read_bytes()

    audio = _llamar(
        "POST",
        f"/text-to-speech/{voz}?output_format={FORMATO}",
        {
            "text": frase,
            "model_id": modelo,
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
        },
        aceptar="audio/mpeg",
    )
    CACHE.mkdir(parents=True, exist_ok=True)
    archivo.write_bytes(audio)
    return audio


def listar_voces() -> list[dict]:
    """Voces disponibles en la cuenta, para elegir una que suene bien en español."""
    datos = json.loads(_llamar("GET", "/voices"))
    voces = []
    for v in datos.get("voices", []):
        etiquetas = v.get("labels") or {}
        voces.append({
            "voice_id": v.get("voice_id"),
            "nombre": v.get("name"),
            "acento": etiquetas.get("accent"),
            "genero": etiquetas.get("gender"),
            "idioma": etiquetas.get("language"),
            "uso": etiquetas.get("use_case") or etiquetas.get("use case"),
        })
    return voces
