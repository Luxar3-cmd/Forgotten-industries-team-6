"""Cliente de Mistral: transcribir() y extraer_json().

El modelo solo transcribe y extrae lo que el camionero dijo; nunca calcula montos.
Ambas funciones aceptan un `cliente` inyectable (ver `ClienteLLM`): en los tests se usa
`ClienteFalso`, que devuelve texto y JSON fijos sin tocar la red.
"""
from __future__ import annotations

import json
import mimetypes
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .config import Config
from .errores import ErrorNegocio, no_entendi, servicio_no_disponible

BASE_MISTRAL = "https://api.mistral.ai/v1"
# Timeouts explícitos: conectar rápido, esperar más la respuesta del modelo.
TIMEOUT_TRANSCRIPCION = httpx.Timeout(120.0, connect=10.0)
TIMEOUT_CHAT = httpx.Timeout(60.0, connect=10.0)

# Palabras que Voxtral debe escribir bien (context_bias): lugares de la demo y jerga del
# camionero. Lista corta: cuenta contra la ventana de contexto junto con el audio.
TERMINOS_VOZ = [
    "Santiago", "Quintero", "Papudo", "Valparaíso", "San Antonio", "Los Andes",
    "Ruta 68", "Ruta 5", "TAG", "peaje", "rampla", "tolva", "batea",
    "petróleo", "diésel", "ejes", "flete",
]

M = TypeVar("M", bound=BaseModel)


class ClienteLLM(Protocol):
    def transcribir_audio(self, audio: bytes, mime: str) -> str: ...

    def completar_json(self, mensajes: list[dict[str, str]]) -> str:
        """Devuelve el texto crudo de la respuesta del modelo (se espera un JSON)."""
        ...


class ClienteMistral:
    def __init__(self, config: Config, http: httpx.Client | None = None, base: str = BASE_MISTRAL):
        self.config = config
        self.base = base
        self.http = http or httpx.Client()

    def _cabeceras(self) -> dict[str, str]:
        if not self.config.mistral_api_key:
            raise servicio_no_disponible("Me falta conectar la voz. Avísale a quien arma la app.", "voz_sin_clave")
        # La doc de transcripción usa x-api-key y la de chat Bearer; se mandan las dos.
        clave = self.config.mistral_api_key
        return {"Authorization": f"Bearer {clave}", "x-api-key": clave}

    def transcribir_audio(self, audio: bytes, mime: str) -> str:
        extension = mimetypes.guess_extension(mime.split(";")[0].strip()) or ".webm"
        try:
            r = self.http.post(
                f"{self.base}/audio/transcriptions",
                headers=self._cabeceras(),
                # Una lista como valor manda el campo repetido (context_bias=...&context_bias=...).
                data={"model": self.config.mistral_modelo_transcripcion, "language": "es", "context_bias": TERMINOS_VOZ},
                files={"file": (f"audio{extension}", audio, mime)},
                timeout=TIMEOUT_TRANSCRIPCION,
            )
            r.raise_for_status()
            return str(r.json().get("text", "")).strip()
        except httpx.HTTPError as e:
            raise servicio_no_disponible("No pude escuchar el audio ahora.", "transcripcion_fallo") from e

    def completar_json(self, mensajes: list[dict[str, str]]) -> str:
        try:
            r = self.http.post(
                f"{self.base}/chat/completions",
                headers=self._cabeceras(),
                json={
                    "model": self.config.mistral_modelo_extraccion,
                    "temperature": 0,
                    "response_format": {"type": "json_object"},
                    "messages": mensajes,
                },
                timeout=TIMEOUT_CHAT,
            )
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"]
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as e:
            raise servicio_no_disponible("No pude entender el pedido ahora.", "extraccion_fallo") from e


class ClienteFalso:
    """Para tests: devuelve una transcripción y respuestas JSON fijas, en orden.

    `respuestas` es una lista de textos (o dicts, que se serializan); si hay más llamadas que
    respuestas, repite la última. Guarda lo que recibió en `llamadas` para poder revisarlo.
    """

    def __init__(self, transcripcion: str = "", respuestas: list[str | dict[str, Any]] | None = None):
        self.transcripcion = transcripcion
        self.respuestas = list(respuestas or [])
        self.llamadas: list[list[dict[str, str]]] = []
        self.audios: list[tuple[bytes, str]] = []

    def transcribir_audio(self, audio: bytes, mime: str) -> str:
        self.audios.append((audio, mime))
        return self.transcripcion

    def completar_json(self, mensajes: list[dict[str, str]]) -> str:
        self.llamadas.append([dict(m) for m in mensajes])
        if not self.respuestas:
            return "{}"
        i = min(len(self.llamadas) - 1, len(self.respuestas) - 1)
        r = self.respuestas[i]
        return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)


def transcribir(audio: bytes, mime: str, *, cliente: ClienteLLM | None = None, config: Config | None = None) -> str:
    """Audio -> texto en español con Voxtral."""
    cliente = cliente or ClienteMistral(config or Config.cargar())
    return cliente.transcribir_audio(audio, mime)


def extraer_json(
    system: str,
    texto: str,
    esquema: type[M],
    contexto: dict | None = None,
    *,
    cliente: ClienteLLM | None = None,
    config: Config | None = None,
) -> M:
    """Texto dictado -> objeto validado contra `esquema`.

    Si la respuesta no es un JSON válido para el esquema, reintenta una vez con el error en el
    mensaje. Si vuelve a fallar, lanza ErrorNegocio 422 «No te entendí, ¿me lo repites?».
    """
    cliente = cliente or ClienteMistral(config or Config.cargar())
    instruccion = (
        f"{system}\n\nResponde solo un JSON que cumpla este esquema:\n"
        f"{json.dumps(esquema.model_json_schema(), ensure_ascii=False)}\n"
        "Si un dato no se dijo, ponlo en null. No inventes números ni lugares."
    )
    usuario = texto
    if contexto:
        usuario = f"Contexto:\n{json.dumps(contexto, ensure_ascii=False, default=str)}\n\nLo que dijo el camionero:\n{texto}"
    mensajes = [{"role": "system", "content": instruccion}, {"role": "user", "content": usuario}]

    ultimo_error: Exception | None = None
    for intento in range(2):
        crudo = cliente.completar_json(mensajes)
        try:
            return esquema.model_validate_json(crudo)
        except (ValidationError, ValueError) as e:
            ultimo_error = e
            if intento == 0:
                mensajes = mensajes + [
                    {"role": "assistant", "content": crudo},
                    {
                        "role": "user",
                        "content": "Esa respuesta no cumple el esquema. Corrígela y responde solo el JSON. "
                        f"Problema: {str(e)[:800]}",
                    },
                ]
    raise no_entendi() from ultimo_error


__all__ = [
    "ClienteFalso",
    "ClienteLLM",
    "ClienteMistral",
    "ErrorNegocio",
    "extraer_json",
    "transcribir",
]
