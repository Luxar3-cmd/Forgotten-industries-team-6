"""Motor SQLite, sesión y creación de tablas."""
from __future__ import annotations

from pathlib import Path
from typing import Iterator

from fastapi import Request
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from . import modelos  # noqa: F401  (registra las tablas en SQLModel.metadata)


def crear_motor(url: str) -> Engine:
    if not url.startswith("sqlite"):
        return create_engine(url)
    argumentos = {"check_same_thread": False}
    if url in ("sqlite://", "sqlite:///:memory:"):
        # Una sola conexión compartida: si no, cada conexión vería su propia base vacía.
        return create_engine(url, connect_args=argumentos, poolclass=StaticPool)
    ruta = url.removeprefix("sqlite:///")
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    return create_engine(url, connect_args=argumentos)


def crear_tablas(motor: Engine) -> None:
    SQLModel.metadata.create_all(motor)


def obtener_sesion(request: Request) -> Iterator[Session]:
    """Dependencia de FastAPI: una sesión por petición, sobre el motor de la app."""
    with Session(request.app.state.motor) as sesion:
        yield sesion
