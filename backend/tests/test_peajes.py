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
    fp2, punta2 = (round(x) for x in peajes.promedio_troncal(peajes.cargar_tarifas(), "camion_2_ejes"))
    assert [(p["km"], p["fp"], p["punta"]) for p in sin_tarifa] == [(94.3, fp2, punta2)]
    assert [p["km"] for p in d] == sorted(p["km"] for p in d) and all(p["sentido"] == "ida" for p in d)

    r = peajes.resolver_peajes(d)
    # el pórtico sin tarifa cerca de Llay Llay se estima; el resto son los totales del spike
    assert abs((r["min"] - fp2) - 16383) <= 5 and abs((r["max"] - punta2) - 31316) <= 5
    assert r["monto"] == r["max"]
    r3 = peajes.resolver_peajes(peajes.peajes_en_ruta(linea_papudo, 3))
    fp3, punta3 = (round(x) for x in peajes.promedio_troncal(peajes.cargar_tarifas(), "camion_mas_2_ejes"))
    assert abs(r3["min"] - fp3 - 28465) <= 5 and abs(r3["max"] - punta3 - 49279) <= 5   # --ejes 3


def test_sin_tarifa_se_estima_con_el_promedio_de_los_troncales(linea_papudo, elementos, linea):
    d = peajes.peajes_en_ruta(linea, 2, elementos=elementos)
    estimados = [p for p in d if p["origen"] == "estimado"]
    assert len(estimados) == 3
    # promedio de las 13 plazas troncales: 11 de la Ruta 5 Norte y Lo Prado y Zapata (Ruta 68); los laterales no entran
    fp2, punta2 = peajes.promedio_troncal(peajes.cargar_tarifas(), "camion_2_ejes")
    assert (fp2, punta2) == pytest.approx(((80150 + 2 * 4800) / 13, (80150 + 2 * 7200) / 13))
    urb = peajes.promedio_por_tipo(peajes.cargar_tarifas(), "camion_2_ejes", "urbano")
    # el pórtico P10 de Vespucio Norte se estima con los urbanos; las plazas, con los troncales
    assert {p["nombre"]: (p["fp"], p["punta"]) for p in estimados if peajes.CODIGO_URBANO.match(p["nombre"])} \
        and all((p["fp"], p["punta"]) == ((round(urb[0]), round(urb[1])) if peajes.CODIGO_URBANO.match(p["nombre"])
                                          else (round(fp2), round(punta2))) for p in estimados)
    assert all(p["id"].startswith("OSM-") and p["confianza"] == "baja" for p in estimados)
    prom3 = peajes.promedio_troncal(peajes.cargar_tarifas(), "camion_mas_2_ejes")
    assert prom3 == pytest.approx(((124800 + 2 * 8600) / 13, (124800 + 2 * 12900) / 13))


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
    assert sorted(k for k, v in tipos.items() if v == "troncal") == sorted([*TRONCALES_R5N, "R68-LOPRADO", "R68-ZAPATA"])
    assert all(v == "urbano" for k, v in tipos.items() if k.startswith("CN-"))
    assert all(v == "lateral" for k, v in tipos.items() if k.startswith("R68-") and k not in ("R68-LOPRADO", "R68-ZAPATA"))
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


# --------------------------------------------------------------------------- plazas troncales de la Ruta 5 Norte (tarifas 2026 del MOP)
# Los valores están leídos de los PDF del MOP: STGO-LOS-VILOS, LOS-VILOS-LA-SERENA, LA-SERENA-VALLENAR,
# VALLENAR-CALDERA y ANTOFAGASTA. Antes estas plazas salían «sin tarifa» y se estimaban con el promedio.

TRONCALES_R5N = {
    # id: (2 ejes, más de 2 ejes)
    "R5N-LAMPA": (1600, 2900), "R5N-LASVEGAS": (5300, 9400), "R5N-ELMELON": (5300, 9400),
    "R5N-PICHIDANGUI": (5300, 9400), "RDE-TRONCALSUR": (7600, 13550), "RDE-TRONCALNORTE": (7600, 13550),
    "R5N-PUNTACOLORADA": (9400, 12500), "R5N-CACHIYUYO": (9400, 12500), "R5N-TOTORAL": (8650, 11550),
    "R5N-PUERTOVIEJO": (5200, 6900), "ANT-TRONCALR5": (14800, 23150),
}


def _peaje(nombre, lat=0.0, lon=0.0, ref=None):
    return {"nombre": nombre, "ref": ref, "lat": lat, "lon": lon}


@pytest.mark.parametrize("nombre_osm, lat, lon, id_esperado", [
    ("Peaje Tunel el Melon", -32.630, -71.231, "R5N-ELMELON"),
    ("Peaje Túnel El Melón", -32.630, -71.231, "R5N-ELMELON"),
    ("Peaje Pichidangui", -32.175, -71.521, "R5N-PICHIDANGUI"),
    ("Peaje Puerto Oscuro", -31.420, -71.571, "RDE-TRONCALSUR"),
    ("(sin nombre en OSM)", -30.4082, -71.4455, "RDE-TRONCALNORTE"),    # Troncal Norte: el nodo no tiene tags
    ("(sin nombre en OSM)", -30.4082, -71.4455 + 0.002, "RDE-TRONCALNORTE"),
    ("Peaje Punta Colorada", -29.371, -71.073, "R5N-PUNTACOLORADA"),
    ("Peaje Cachiyuyo Troncal", -29.087, -70.917, "R5N-CACHIYUYO"),
    ("Peaje Totoral", -27.997, -70.566, "R5N-TOTORAL"),
    ("Peaje Puerto Viejo", -27.348, -70.636, "R5N-PUERTOVIEJO"),
    ("(sin nombre en OSM)", -23.4540, -70.1252, "ANT-TRONCALR5"),         # Antofagasta: el nodo no tiene tags
])
def test_cada_plaza_troncal_de_la_ruta_5_norte_se_asigna_a_su_tarifa(nombre_osm, lat, lon, id_esperado):
    t = peajes.buscar_tarifa(_peaje(nombre_osm, lat, lon), peajes.cargar_tarifas())
    assert t is not None and t["id"] == id_esperado


def test_las_tarifas_troncales_son_las_de_los_pdf_del_mop():
    tabla = {t["id"]: t for t in peajes.cargar_tarifas()}
    for id_, (dos, mas) in TRONCALES_R5N.items():
        t = tabla[id_]
        assert (t["camion_2_ejes"]["fp"], t["camion_mas_2_ejes"]["fp"]) == (dos, mas), id_
        assert t["camion_2_ejes"]["punta"] == dos and t["camion_mas_2_ejes"]["punta"] == mas, id_   # sin punta
        assert t["tipo"] == "troncal" and t["fuente"], id_


def test_un_sin_nombre_lejos_de_las_plazas_conocidas_sigue_sin_tarifa():
    # el pórtico sin nombre cerca de Llay Llay (km 97 de la ruta a Arica) todavía no está identificado
    assert peajes.buscar_tarifa(_peaje("(sin nombre en OSM)", -32.8405, -71.0294), peajes.cargar_tarifas()) is None


def test_el_lateral_tongoy_no_se_confunde_con_la_troncal_norte():
    assert peajes.buscar_tarifa(_peaje("Peaje Lateral Tongoy Acceso Sur", -30.352, -71.432), peajes.cargar_tarifas()) is None


# --------------------------------------------------------------------------- Ruta 68 y Costanera Norte (tarifas 2026 del MOP)
# Santiago → Valparaíso cobraba 13 peajes, todos estimados con el promedio troncal ($147.485 con más de 2 ejes):
# la tabla no tenía la Ruta 68 ni Costanera Norte, el pórtico de Lo Prado y el de Zapata se cobraban aparte
# de su plaza, los pórticos urbanos se estimaban como troncales y los laterales de paso se cobraban.

@pytest.fixture(scope="module")
def linea_valparaiso():
    return fixture_json("ors_ruta_santiago_valparaiso.geojson")["geometry"]["coordinates"]


def test_santiago_valparaiso_cobra_cada_peaje_una_vez_y_con_tarifa(linea_valparaiso):
    d = peajes.peajes_en_ruta(linea_valparaiso, 3)
    # los 5 laterales de la Ruta 68 quedan a 25-31 m, en la rampa de su enlace: de paso no se pagan
    assert [p["id"] for p in d] == ["CN-P5", "CN-P6.1", "CN-P6.2", "CN-P9", "R68-LOPRADO", "R68-ZAPATA"]
    assert all(p["origen"] == "tabla" for p in d)
    troncales = [p for p in d if p["id"] in ("R68-LOPRADO", "R68-ZAPATA")]
    assert [(p["fp"], p["punta"]) for p in troncales] == [(8600, 12900), (8600, 12900)]
    # 4 pórticos de Costanera Norte (categoría 3, punta) + 2 troncales: $36.515 (antes $147.485)
    assert peajes.resolver_peajes(d)["monto"] == (4134 + 1384 + 2107 + 3090) + 2 * 12900 == 36515
    de_paso = peajes.cotizar_peajes(peajes.cruzar_peajes(linea_valparaiso, peajes.elementos_osm(linea_valparaiso)),
                                    peajes.cargar_tarifas(), 3).de_paso
    assert [p["id"] for p in de_paso] == ["R68-LATZAPATA", "R68-ENLACE77", "R68-ENLACE79", "R68-ENLACE83", "R68-QUINTAY"]


def test_un_lateral_se_cobra_solo_si_la_ruta_pasa_por_el():
    tabla = [{"id": "LAT", "tipo": "lateral", "nombre": "Lateral", "match": {"texto": "Lateral"}, "confianza": "alta",
              "camion_2_ejes": {"fp": 1900, "punta": 1900}, "camion_mas_2_ejes": {"fp": 3500, "punta": 3500}}]
    sobre = {"pos": 1000, "dist": 0.0, "tipo": "plaza", "nombre": "Lateral", "lat": -33.0, "lon": -71.0}
    al_lado = {**sobre, "dist": 28.0}
    assert peajes.cotizar_peajes([sobre], tabla, 3).punta == 3500          # entra o sale por ese enlace
    r = peajes.cotizar_peajes([al_lado], tabla, 3)
    assert r.punta == 0 and r.detalle == [] and [x["id"] for x in r.de_paso] == ["LAT"]


def test_portico_sin_nombre_junto_a_una_plaza_con_nombre_es_la_misma_plaza():
    plaza = {"barrier": "toll_booth", "name": "Peaje Troncal Lo Prado"}
    for orden in ([_nodo(1, -32.5, {"highway": "toll_gantry"}), _nodo(2, -32.4964, plaza)],     # ~400 m
                  [_nodo(2, -32.5, plaza), _nodo(1, -32.4964, {"highway": "toll_gantry"})]):
        g = peajes.cruzar_peajes(RECTA, orden)
        assert [(x["nombre"], x["n"]) for x in g] == [("Peaje Troncal Lo Prado", 2)]


def test_plaza_sin_nombre_junto_a_una_troncal_sigue_siendo_otro_peaje():
    # el Lateral Zapata no tiene nombre en OSM y queda a 1 km de la troncal; a 400 m tampoco se une
    els = [_nodo(1, -32.5, {"barrier": "toll_booth", "name": "Peaje Zapata Rutas del Pacífico"}),
           _nodo(2, -32.4964, {"barrier": "toll_booth"})]
    assert len(peajes.cruzar_peajes(RECTA, els)) == 2


def test_portico_urbano_sin_tarifa_se_estima_con_los_urbanos():
    assert peajes.es_portico_urbano({"tipo": "pórtico", "nombre_osm": "P10 Ruta 5 Norte - Pedro Fontova", "ref": "P10"})
    assert peajes.es_portico_urbano({"tipo": "pórtico", "nombre_osm": "P6.2 Petersen - Américo Vespucio Poniente"})
    assert not peajes.es_portico_urbano({"tipo": "pórtico", "nombre_osm": "(sin nombre en OSM)", "ref": None})
    assert not peajes.es_portico_urbano({"tipo": "plaza", "nombre_osm": "Peaje Pichidangui"})


def test_costanera_norte_se_reconoce_en_los_dos_sentidos_y_no_confunde_otras_autopistas():
    tabla = peajes.cargar_tarifas()
    ids = {n: (peajes.buscar_tarifa(_peaje(n), tabla) or {}).get("id") for n in (
        "P05 Carrascal - Vivaceta", "P09 Ruta 68 - Américo Vespucio Poniente", "P3 Ruta 68 - Costanera Norte")}
    assert ids == {"P05 Carrascal - Vivaceta": "CN-P5", "P09 Ruta 68 - Américo Vespucio Poniente": "CN-P9",
                   "P3 Ruta 68 - Costanera Norte": None}
