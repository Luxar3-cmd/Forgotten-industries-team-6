"""GET /perfil, PUT /perfil (prompt 01-A) y POST /perfil/extraer (prompt 01-B)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlmodel import Session

from ...db import obtener_sesion
from ...esquemas import ErrorRespuesta
from ..voz.rutas import cliente_llm
from . import extraccion, servicio
from .esquemas import Perfil

router = APIRouter(prefix="/perfil", tags=["perfil"])


@router.get("", response_model=Perfil, responses={404: {"model": ErrorRespuesta}})
def leer_perfil(request: Request, sesion: Session = Depends(obtener_sesion)) -> Perfil:
    return servicio.obtener_perfil(sesion, request.app.state.config)


@router.put("", response_model=Perfil, responses={422: {"model": ErrorRespuesta}})
def guardar_perfil(perfil: Perfil, request: Request, sesion: Session = Depends(obtener_sesion)) -> Perfil:
    return servicio.guardar_perfil(sesion, request.app.state.config, perfil)


@router.post(
    "/extraer",
    response_model=extraccion.PropuestaPerfil,
    responses={422: {"model": ErrorRespuesta}, 502: {"model": ErrorRespuesta}},
)
def extraer_perfil(
    cuerpo: extraccion.SolicitudExtraccion, request: Request, sesion: Session = Depends(obtener_sesion)
) -> extraccion.PropuestaPerfil:
    """Propone un perfil a partir de lo dictado. No guarda nada: el cliente confirma con PUT /perfil."""
    return extraccion.proponer_perfil(
        sesion, request.app.state.config, cliente_llm(request), cuerpo.texto, cuerpo.perfil_actual,
        editando=cuerpo.editando,
    )
