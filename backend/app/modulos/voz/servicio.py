"""Audio -> texto: validaciones, duración y manejo de fallas de Voxtral.

Este módulo solo adapta `llm.transcribir`; no sabe cómo se habla con Mistral. Así, quien
trabaje en Voxtral puede cambiar `llm.py` sin tocar las reglas de aquí.

Reglas (prompt 02-A):
- Formatos: webm, ogg, mp4, m4a, mpeg y wav. Safari en iPhone graba `audio/mp4`.
- Máximo 10 MB, rechazado antes de llamar a Mistral.
- Audio vacío o de menos de 0,5 s -> 422 «No te escuché. ¿Me lo repites?».
- Texto con menos de 2 palabras con letras -> 422 «Había mucho ruido.», salvo una respuesta corta
  («sí», «no», «dale»…) cuando la app hizo una pregunta (`espera_respuesta`).
- Mistral caído o sin responder en 30 s -> 503 «Me quedé sin conexión.»; un solo reintento
  silencioso, y solo si la primera falla no fue un timeout (para no pasar de ~30 s).
- El audio no se guarda en disco ni en la base, y los logs no llevan el texto.
"""
from __future__ import annotations

import asyncio
import io
import logging
import re
import subprocess
import wave
from dataclasses import dataclass

import httpx
from starlette.concurrency import run_in_threadpool

from ... import llm
from ...errores import ErrorNegocio

log = logging.getLogger("fletazo.voz")

MAX_BYTES = 10 * 1024 * 1024
MIN_DURACION_S = 0.5
MIN_PALABRAS = 2
# Respuestas de una palabra que valen solo si la app hizo una pregunta (`espera_respuesta`): sin
# pregunta, un ruido transcrito como «ya» no debe confirmar nada.
RESPUESTAS_CORTAS = {"si", "sí", "no", "dale", "ya", "ok", "okey", "listo", "claro", "exacto", "bueno", "perfecto"}
TIMEOUT_S = 30.0
TIMEOUT_FFPROBE_S = 10

# Tipo declarado por el navegador -> tipo que se le pasa a llm.transcribir.
# audio/m4a no es un tipo oficial: se manda como audio/mp4, que sí tiene extensión conocida.
FORMATOS: dict[str, str] = {
    "audio/webm": "audio/webm",
    "audio/ogg": "audio/ogg",
    "audio/mp4": "audio/mp4",
    "audio/m4a": "audio/mp4",
    "audio/mpeg": "audio/mpeg",
    "audio/wav": "audio/wav",
}

_TIEMPO_FFMPEG = re.compile(r"time=(\d+):(\d{2}):(\d{2}(?:\.\d+)?)")
_TIENE_LETRA = re.compile(r"[^\W\d_]", re.UNICODE)


@dataclass(frozen=True)
class Transcripcion:
    texto: str
    duracion_s: float | None


# --- errores con la voz de la marca -------------------------------------------------------

def formato_no_soportado() -> ErrorNegocio:
    return ErrorNegocio(415, "Ese formato de audio no lo puedo leer.", "audio_formato_no_soportado")


def audio_muy_pesado() -> ErrorNegocio:
    return ErrorNegocio(413, "Ese audio pesa demasiado.", "audio_muy_pesado", "¿Me lo mandas más corto?")


def audio_vacio() -> ErrorNegocio:
    return ErrorNegocio(422, "No llegó nada de audio.", "audio_vacio", "No te escuché. ¿Me lo repites?")


def audio_muy_corto() -> ErrorNegocio:
    return ErrorNegocio(422, "El audio duró muy poco.", "audio_muy_corto", "No te escuché. ¿Me lo repites?")


def mucho_ruido() -> ErrorNegocio:
    return ErrorNegocio(422, "Había mucho ruido.", "audio_ruido", "¿Me lo repites más cerca del teléfono?")


def sin_conexion() -> ErrorNegocio:
    return ErrorNegocio(503, "Me quedé sin conexión.", "sin_conexion", "¿Lo intentamos de nuevo?")


# --- validaciones ---------------------------------------------------------------------------

def normalizar_mime(content_type: str | None) -> str:
    """`audio/webm;codecs=opus` -> `audio/webm` (tipo que se le pasa a Mistral). 415 si no está en la lista."""
    base = (content_type or "").split(";")[0].strip().lower()
    if base not in FORMATOS:
        raise formato_no_soportado()
    return FORMATOS[base]


def es_respuesta_corta(texto: str) -> bool:
    """«Sí.», «¡Dale!»: una respuesta de una palabra de la lista."""
    return re.sub(r"[^\wáéíóúñ]", "", texto.lower()) in RESPUESTAS_CORTAS


def contar_palabras(texto: str) -> int:
    """Palabras con al menos una letra: «eh» cuenta 1, «...» y «12» no cuentan."""
    return sum(1 for p in texto.split() if _TIENE_LETRA.search(p))


def duracion_segundos(audio: bytes, mime: str) -> float | None:
    """Duración del audio, o None si no se pudo medir (en ese caso no se aplica el mínimo de 0,5 s).

    WAV se mide sin programas externos. Para el resto se usa ffprobe/ffmpeg por tubería (el audio
    no toca el disco). Un webm de MediaRecorder no trae la duración en la cabecera, por eso hay
    un segundo intento decodificando con ffmpeg. Un mp4 con el índice al final no se puede medir
    por tubería; el de Safari es fragmentado y sí.
    """
    if mime == "audio/wav":
        try:
            with wave.open(io.BytesIO(audio)) as w:
                if w.getframerate() > 0:
                    return round(w.getnframes() / w.getframerate(), 2)
        except (wave.Error, EOFError):
            pass
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", "-i", "pipe:0"],
            input=audio, capture_output=True, timeout=TIMEOUT_FFPROBE_S,
        )
        valor = r.stdout.decode(errors="ignore").strip()
        if r.returncode == 0 and valor and valor != "N/A":
            return round(float(valor), 2)
        r = subprocess.run(
            ["ffmpeg", "-v", "info", "-i", "pipe:0", "-f", "null", "-"],
            input=audio, capture_output=True, timeout=TIMEOUT_FFPROBE_S,
        )
        tiempos = _TIEMPO_FFMPEG.findall(r.stderr.decode(errors="ignore"))
        if tiempos:
            h, m, s = tiempos[-1]
            return round(int(h) * 3600 + int(m) * 60 + float(s), 2)
    except (OSError, subprocess.SubprocessError, ValueError):
        pass  # sin ffmpeg instalado o audio ilegible: se sigue sin duración
    return None


# --- llamada a Voxtral -----------------------------------------------------------------------

async def _llamar_voxtral(audio: bytes, mime: str, cliente: llm.ClienteLLM) -> str:
    """Una llamada con tope de TIMEOUT_S. Un timeout se vuelve 503 de inmediato; una falla se reintenta una vez."""
    for intento in (1, 2):
        try:
            return await asyncio.wait_for(
                run_in_threadpool(llm.transcribir, audio, mime, cliente=cliente), timeout=TIMEOUT_S
            )
        except asyncio.TimeoutError as e:
            log.warning("transcripcion: sin respuesta de Voxtral en %.0f s", TIMEOUT_S)
            raise sin_conexion() from e
        except ErrorNegocio as e:
            if e.codigo == "voz_sin_clave":  # falta configurar la clave: reintentar no sirve
                raise
            falla: Exception = e
        except httpx.HTTPError as e:
            falla = e
        log.warning("transcripcion: falló el intento %d (%s)", intento, type(falla).__name__)
        if intento == 2:
            raise sin_conexion() from falla
    raise AssertionError("inalcanzable")  # pragma: no cover


async def transcribir_audio(audio: bytes, content_type: str | None, cliente: llm.ClienteLLM,
                           espera_respuesta: bool = False) -> Transcripcion:
    mime = normalizar_mime(content_type)
    if len(audio) > MAX_BYTES:
        raise audio_muy_pesado()
    if not audio:
        raise audio_vacio()

    duracion = await run_in_threadpool(duracion_segundos, audio, mime)
    if duracion is not None and duracion < MIN_DURACION_S:
        raise audio_muy_corto()

    texto = (await _llamar_voxtral(audio, mime, cliente)).strip()
    if contar_palabras(texto) < MIN_PALABRAS and not (espera_respuesta and es_respuesta_corta(texto)):
        log.info("transcripcion: ruido (%d caracteres, duracion_s=%s)", len(texto), duracion)
        raise mucho_ruido()

    log.info("transcripcion: ok (%d caracteres, duracion_s=%s)", len(texto), duracion)
    return Transcripcion(texto=texto, duracion_s=duracion)
