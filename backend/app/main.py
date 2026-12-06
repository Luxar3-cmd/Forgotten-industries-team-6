"""Aplicación FastAPI de fletazo.

Arranque: `uvicorn app.main:app` desde la carpeta backend/. Crea la base SQLite al iniciar.
Los endpoints de negocio (voz, perfil, cotizador) se registran aquí en los prompts 01 a 03.
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import Config
from .db import crear_motor, crear_tablas
from .errores import registrar_manejadores
from .modulos.dev.rutas import router as router_dev
from .modulos.conversacion.rutas import router as router_conversacion
from .modulos.cotizador.rutas import router as router_cotizador
from .modulos.perfil.rutas import router as router_perfil
from .modulos.voz.rutas import router as router_voz

salud = APIRouter()


@salud.get("/salud")
def estado_salud() -> dict[str, str]:
    return {"estado": "ok"}


def crear_app(config: Config | None = None, motor=None) -> FastAPI:
    config = config or Config.cargar()
    motor = motor or crear_motor(config.db_url)

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        crear_tablas(motor)
        yield

    app = FastAPI(title="fletazo", lifespan=ciclo)
    app.state.config = config
    app.state.motor = motor
    # CORS abierto para el mockup web (sin cookies ni autenticación).
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
    registrar_manejadores(app)
    app.include_router(salud)
    app.include_router(router_voz)
    app.include_router(router_perfil)
    app.include_router(router_dev)  # vista de desarrollo del pipeline; no es parte del contrato
    app.include_router(router_cotizador)
    app.include_router(router_conversacion)
    return app


app = crear_app()
