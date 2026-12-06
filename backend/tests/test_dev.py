"""Vista de desarrollo del pipeline: sirve la página y muestra las dos extracciones por separado."""
from app.llm import ClienteFalso
from servicios import extraccion

VIAJE = {"origen": "Santiago", "paradas": ["Quintero"], "destino": "Papudo", "faltan": []}


def test_pagina_dev(cliente_api):
    r = cliente_api.get("/dev")
    assert r.status_code == 200 and "Pipeline crudo" in r.text


def test_extraer_muestra_las_dos_extracciones(cliente_api, monkeypatch):
    cliente_api.app.state.cliente_llm = ClienteFalso(respuestas=[{"origen": "Santiago", "destino": "Papudo"}])
    monkeypatch.setattr(extraccion, "extraer_viaje", lambda texto: VIAJE)
    r = cliente_api.post("/dev/extraer", json={"texto": "de Santiago a Papudo"}).json()
    assert r["cotizador"]["estado"] == "ok" and r["cotizador"]["datos"]["destino"] == "Papudo"
    assert r["servicios"]["estado"] == "ok" and r["servicios"]["datos"]["paradas"] == ["Quintero"]


def test_extraer_reporta_la_falla_de_cada_una_sin_cortar_la_otra(cliente_api, monkeypatch):
    cliente_api.app.state.cliente_llm = ClienteFalso(respuestas=["basura", "basura"])

    def falla(texto):
        raise extraccion.ErrorExtraccion("sin clave")
    monkeypatch.setattr(extraccion, "extraer_viaje", falla)
    r = cliente_api.post("/dev/extraer", json={"texto": "x"}).json()
    assert r["cotizador"]["estado"] == "error" and r["cotizador"]["codigo"] == "no_entendi"
    assert r["servicios"] == {"estado": "error", "detalle": "sin clave", "ms": r["servicios"]["ms"]}


def test_hablar_devuelve_el_mp3_o_el_motivo_de_la_falla(cliente_api, monkeypatch):
    from servicios import habla

    monkeypatch.setattr(habla, "sintetizar", lambda texto: b"ID3audio")
    r = cliente_api.post("/dev/hablar", json={"texto": "Le cobras $ 900.000"})
    assert r.status_code == 200 and r.content == b"ID3audio" and r.headers["content-type"] == "audio/mpeg"
    assert "900%20mil%20pesos" in r.headers["x-texto-leido"]

    def falla(texto):
        raise habla.ErrorHabla("Falta ELEVENLABS_API_KEY")
    monkeypatch.setattr(habla, "sintetizar", falla)
    r = cliente_api.post("/dev/hablar", json={"texto": "hola"})
    assert r.status_code == 502 and r.json()["detalle"] == "Falta ELEVENLABS_API_KEY"
