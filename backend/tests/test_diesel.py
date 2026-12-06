from datetime import datetime

import httpx
import pytest

from app.errores import ErrorNegocio
from app.modulos.cotizador import diesel
from tests.conftest import fixture_json

AHORA = datetime(2026, 12, 5, 12, 0)


@pytest.fixture(scope="module")
def estaciones():
    return fixture_json("cne_estaciones_sintetico.json")["data"]


@pytest.fixture(scope="module")
def linea():
    return fixture_json("ors_ruta_santiago_losandes.geojson")["features"][0]["geometry"]["coordinates"]


def test_normalizar_acepta_precios_como_dict_o_lista(estaciones):
    colina, los_andes = diesel.normalizar(estaciones[1])[0], diesel.normalizar(estaciones[3])[0]
    assert colina["precio"] == 1269.5 and colina["comuna"] == "Colina"      # coma decimal
    assert los_andes["precio"] == 1259 and los_andes["actualizado"] == datetime(2026, 12, 2, 9, 0)  # lista
    assert diesel.normalizar(estaciones[8]) == []                             # solo bencina


def test_filtros_descartan_lo_que_no_sirve(estaciones):
    filas = {e["codigo"]: diesel.normalizar(e) for e in estaciones}
    ok = lambda cod: any(diesel.aceptable(f, 14, AHORA) for f in filas[cod])
    assert ok("1001") and ok("1003")
    assert not ok("2001")  # $142/L, error de tipeo
    assert not ok("2002")  # en mantención
    assert not ok("2003")  # sin actualizar hace dos meses


def test_precio_de_referencia_es_la_mediana_cerca_de_la_ruta(estaciones, linea):
    r = diesel.precio_diesel(estaciones, linea, radio_km=3, max_dias=14, ahora=AHORA)
    assert r["n"] == 4 and (r["min"], r["max"]) == (1239, 1269.5)
    assert r["precio_clp_litro"] == 1254  # mediana de 1239, 1249, 1259 y 1269,5
    assert "Comisión Nacional de Energía" in r["fuente"]
    assert [e["km_ruta"] for e in r["estaciones"]] == sorted(e["km_ruta"] for e in r["estaciones"])
    assert all(e["desvio_km"] < 1 for e in r["estaciones"])
    # la estación de Valparaíso a $1.190 quedó fuera por lejana
    assert 1190 not in [e["precio"] for e in r["estaciones"]]


def test_sin_ruta_entra_todo_el_pais(estaciones):
    r = diesel.precio_diesel(estaciones, None, ahora=AHORA)
    assert r["n"] == 5 and 1190 in [e["precio"] for e in r["estaciones"]]


def test_sin_estaciones_utilizables(estaciones, linea):
    with pytest.raises(diesel.SinPrecioDiesel):
        diesel.precio_diesel(estaciones, linea, max_dias=1, ahora=AHORA)
    with pytest.raises(diesel.SinPrecioDiesel):
        diesel.precio_diesel([], linea, ahora=AHORA)


def _cliente_cne(estaciones, vistas, token_en=None):
    def manejar(req: httpx.Request) -> httpx.Response:
        vistas.append(req)
        if req.url.path.endswith("/login"):
            return httpx.Response(200, json=token_en or {"data": {"token": "tok-falso"}})
        return httpx.Response(200, json={"data": estaciones})

    return diesel.ClienteCNE("a@b.cl", "secreta", http=httpx.Client(transport=httpx.MockTransport(manejar)))


def test_cliente_hace_login_baja_estaciones_y_las_guarda_en_cache(estaciones):
    vistas = []
    c = _cliente_cne(estaciones, vistas)
    assert len(c.estaciones()) == 9
    assert len(c.estaciones()) == 9
    assert [r.url.path for r in vistas] == ["/api/login", "/api/v4/estaciones"]  # la segunda salió del caché
    assert vistas[1].headers["authorization"] == "Bearer tok-falso"
    assert len(c.estaciones(refrescar=True)) == 9 and len(vistas) == 4


def test_token_en_primer_nivel(estaciones):
    c = _cliente_cne(estaciones, [], token_en={"access_token": "t2"})
    assert c.obtener_token() == "t2"


def test_cne_sin_credenciales_o_caida_responde_502(estaciones):
    with pytest.raises(ErrorNegocio) as e:
        diesel.ClienteCNE(None, None).obtener_token()
    assert e.value.status == 502
    caido = diesel.ClienteCNE("a", "b", http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    with pytest.raises(ErrorNegocio):
        caido.estaciones()


def test_respaldo_cuando_la_cne_no_responde(estaciones, linea):
    caido = diesel.ClienteCNE("a", "b", http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    r = diesel.precio_diesel_o_respaldo(caido, linea, 1300, ahora=AHORA)
    assert (r["precio_clp_litro"], r["origen"]) == (1300, "estimado")
    assert "$1.300" in r["aviso"] and "!" not in r["aviso"]
    with pytest.raises(diesel.SinPrecioDiesel):  # sin respaldo no se inventa un número
        diesel.precio_diesel_o_respaldo(caido, linea, None, ahora=AHORA)


def test_en_vivo_no_usa_respaldo(estaciones, linea):
    r = diesel.precio_diesel_o_respaldo(_cliente_cne(estaciones, []), linea, 1300, ahora=AHORA)
    assert (r["precio_clp_litro"], r["origen"], r["aviso"]) == (1254, "en_vivo", None)


# --------------------------------------------------------------------------- precio para cotizar

def test_estacion_dictada_por_marca_y_comuna(estaciones, linea):
    r = diesel.resolver_precio_diesel(_cliente_cne(estaciones, []), linea, None, "cargo en la Copec de Colina", ahora=AHORA)
    assert (r["precio_clp_litro"], r["origen"], r["avisos"]) == (1249, "dictado", [])
    assert "Copec" in r["fuente"] and "Colina" in r["fuente"] and "CNE" in r["fuente"]
    r = diesel.resolver_precio_diesel(_cliente_cne(estaciones, []), linea, None, "la Petrobras de Llay Llay", ahora=AHORA)
    assert (r["precio_clp_litro"], r["origen"]) == (1239, "dictado")


def test_estacion_dictada_por_direccion(estaciones, linea):
    r = diesel.resolver_precio_diesel(_cliente_cne(estaciones, []), linea, None, "en la estación Ruta 5 Norte km 1002", ahora=AHORA)
    assert r["origen"] == "dictado" and r["precio_clp_litro"] == 1270  # 1269,5 redondeado


def test_estacion_que_no_esta_en_la_ruta_usa_la_mediana_y_avisa(estaciones, linea):
    for texto in ("la Shell de Arica", "la Copec de Valparaíso", "cargo por ahí"):
        r = diesel.resolver_precio_diesel(_cliente_cne(estaciones, []), linea, None, texto, ahora=AHORA)
        assert (r["precio_clp_litro"], r["origen"]) == (1254, "en_vivo")
        assert r["avisos"] == ["No encontré esa estación en la ruta; usé el precio de la zona."]


def test_sin_estacion_dictada_no_hay_aviso_y_la_fuente_cuenta_las_estaciones(estaciones, linea):
    r = diesel.resolver_precio_diesel(_cliente_cne(estaciones, []), linea, 1300, None, ahora=AHORA)
    assert r["avisos"] == [] and r["fuente"] == "CNE, mediana de 4 estaciones a ≤3 km de la ruta"


def test_antiguedad_filtra_estaciones_antes_de_elegir_la_dictada(estaciones, linea):
    # la estación 2003 tiene el precio sin actualizar hace dos meses: no cuenta como «de la ruta»
    filas = [f for e in estaciones if e["codigo"] == "2003" for f in diesel.normalizar(e)]
    assert filas and not any(diesel.aceptable(f, 14, AHORA) for f in filas)
    r = diesel.resolver_precio_diesel(_cliente_cne(estaciones, []), linea, None, filas[0]["marca"] + " de " + filas[0]["comuna"], ahora=AHORA)
    assert r["origen"] == "en_vivo"


def test_cne_caida_con_estacion_dictada_avisa_las_dos_cosas(linea):
    caido = diesel.ClienteCNE("a", "b", http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    r = diesel.resolver_precio_diesel(caido, linea, 1300, "la Copec de Colina", ahora=AHORA)
    assert (r["precio_clp_litro"], r["origen"]) == (1300, "estimado")
    assert len(r["avisos"]) == 2 and "$1.300" in r["avisos"][0]
    with pytest.raises(diesel.SinPrecioDiesel):
        diesel.resolver_precio_diesel(caido, linea, None, None, ahora=AHORA)
