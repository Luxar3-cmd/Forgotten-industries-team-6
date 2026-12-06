import json

import httpx
import pytest
from pydantic import BaseModel

from app.config import Config
from app.errores import ErrorNegocio
from app.llm import TERMINOS_VOZ, ClienteFalso, ClienteMistral, extraer_json, transcribir


class Ruta(BaseModel):
    origen: str | None
    paradas: list[str]
    destino: str | None


def test_transcribir_con_fake():
    fake = ClienteFalso(transcripcion="Santiago, Quintero y Papudo")
    assert transcribir(b"\x00\x01", "audio/webm", cliente=fake) == "Santiago, Quintero y Papudo"
    assert fake.audios == [(b"\x00\x01", "audio/webm")]


def test_extraer_json_valido_a_la_primera():
    fake = ClienteFalso(respuestas=[{"origen": "Santiago", "paradas": ["Quintero"], "destino": "Papudo"}])
    r = extraer_json("Extrae la ruta.", "Santiago, Quintero y Papudo", Ruta, {"fecha": "hoy"}, cliente=fake)
    assert r == Ruta(origen="Santiago", paradas=["Quintero"], destino="Papudo")
    assert len(fake.llamadas) == 1
    assert "hoy" in fake.llamadas[0][1]["content"]  # el contexto viaja en el mensaje


def test_extraer_json_reintenta_una_vez_con_el_error_en_el_mensaje():
    fake = ClienteFalso(respuestas=["no es json", {"origen": "Santiago", "paradas": [], "destino": None}])
    r = extraer_json("Extrae la ruta.", "voy a Santiago", Ruta, cliente=fake)
    assert r.origen == "Santiago"
    assert len(fake.llamadas) == 2
    segundo = fake.llamadas[1]
    assert segundo[-2] == {"role": "assistant", "content": "no es json"}
    assert "no cumple el esquema" in segundo[-1]["content"]


def test_extraer_json_falla_tras_el_reintento_con_422():
    fake = ClienteFalso(respuestas=["basura", {"origen": 5}])
    with pytest.raises(ErrorNegocio) as e:
        extraer_json("Extrae la ruta.", "ruido", Ruta, cliente=fake)
    assert (e.value.status, e.value.detalle) == (422, "No te entendí, ¿me lo repites?")
    assert len(fake.llamadas) == 2


def _config():
    return Config(mistral_api_key="clave-falsa", mistral_modelo_transcripcion="voxtral-x", mistral_modelo_extraccion="chat-x")


def test_cliente_mistral_arma_las_peticiones_sin_red():
    vistas: list[httpx.Request] = []

    def manejar(req: httpx.Request) -> httpx.Response:
        vistas.append(req)
        if req.url.path.endswith("/audio/transcriptions"):
            return httpx.Response(200, json={"text": " Hola "})
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"origen": "A", "paradas": [], "destino": "B"}'}}]})

    http = httpx.Client(transport=httpx.MockTransport(manejar))
    c = ClienteMistral(_config(), http=http)
    assert transcribir(b"audio", "audio/webm;codecs=opus", cliente=c) == "Hola"
    r = extraer_json("Extrae.", "de A a B", Ruta, cliente=c)
    assert r.destino == "B"

    voz, chat = vistas
    assert voz.headers["authorization"] == "Bearer clave-falsa"
    assert b"voxtral-x" in voz.content and b'name="language"' in voz.content and b"es" in voz.content
    assert voz.content.count(b'name="context_bias"') == len(TERMINOS_VOZ) and b"Quintero" in voz.content
    cuerpo = json.loads(chat.content)
    assert cuerpo["model"] == "chat-x" and cuerpo["response_format"] == {"type": "json_object"}


def test_cliente_mistral_sin_clave_o_con_falla_responde_502():
    http = httpx.Client(transport=httpx.MockTransport(lambda req: httpx.Response(500)))
    with pytest.raises(ErrorNegocio) as e:
        ClienteMistral(_config(), http=http).transcribir_audio(b"x", "audio/webm")
    assert e.value.status == 502
    with pytest.raises(ErrorNegocio):
        ClienteMistral(Config(), http=http).completar_json([])
