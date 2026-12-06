"""Vista de desarrollo del pipeline: sin claves no inventa datos, dice qué falta."""
from servicios import extraccion

VIAJE = {"origen": "Santiago", "paradas": ["Quintero"], "destino": "Papudo", "faltan": []}


def test_pagina_dev(cliente_api):
    r = cliente_api.get("/dev")
    assert r.status_code == 200 and "Pipeline crudo" in r.text


def test_extraer_usa_la_extraccion_y_reporta_fallas(cliente_api, monkeypatch):
    monkeypatch.setattr(extraccion, "extraer_viaje", lambda texto: {**VIAJE, "texto": texto})
    r = cliente_api.post("/dev/extraer", json={"texto": "de Santiago a Papudo"}).json()
    assert r["estado"] == "ok" and r["viaje"]["destino"] == "Papudo"

    def falla(texto):
        raise extraccion.ErrorExtraccion("sin clave")
    monkeypatch.setattr(extraccion, "extraer_viaje", falla)
    r = cliente_api.post("/dev/extraer", json={"texto": "x"}).json()
    assert r["estado"] == "error" and r["detalle"] == "sin clave"


def test_investigar_sin_claves_dice_que_falta(cliente_api):
    r = cliente_api.post("/dev/investigar", json={"viaje": VIAJE}).json()
    assert r["ruta"]["estado"] == "falta_clave" and "ORS_API_KEY" in r["ruta"]["detalle"]
    assert r["peajes"]["estado"] == r["diesel"]["estado"] == "depende"
    assert r["tipicos"]["estado"] == "ok" and r["tipicos"]["datos"]["reglas"]
    assert r["calculo"]["estado"] == "pendiente"
    assert "Santiago a Papudo, pasando por Quintero" in r["texto_para_voz"]
    assert "kilómetros" not in r["texto_para_voz"]  # sin ruta no se dice una distancia


def test_investigar_sin_origen_no_llama_a_nadie(cliente_api):
    r = cliente_api.post("/dev/investigar", json={"viaje": {"destino": "Talca", "faltan": ["origen"]}}).json()
    assert r["ruta"]["estado"] == "error" and "Me falta: origen" in r["texto_para_voz"]


def test_investigar_con_ruta_encadena_peajes_y_diesel(motor, monkeypatch):
    """Con ruta (simulada con el fixture de ORS), peajes sale de los datos locales y el diésel del respaldo."""
    from fastapi.testclient import TestClient

    from app.config import Config
    from app.main import crear_app
    from app.modulos.cotizador.ruta import ClienteORS, Lugar, interpretar_respuesta
    from tests.conftest import fixture_json

    lugares = [Lugar("Santiago", -70.65, -33.45, "Santiago"), Lugar("Los Andes", -70.6, -32.83, "Los Andes")]
    ruta = interpretar_respuesta(fixture_json("ors_ruta_santiago_losandes.geojson"), lugares)
    monkeypatch.setattr(ClienteORS, "ruta", lambda self, nombres, **kw: ruta)
    app = crear_app(Config(ors_api_key="x", diesel_precio_respaldo_clp=1100), motor=motor)
    with TestClient(app) as c:
        r = c.post("/dev/investigar", json={"viaje": {"origen": "Santiago", "destino": "Los Andes"}, "ejes": 3}).json()
    assert r["ruta"]["estado"] == "ok" and r["ruta"]["datos"]["distancia_km"] > 50
    assert r["peajes"]["estado"] == "ok" and r["peajes"]["datos"]["categoria"] == "camion_mas_2_ejes"
    assert r["diesel"]["estado"] == "ok" and r["diesel"]["datos"]["origen"] == "estimado"
    assert "kilómetros" in r["texto_para_voz"] and "1100 pesos el litro" in r["texto_para_voz"]
