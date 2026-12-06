"""Configuración del backend, leída del entorno y de archivos .env.

Orden de búsqueda (el primero que tenga la variable gana): variables de entorno,
`backend/.env` y `.env` en la raíz del repo (el que ya usan los spikes). Un valor vacío
cuenta como no definido. Las claves nunca van en el código.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
RAIZ = BACKEND.parent
DATOS = BACKEND / "data"

# Nombres vigentes según docs.mistral.ai/models (verificado el 2026-12-06):
# - voxtral-mini-transcribe-3-0 (alias voxtral-mini-transcribe-latest), en vista previa pública.
#   El alias voxtral-mini-latest apunta a Voxtral Mini Transcribe 2, que se retira el 30 abr 2027.
# - mistral-small-2603 (Mistral Small 4, disponibilidad general; alias mistral-small-latest).
MODELO_TRANSCRIPCION_DEFECTO = "voxtral-mini-transcribe-3-0"
MODELO_EXTRACCION_DEFECTO = "mistral-small-2603"


def _leer_env_archivo(ruta: Path) -> dict[str, str]:
    valores: dict[str, str] = {}
    if not ruta.is_file():
        return valores
    for linea in ruta.read_text().splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        nombre, valor = linea.split("=", 1)
        valor = valor.split(" #", 1)[0].strip().strip('"').strip("'")
        valores[nombre.strip()] = valor
    return valores


def _entero(valor: str | None) -> int | None:
    if valor is None:
        return None
    try:
        return int(float(valor.replace(",", ".")))
    except ValueError:
        return None


@dataclass(frozen=True)
class Config:
    mistral_api_key: str | None = None
    mistral_modelo_transcripcion: str = MODELO_TRANSCRIPCION_DEFECTO
    mistral_modelo_extraccion: str = MODELO_EXTRACCION_DEFECTO
    ors_api_key: str | None = None
    cne_email: str | None = None
    cne_password: str | None = None
    diesel_precio_respaldo_clp: int | None = None
    cotizaciones_gratis: int = 3
    conductor_activo: bool = True  # POST /conversacion/turno; CONDUCTOR_ACTIVO=0 lo apaga y la app decide sola
    clima_activo: bool = False  # avisos de Open-Meteo; Config.cargar() lo activa salvo CLIMA=0 (los tests no salen a la red)
    db_url: str = f"sqlite:///{DATOS / 'fletexible.db'}"

    @classmethod
    def cargar(cls, extra_env: list[Path] | None = None) -> "Config":
        archivos = extra_env if extra_env is not None else [BACKEND / ".env", RAIZ / ".env"]
        valores: dict[str, str] = {}
        for archivo in reversed(archivos):  # el primer archivo pisa a los siguientes
            valores.update(_leer_env_archivo(archivo))
        valores.update({k: v for k, v in os.environ.items() if v != ""})

        def v(nombre: str) -> str | None:
            return valores.get(nombre) or None

        return cls(
            mistral_api_key=v("MISTRAL_API_KEY"),
            mistral_modelo_transcripcion=v("MISTRAL_MODELO_TRANSCRIPCION") or MODELO_TRANSCRIPCION_DEFECTO,
            mistral_modelo_extraccion=v("MISTRAL_MODELO_EXTRACCION") or MODELO_EXTRACCION_DEFECTO,
            ors_api_key=v("ORS_API_KEY"),
            cne_email=v("CNE_EMAIL"),
            cne_password=v("CNE_PASSWORD"),
            diesel_precio_respaldo_clp=_entero(v("DIESEL_PRECIO_RESPALDO_CLP")),
            cotizaciones_gratis=_entero(v("COTIZACIONES_GRATIS")) if v("COTIZACIONES_GRATIS") else 3,
            db_url=v("DB_URL") or f"sqlite:///{DATOS / 'fletexible.db'}",
            clima_activo=(v("CLIMA") or "1").strip().lower() not in ("0", "no", "false"),
            conductor_activo=(v("CONDUCTOR_ACTIVO") or "1").strip().lower() not in ("0", "no", "false"),
        )
