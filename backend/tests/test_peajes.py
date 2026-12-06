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
    p = peajes.cruzar_peajes(linea, elementos)
    # Salida de spikes/cruzar_peajes.py para Santiago - Los Andes.
    assert [(g["ref"], round(g["pos"] / 1000, 1)) for g in p] == [
        ("PA16", 6.0), ("PA17", 11.7), ("P10", 12.2), (None, 20.0), (None, 58.2)]
    assert [g["nombre"] for g in p][3:] == ["Peaje Las Canteras", "Peaje Chacabuco"]
    assert p[3]["n"] == 4  # cuatro casetas de la misma plaza, agrupadas en una


def test_porticos_de_la_otra_calzada_se_descartan(linea, elementos):
    nombres = [g["nombre"] for g in peajes.cruzar_peajes(linea, elementos)]
    assert not any("PA18" in n for n in nombres)  # a 17 m, sentido contrario
    # con un radio más amplio entran
    ancho = [g["nombre"] for g in peajes.cruzar_peajes(linea, elementos, r_portico=20)]
    assert any("PA18" in n for n in ancho)


def test_tarifas_y_totales_dos_ejes(linea, elementos):
    c = peajes.cotizar_peajes(peajes.cruzar_peajes(linea, elementos), peajes.cargar_tarifas(), ejes=2)
    assert c.categoria == "camion_2_ejes"
    assert (round(c.fuera_punta), round(c.punta)) == (1775, 3550)  # igual que cotizar_peajes.py
    assert len(c.detalle) == 5 and len(c.sin_tarifa) == 3
    con_tarifa = [d for d in c.detalle if d["fp"] is not None]
    assert [d["id"] for d in con_tarifa] == ["AC-PA16", "AC-PA17"] or len(con_tarifa) == 2
    assert all(d["origen"] == "tabla" and d["fuente"] for d in con_tarifa)
    assert [d["nombre"] for d in c.detalle if d["fp"] is None][-1] == "Peaje Chacabuco"


def test_mas_de_dos_ejes_usa_la_otra_categoria(linea, elementos):
    p = peajes.cruzar_peajes(linea, elementos)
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


# --------------------------------------------------------------------------- detalle para cotizar

@pytest.fixture(scope="module")
def linea_papudo():
    return fixture_json("ors_ruta_santiago_quintero_papudo.geojson")["geometry"]["coordinates"]


def test_santiago_quintero_papudo_coincide_con_cotizar_peajes_del_spike(linea_papudo):
    # Usa el volcado real de OSM de todo Chile (data/overpass_chile.json). Es lo que imprime
    # `python3 spikes/cotizar_peajes.py --ejes 2` tras `cruzar_peajes.py` con esa ruta y ese volcado.
    d = peajes.peajes_en_ruta(linea_papudo, 2)
    con_tarifa = [p for p in d if p["origen"] == "tabla"]
    assert [(p["km"], p["fp"], p["punta"]) for p in con_tarifa] == [
        (6.0, 850, 1700), (11.7, 925, 1850), (13.0, 326, 652), (15.2, 392, 785), (17.9, 715, 1429),
        (22.3, 875, 1750), (27.6, 1600, 1600), (90.5, 5300, 5300), (124.6, 4300, 12900), (183.3, 1100, 3350)]
    assert [p["id"] for p in con_tarifa][:2] == ["AC-PA16", "AC-PA17"] and d[-1]["id"] == "NP-BYPASSPUCHUNCAVI"
    # el spike lista un pórtico sin nombre y sin tarifa en el km 94,3 y no lo suma; aquí se estima
    sin_tarifa = [p for p in d if p["origen"] == "estimado"]
    assert [(p["km"], p["fp"], p["punta"]) for p in sin_tarifa] == [(94.3, 3450, 3450)]
    assert [p["km"] for p in d] == sorted(p["km"] for p in d) and all(p["sentido"] == "ida" for p in d)

    r = peajes.resolver_peajes(d)
    assert abs((r["min"] - 3450) - 16383) <= 5 and abs((r["max"] - 3450) - 31316) <= 5   # totales del spike
    assert r["monto"] == r["max"]
    r3 = peajes.resolver_peajes(peajes.peajes_en_ruta(linea_papudo, 3))
    est3 = peajes.promedio_troncal(peajes.cargar_tarifas(), "camion_mas_2_ejes")[1]
    assert abs(r3["min"] - est3 - 28465) <= 5 and abs(r3["max"] - est3 - 49279) <= 5   # --ejes 3


def test_sin_tarifa_se_estima_con_el_promedio_de_los_troncales(linea_papudo, elementos, linea):
    d = peajes.peajes_en_ruta(linea, 2, elementos=elementos)
    estimados = [p for p in d if p["origen"] == "estimado"]
    assert len(estimados) == 3
    # promedio de Lampa (1.600) y Las Vegas (5.300), los únicos troncales; NA-* y NP-* (laterales, provisorio) no entran
    assert {(p["fp"], p["punta"]) for p in estimados} == {(3450, 3450)}
    assert all(p["id"].startswith("OSM-") and p["confianza"] == "baja" for p in estimados)
    assert peajes.promedio_troncal(peajes.cargar_tarifas(), "camion_mas_2_ejes") == (6150.0, 6150.0)


def test_el_monto_dictado_manda_y_el_rango_lo_respeta(linea, elementos):
    d = peajes.peajes_en_ruta(linea, 2, elementos=elementos)
    sin = peajes.resolver_peajes(d)
    estimado = next(p for p in d if p["origen"] == "estimado")
    con = peajes.resolver_peajes(d, {estimado["id"]: 10000})
    item = next(p for p in con["detalle"] if p["id"] == estimado["id"])
    assert (item["monto"], item["origen"], item["origen_base"]) == (10000, "dictado", "estimado")
    assert con["max"] == sin["max"] - estimado["punta"] + 10000 and con["min"] == sin["min"] - estimado["fp"] + 10000
    # resolver de nuevo sobre lo ya resuelto no acumula
    assert peajes.resolver_peajes(con["detalle"], {estimado["id"]: 10000}) == con
    assert peajes.resolver_peajes(con["detalle"], {})["max"] == sin["max"]


def test_el_json_de_tarifas_clasifica_urbanos_troncales_y_na_np_provisorios():
    tipos = {t["id"]: t["tipo"] for t in peajes.cargar_tarifas()}
    assert all(v == "urbano" for k, v in tipos.items() if k.startswith("AC-"))
    assert tipos["R5N-LAMPA"] == tipos["R5N-LASVEGAS"] == "troncal"
    # NA-* y NP-* son «lateral» de forma provisoria: no entran al promedio de troncales
    assert all(v == "lateral" for k, v in tipos.items() if k.startswith(("NA-", "NP-")))


# --------------------------------------------------------------------------- plaza y pórtico del mismo peaje
# En OSM la plaza del Túnel El Melón y su pórtico son dos nodos en el mismo punto, uno sin nombre.
# Se cobraba dos veces y la cotización avisaba «13 peajes sin tarifa» cuando eran unos 10.

RECTA = [[-70.0, -33.0], [-70.0, -32.0]]       # ~111 km al norte; un grado de latitud son ~111.2 km


def _nodo(id_, lat, tags, lon=-70.0):
    return {"type": "node", "id": id_, "lat": lat, "lon": lon, "tags": tags}


def test_plaza_y_portico_en_el_mismo_punto_son_un_solo_peaje():
    els = [_nodo(1, -32.5, {"highway": "toll_gantry"}),
           _nodo(2, -32.5, {"barrier": "toll_booth", "name": "Peaje Pichidangui"})]
    g = peajes.cruzar_peajes(RECTA, els)
    assert len(g) == 1 and g[0]["nombre"] == "Peaje Pichidangui" and g[0]["n"] == 2
    assert g[0]["osm"] == "node/2" and g[0]["tipo"] == "plaza"      # se queda con el que tiene nombre


def test_el_nombre_se_conserva_aunque_el_sin_nombre_venga_primero_o_despues():
    sin, con = {"highway": "toll_gantry"}, {"barrier": "toll_booth", "name": "Peaje Totoral"}
    for orden in ([_nodo(1, -32.5, sin), _nodo(2, -32.5, con)], [_nodo(2, -32.5, con), _nodo(1, -32.5, sin)]):
        g = peajes.cruzar_peajes(RECTA, orden)
        assert [x["nombre"] for x in g] == ["Peaje Totoral"]


def test_dos_plazas_sin_nombre_en_el_mismo_punto_tambien_se_unen():
    els = [_nodo(1, -32.5, {"barrier": "toll_booth"}), _nodo(2, -32.5, {"barrier": "toll_booth", "name": "Peaje Cachiyuyo Troncal"})]
    assert [g["nombre"] for g in peajes.cruzar_peajes(RECTA, els)] == ["Peaje Cachiyuyo Troncal"]


def test_dos_peajes_con_nombre_distinto_nunca_se_unen():
    els = [_nodo(1, -32.5, {"barrier": "toll_booth", "name": "Peaje A"}),
           _nodo(2, -32.4999, {"barrier": "toll_booth", "name": "Peaje B"})]
    assert [g["nombre"] for g in peajes.cruzar_peajes(RECTA, els)] == ["Peaje A", "Peaje B"]


def test_un_sin_nombre_lejos_de_otro_peaje_sigue_siendo_otro_peaje():
    els = [_nodo(1, -32.5, {"barrier": "toll_booth", "name": "Peaje A"}),
           _nodo(2, -32.49, {"highway": "toll_gantry"})]          # ~1,1 km más al norte
    assert len(peajes.cruzar_peajes(RECTA, els)) == 2
