"""POST /voz/transcribir: el mockup manda el audio grabado y recibe el texto."""
from __future__ import annotations

from fastapi import APIRouter, File, Request, UploadFile
from pydantic import BaseModel

from ... import llm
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
async def transcribir(request: Request, audio: UploadFile = File(...)) -> TranscripcionRespuesta:
    servicio.normalizar_mime(audio.content_type)  # 415 antes de leer el cuerpo
    # Se lee un byte de más para saber si pasa de 10 MB sin cargar un archivo enorme en memoria.
    contenido = await audio.read(servicio.MAX_BYTES + 1)
    r = await servicio.transcribir_audio(contenido, audio.content_type, cliente_llm(request))
    return TranscripcionRespuesta(texto=r.texto, duracion_s=r.duracion_s)
