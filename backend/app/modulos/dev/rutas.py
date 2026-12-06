"""Vista de desarrollo del pipeline (solo para validar funcionalidades; NO es la UI ni el contrato).

Abre http://localhost:8001/dev. La página llama a las rutas reales del backend
(/voz/transcribir, /perfil, /borradores, /borradores/{id}/corregir) y muestra cada respuesta
en crudo. Lo único propio de esta vista es /dev/extraer, que muestra el paso texto -> JSON
por separado, con las dos extracciones que hoy existen en el repo.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from sqlmodel import Session

from servicios import extraccion as extraccion_servicios  # backend/servicios (rama extraccion)

from ...db import obtener_sesion
from ...errores import ErrorNegocio
from ...tipicos import cargar_tipicos
from ..cotizador import extraccion as extraccion_cotizador
from ..perfil.servicio import _reglas_del_perfil
from ..voz.rutas import cliente_llm

router = APIRouter(prefix="/dev", tags=["dev"])
PAGINA = Path(__file__).parent / "pipeline.html"


@router.get("", response_class=HTMLResponse, include_in_schema=False)
def pagina() -> str:
    return PAGINA.read_text()


class Texto(BaseModel):
    texto: str


def _ms(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


@router.post("/extraer")
def extraer(cuerpo: Texto, request: Request, sesion: Session = Depends(obtener_sesion)) -> dict[str, Any]:
    """Texto -> JSON con las dos extracciones del repo, sin guardar nada ni calcular."""
    config = request.app.state.config
    res: dict[str, Any] = {}

    # 1. La que usa POST /borradores (app/modulos/cotizador/extraccion.py).
    t0 = time.perf_counter()
    try:
        claves = [r.clave for r in _reglas_del_perfil(sesion)] or [r.clave for r in cargar_tipicos().reglas]
        ext = extraccion_cotizador.extraer_viaje(cliente_llm(request), cuerpo.texto, claves)
        res["cotizador"] = {"estado": "ok", "datos": ext.model_dump(mode="json", exclude_none=True), "ms": _ms(t0)}
    except ErrorNegocio as e:
        res["cotizador"] = {"estado": "error", "codigo": e.codigo, "detalle": e.detalle, "ms": _ms(t0)}

    # 2. La de backend/servicios/extraccion.py. Busca la clave en el entorno o en el .env de la raíz;
    #    se le pasa la del backend para no pedir dos archivos.
    if config.mistral_api_key:
        os.environ.setdefault("MISTRAL_API_KEY", config.mistral_api_key)
    t0 = time.perf_counter()
    try:
        res["servicios"] = {"estado": "ok", "datos": extraccion_servicios.extraer_viaje(cuerpo.texto), "ms": _ms(t0)}
    except extraccion_servicios.ErrorExtraccion as e:
        res["servicios"] = {"estado": "error", "detalle": str(e), "ms": _ms(t0)}
    return res
