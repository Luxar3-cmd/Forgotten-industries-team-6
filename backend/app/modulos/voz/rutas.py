"""POST /voz/transcribir: el mockup manda el audio grabado y recibe el texto.
POST /voz/hablar: el camino inverso, texto -> MP3 con la voz de la app (servicios/habla.py)."""
from __future__ import annotations

import os

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from servicios import habla  # backend/servicios (ElevenLabs, con caché en disco)

from ... import llm
from ...config import BACKEND, _leer_env_archivo
from ...errores import ErrorNegocio
from ...esquemas import ErrorRespuesta
from . import servicio

router = APIRouter(prefix="/voz", tags=["voz"])


class TranscripcionRespuesta(BaseModel):
    texto: str
    duracion_s: float | None = None


def cliente_llm(request: Request) -> llm.ClienteLLM:
    """Cliente de Mistral de la app. Los tests dejan uno falso en `app.state.cliente_llm`."""
    estado = request.app.state
    if getattr(estado, "cliente_llm", None) is None:
        estado.cliente_llm = llm.ClienteMistral(estado.config)
    return estado.cliente_llm


@router.post(
    "/transcribir",
    response_model=TranscripcionRespuesta,
    responses={
        413: {"model": ErrorRespuesta},
        415: {"model": ErrorRespuesta},
        422: {"model": ErrorRespuesta},
        503: {"model": ErrorRespuesta},
    },
)
async def transcribir(request: Request, audio: UploadFile = File(...),
                      espera_respuesta: bool = Form(False)) -> TranscripcionRespuesta:
    servicio.normalizar_mime(audio.content_type)  # 415 antes de leer el cuerpo
    # Se lee un byte de más para saber si pasa de 10 MB sin cargar un archivo enorme en memoria.
    contenido = await audio.read(servicio.MAX_BYTES + 1)
    r = await servicio.transcribir_audio(contenido, audio.content_type, cliente_llm(request), espera_respuesta)
    return TranscripcionRespuesta(texto=r.texto, duracion_s=r.duracion_s)


class TextoHablar(BaseModel):
    texto: str


@router.post("/hablar", responses={200: {"content": {"audio/mpeg": {}}}, 502: {"model": ErrorRespuesta}})
def hablar(cuerpo: TextoHablar) -> Response:
    """Texto -> audio MP3. Si la voz falla responde 502 y el cliente usa la voz del navegador."""
    # habla.py busca sus claves en el entorno o en el .env de la raíz; aquí también valen las de backend/.env.
    for nombre, valor in _leer_env_archivo(BACKEND / ".env").items():
        if nombre.startswith("ELEVENLABS_") and valor:
            os.environ.setdefault(nombre, valor)
    try:
        audio = habla.sintetizar(cuerpo.texto)
    except habla.ErrorHabla as e:
        raise ErrorNegocio(502, "No pude generar la voz.", "voz_sin_audio") from e
    return Response(audio, media_type="audio/mpeg")
