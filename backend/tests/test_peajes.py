import json

import httpx
import pytest

from app.errores import ErrorNegocio
from app.modulos.cotizador import peajes
from tests.conftest import fixture_json


@pytest.fixture(scope="module")
def linea():
    return fixture_json("ors_ruta_santiago_losandes.geojson")["features"][0]["geometry"]["coordinates"]


@pytest.fixture(scope="module")
def elementos():
    return fixture_json("osm_peajes_santiago_losandes.json")["elements"]


def test_cruce_da_los_mismos_peajes_que_el_spike(linea, elementos):
    p = peajes.peajes_en_ruta(linea, elementos)
    # Salida de spikes/cruzar_peajes.py para Santiago - Los Andes.
    assert [(g["ref"], round(g["pos"] / 1000, 1)) for g in p] == [
        ("PA16", 6.0), ("PA17", 11.7), ("P10", 12.2), (None, 20.0), (None, 58.2)]
    assert [g["nombre"] for g in p][3:] == ["Peaje Las Canteras", "Peaje Chacabuco"]
    assert p[3]["n"] == 4  # cuatro casetas de la misma plaza, agrupadas en una


def test_porticos_de_la_otra_calzada_se_descartan(linea, elementos):
    nombres = [g["nombre"] for g in peajes.peajes_en_ruta(linea, elementos)]
    assert not any("PA18" in n for n in nombres)  # a 17 m, sentido contrario
    # con un radio más amplio entran
    ancho = [g["nombre"] for g in peajes.peajes_en_ruta(linea, elementos, r_portico=20)]
    assert any("PA18" in n for n in ancho)


def test_tarifas_y_totales_dos_ejes(linea, elementos):
    c = peajes.cotizar_peajes(peajes.peajes_en_ruta(linea, elementos), peajes.cargar_tarifas(), ejes=2)
    assert c.categoria == "camion_2_ejes"
    assert (round(c.fuera_punta), round(c.punta)) == (1775, 3550)  # igual que cotizar_peajes.py
    assert len(c.detalle) == 5 and len(c.sin_tarifa) == 3
    con_tarifa = [d for d in c.detalle if d["fp"] is not None]
    assert [d["id"] for d in con_tarifa] == ["AC-PA16", "AC-PA17"] or len(con_tarifa) == 2
    assert all(d["origen"] == "tabla" and d["fuente"] for d in con_tarifa)
    assert [d["nombre"] for d in c.detalle if d["fp"] is None][-1] == "Peaje Chacabuco"


def test_mas_de_dos_ejes_usa_la_otra_categoria(linea, elementos):
    p = peajes.peajes_en_ruta(linea, elementos)
    tabla = peajes.cargar_tarifas()
    dos, tres = peajes.cotizar_peajes(p, tabla, 2), peajes.cotizar_peajes(p, tabla, 3)
    assert tres.categoria == "camion_mas_2_ejes" and tres.punta > dos.punta
    assert peajes.categoria_por_ejes(5) == "camion_mas_2_ejes" and peajes.categoria_por_ejes(2) == "camion_2_ejes"


def test_regex_no_confunde_pa1_con_pa14():
    tabla = peajes.cargar_tarifas()
    falso = {"nombre": "PA14 - algo", "ref": "PA14", "lat": 0, "lon": 0}
    t = peajes.buscar_tarifa(falso, tabla)
    assert t is None or "PA1 " not in t["nombre"]


def test_elementos_osm_filtra_el_volcado_por_rectangulo(linea, tmp_path):
    volcado = tmp_path / "chile.json"
    dentro = {"type": "node", "id": 1, "lat": linea[100][1], "lon": linea[100][0], "tags": {}}
    lejos = {"type": "node", "id": 2, "lat": -45.0, "lon": -72.0, "tags": {}}
    volcado.write_text(json.dumps({"elements": [dentro, lejos]}))
    assert [e["id"] for e in peajes.elementos_osm(linea, ruta_volcado=volcado)] == [1]


def test_elementos_osm_sin_volcado_consulta_overpass_y_guarda_cache(linea, tmp_path, monkeypatch):
    monkeypatch.setattr(peajes.time, "sleep", lambda s: None)
    llamadas = []

    def manejar(req):
        llamadas.append(req)
        return httpx.Response(200, json={"elements": [{"type": "node", "id": 7, "lat": 0, "lon": 0, "tags": {}}]})

    http = httpx.Client(transport=httpx.MockTransport(manejar))
    kw = dict(ruta_volcado=tmp_path / "no-existe.json", http=http, dir_cache=tmp_path / "cache")
    assert peajes.elementos_osm(linea, **kw)[0]["id"] == 7
    assert peajes.elementos_osm(linea, **kw)[0]["id"] == 7
    assert len(llamadas) == 1  # la segunda salió del caché


def test_overpass_caido_responde_502(linea, tmp_path, monkeypatch):
    monkeypatch.setattr(peajes.time, "sleep", lambda s: None)
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(504)))
    with pytest.raises(ErrorNegocio) as e:
        peajes.elementos_osm(linea, ruta_volcado=tmp_path / "x.json", http=http, dir_cache=tmp_path / "c")
    assert e.value.status == 502


def test_el_volcado_real_del_backend_existe():
    assert (peajes.DATOS / "overpass_chile.json").exists()
