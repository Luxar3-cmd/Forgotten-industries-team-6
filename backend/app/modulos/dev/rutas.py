"""Vista de desarrollo del pipeline (solo para validar funcionalidades; NO es la UI ni el contrato).

Abre http://localhost:8001/dev y recorre: audio -> texto -> JSON -> investigación -> voz.
Cada etapa devuelve su resultado crudo. Lo que no se puede ejecutar dice por qué
(falta una clave, depende de otra etapa, pendiente), sin inventar datos.
"""
from __future__ import annotations

import os
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from servicios import extraccion  # backend/servicios (rama extraccion)

from ...errores import ErrorNegocio
from ...tipicos import cargar_tipicos
from ..cotizador import diesel, peajes
from ..cotizador.ruta import ClienteORS

router = APIRouter(prefix="/dev", tags=["dev"])
PAGINA = Path(__file__).parent / "pipeline.html"


@router.get("", response_class=HTMLResponse, include_in_schema=False)
def pagina() -> str:
    return PAGINA.read_text()


# ------------------------------------------------------------------ texto -> JSON

class Texto(BaseModel):
    texto: str


@router.post("/extraer")
def extraer(cuerpo: Texto, request: Request) -> dict[str, Any]:
    config = request.app.state.config
    # extraccion.py busca la clave en el entorno o en el .env de la raíz; el backend la lee
    # también de backend/.env. Se le pasa la del backend para no pedir dos archivos.
    if config.mistral_api_key:
        os.environ.setdefault("MISTRAL_API_KEY", config.mistral_api_key)
    t0 = time.perf_counter()
    try:
        viaje = extraccion.extraer_viaje(cuerpo.texto)
    except extraccion.ErrorExtraccion as e:
        return {"estado": "error", "detalle": str(e), "ms": _ms(t0)}
    return {"estado": "ok", "viaje": viaje, "ms": _ms(t0)}


# ------------------------------------------------------------------ investigación

class Investigar(BaseModel):
    viaje: dict[str, Any]
    ejes: int = 2


def _ms(t0: float) -> int:
    return round((time.perf_counter() - t0) * 1000)


def _etapa(fn) -> dict[str, Any]:
    """Ejecuta una etapa y devuelve {estado, datos | detalle, ms} sin cortar el pipeline."""
    t0 = time.perf_counter()
    try:
        return {"estado": "ok", "datos": fn(), "ms": _ms(t0)}
    except ErrorNegocio as e:
        return {"estado": "error", "codigo": e.codigo, "detalle": e.detalle, "ms": _ms(t0)}
    except diesel.SinPrecioDiesel as e:
        return {"estado": "error", "codigo": "sin_precio_diesel", "detalle": str(e), "ms": _ms(t0)}


def _falta(*claves: str) -> dict[str, Any]:
    return {"estado": "falta_clave", "detalle": "Falta en backend/.env: " + ", ".join(claves)}


def _depende(de: str) -> dict[str, Any]:
    return {"estado": "depende", "detalle": f"Necesita el resultado de: {de}"}


@router.post("/investigar")
def investigar(cuerpo: Investigar, request: Request) -> dict[str, Any]:
    config = request.app.state.config
    v = cuerpo.viaje
    nombres = [n for n in [v.get("origen"), *(v.get("paradas") or []), v.get("destino")] if n]
    res: dict[str, Any] = {}

    # 1. Ruta (ORS): geocodifica y pide la ruta de camión.
    ruta = None
    if len(nombres) < 2:
        res["ruta"] = {"estado": "error", "detalle": "El JSON no trae origen y destino."}
    elif not config.ors_api_key:
        res["ruta"] = _falta("ORS_API_KEY")
    else:
        def pedir_ruta():
            nonlocal ruta
            ruta = ClienteORS(config.ors_api_key).ruta([f"{n}, Chile" for n in nombres])
            return {
                "distancia_km": round(ruta.distancia_km, 1),
                "duracion_h": round(ruta.duracion_h, 2),
                "tramos": [asdict(t) for t in ruta.tramos],
                "lugares": [asdict(p) for p in ruta.lugares],
                "puntos_polilinea": len(ruta.polilinea),
            }
        res["ruta"] = _etapa(pedir_ruta)

    # 2. Peajes: OSM (volcado local) cruzado con la polilínea + tabla de tarifas.
    if ruta is None:
        res["peajes"] = _depende("ruta")
    else:
        def pedir_peajes():
            cruzados = peajes.peajes_en_ruta(ruta.polilinea, peajes.elementos_osm(ruta.polilinea))
            c = peajes.cotizar_peajes(cruzados, peajes.cargar_tarifas(), cuerpo.ejes)
            return {
                "categoria": c.categoria,
                "total_fuera_punta": c.fuera_punta,
                "total_punta": c.punta,
                "peajes": len(c.detalle),
                "sin_tarifa": [p["nombre"] for p in c.sin_tarifa],
                "dudosos": c.dudosos,
                "detalle": [{k: d[k] for k in ("km", "tipo", "nombre", "fp", "punta", "confianza")} for d in c.detalle],
            }
        res["peajes"] = _etapa(pedir_peajes)

    # 3. Diésel (CNE): mediana de las estaciones sobre la ruta, o el precio de respaldo.
    if ruta is None:
        res["diesel"] = _depende("ruta")
    elif not (config.cne_email and config.cne_password) and config.diesel_precio_respaldo_clp is None:
        res["diesel"] = _falta("CNE_EMAIL", "CNE_PASSWORD", "(o DIESEL_PRECIO_RESPALDO_CLP)")
    else:
        res["diesel"] = _etapa(lambda: diesel.precio_diesel_o_respaldo(
            diesel.ClienteCNE(config.cne_email, config.cne_password), ruta.polilinea, config.diesel_precio_respaldo_clp))

    # 4. Valores típicos (archivo local): lo que se precarga cuando el camionero no lo dijo.
    def tipicos():
        t = cargar_tipicos()
        return {
            "reglas": [{"clave": r.clave, "tipo_calculo": r.tipo_calculo, "monto": r.monto, "fuente": r.fuente} for r in t.reglas],
            "camion": {k: val.model_dump() for k, val in t.camion.items()},
        }
    res["tipicos"] = _etapa(tipicos)

    # 5. Cálculo y voz: todavía no existen.
    res["calculo"] = {"estado": "pendiente", "detalle": "app/modulos/cotizador/calculo.py aún no está implementado."}
    res["texto_para_voz"] = _resumen(v, res)
    return res


def _resumen(v: dict[str, Any], res: dict[str, Any]) -> str:
    """Lo que diría la app en voz alta, solo con datos que sí se obtuvieron."""
    partes = []
    if v.get("origen") and v.get("destino"):
        paradas = v.get("paradas") or []
        via = f", pasando por {' y '.join(paradas)}" if paradas else ""
        partes.append(f"Entendí un flete de {v['origen']} a {v['destino']}{via}.")
    if res["ruta"]["estado"] == "ok":
        r = res["ruta"]["datos"]
        partes.append(f"Son {round(r['distancia_km'])} kilómetros, unas {round(r['duracion_h'], 1)} horas de manejo.")
    if res["peajes"]["estado"] == "ok":
        p = res["peajes"]["datos"]
        partes.append(f"Cruzas {p['peajes']} peajes, al menos {round(p['total_fuera_punta'])} pesos.")
    if res["diesel"]["estado"] == "ok":
        partes.append(f"El diésel está a {res['diesel']['datos']['precio_clp_litro']} pesos el litro.")
    if v.get("faltan"):
        partes.append(f"Me falta: {', '.join(v['faltan'])}.")
    partes.append("Todavía no calculo el precio.")
    return " ".join(partes)
