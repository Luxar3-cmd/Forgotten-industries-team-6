"""Endpoints del cotizador: borradores, aceptar, respuesta del cliente, post viaje e historial."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request
from sqlmodel import Session

from ...db import obtener_sesion
from ...esquemas import ErrorRespuesta
from . import ciclo, servicio
from .dependencias import Dependencias, obtener_dependencias
from .esquemas import (
    Borrador,
    EstadoRespuesta,
    ItemViaje,
    RespuestaAceptar,
    RespuestaCliente,
    RespuestaCorreccion,
    RespuestaPostViaje,
    SolicitudTexto,
    VistaBorrador,
    VistaDashboard,
)

router = APIRouter(tags=["cotizador"])
ERRORES = {404: {"model": ErrorRespuesta}, 409: {"model": ErrorRespuesta}, 422: {"model": ErrorRespuesta}}


@router.post("/borradores", response_model=Borrador, status_code=201, responses=ERRORES)
def crear_borrador(cuerpo: SolicitudTexto, sesion: Session = Depends(obtener_sesion),
                   deps: Dependencias = Depends(obtener_dependencias)) -> Borrador:
    return servicio.crear_borrador(sesion, deps, cuerpo.texto)


@router.post("/borradores/{viaje_id}/corregir", response_model=RespuestaCorreccion, responses=ERRORES)
def corregir(viaje_id: int, cuerpo: SolicitudTexto, sesion: Session = Depends(obtener_sesion),
             deps: Dependencias = Depends(obtener_dependencias)) -> RespuestaCorreccion:
    return servicio.corregir_borrador(sesion, deps, viaje_id, cuerpo.texto)


@router.post("/borradores/{viaje_id}/aceptar", response_model=RespuestaAceptar,
             responses={**ERRORES, 402: {"model": ErrorRespuesta}})
def aceptar(viaje_id: int, request: Request, sesion: Session = Depends(obtener_sesion)) -> RespuestaAceptar:
    return ciclo.aceptar(sesion, request.app.state.config, viaje_id)


@router.post("/viajes/{viaje_id}/respuesta-cliente", response_model=EstadoRespuesta, responses=ERRORES)
def respuesta_cliente(viaje_id: int, cuerpo: RespuestaCliente,
                      sesion: Session = Depends(obtener_sesion)) -> EstadoRespuesta:
    return EstadoRespuesta(estado=ciclo.responder_cliente(sesion, viaje_id, cuerpo.acepto).value)


@router.post("/viajes/{viaje_id}/post-viaje", response_model=RespuestaPostViaje, responses=ERRORES)
def post_viaje(viaje_id: int, cuerpo: SolicitudTexto, sesion: Session = Depends(obtener_sesion),
               deps: Dependencias = Depends(obtener_dependencias)) -> RespuestaPostViaje:
    return ciclo.post_viaje(sesion, deps, viaje_id, cuerpo.texto)


@router.get("/viajes", response_model=list[ItemViaje], responses={422: {"model": ErrorRespuesta}})
def listar(estado: str | None = Query(None, description="Uno o varios estados separados por coma"),
           sesion: Session = Depends(obtener_sesion)) -> list[ItemViaje]:
    return ciclo.listar_viajes(sesion, ciclo.estados_de(estado))


@router.get("/viajes/{viaje_id}", response_model=VistaBorrador | VistaDashboard, responses=ERRORES)
def ver(viaje_id: int, sesion: Session = Depends(obtener_sesion)) -> VistaBorrador | VistaDashboard:
    return ciclo.ver_viaje(sesion, viaje_id)
