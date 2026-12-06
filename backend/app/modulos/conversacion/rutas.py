"""POST /conversacion/turno: el conductor de la conversación."""
from __future__ import annotations

from fastapi import APIRouter, Request

from ...errores import ErrorNegocio
from ...esquemas import ErrorRespuesta
from ..voz.rutas import cliente_llm
from . import servicio
from .esquemas import RespuestaTurno, SolicitudTurno

router = APIRouter(prefix="/conversacion", tags=["conversacion"])


@router.post(
    "/turno",
    response_model=RespuestaTurno,
    responses={422: {"model": ErrorRespuesta}, 502: {"model": ErrorRespuesta}, 503: {"model": ErrorRespuesta}},
)
def turno(cuerpo: SolicitudTurno, request: Request) -> RespuestaTurno:
    """Decide qué hace la app con una frase, o qué responde. No cambia nada: la app ejecuta la acción.

    Con `CONDUCTOR_ACTIVO=0` responde 503 y la app vuelve a decidir sola, como antes del conductor.
    """
    if not request.app.state.config.conductor_activo:
        raise ErrorNegocio(503, "El conductor está apagado.", "conductor_apagado")
    return servicio.decidir(cuerpo, cliente_llm(request))
