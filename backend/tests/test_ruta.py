import httpx
import pytest

from app.errores import ErrorNegocio
from app.modulos.cotizador.ruta import ClienteORS, Lugar, consulta_geocodificador, interpretar_respuesta
from tests.conftest import fixture_json

SANTIAGO = {"geometry": {"coordinates": [-70.6506, -33.4372]}, "properties": {"label": "Santiago, RM, Chile"}}
LOS_ANDES = {"geometry": {"coordinates": [-70.5983, -32.8337]}, "properties": {"label": "Los Andes, VS, Chile"}}


def _cliente(vistas):
    ruta = fixture_json("ors_ruta_santiago_losandes.geojson")

    def manejar(req: httpx.Request) -> httpx.Response:
        vistas.append(req)
        if req.url.path.endswith("/search"):
            texto = req.url.params["text"]
            f = {"Santiago": SANTIAGO, "Los Andes": LOS_ANDES}.get(texto.split(",")[0])
            return httpx.Response(200, json={"features": [f] if f else []})
        return httpx.Response(200, json=ruta)

    return ClienteORS("clave-falsa", http=httpx.Client(transport=httpx.MockTransport(manejar)))


def test_ruta_santiago_los_andes_con_ruta_real_guardada():
    vistas = []
    r = _cliente(vistas).ruta(["Santiago, Chile", "Los Andes, Chile"], peso_t=18, altura_m=4.0)

    assert r.distancia_km == pytest.approx(80.05, abs=0.01)  # mismo valor que el spike
    assert r.duracion_h > 0.5
    assert len(r.tramos) == 1 and r.tramos[0].desde == "Santiago, Chile"
    assert len(r.polilinea) == 690
    assert r.lugares[1].etiqueta == "Los Andes, VS, Chile"

    pedido = vistas[-1]
    assert pedido.headers["authorization"] == "clave-falsa"
    import json
    cuerpo = json.loads(pedido.content)
    assert cuerpo["radiuses"] == [-1, -1] and cuerpo["extra_info"] == ["tollways"] and cuerpo["instructions"] is True
    assert cuerpo["options"]["profile_params"]["restrictions"] == {"weight": 18, "height": 4.0}
    assert "driving-hgv" in str(pedido.url)

    d = r.a_detalle_ruta()
    assert d["geojson"]["geometry"]["type"] == "LineString" and len(d["puntos"]) == 2


def test_lugar_que_no_existe_pide_decirlo_de_otra_forma():
    with pytest.raises(ErrorNegocio) as e:
        _cliente([]).ruta(["Santiago", "Nuevo Pangui"])
    assert e.value.status == 422 and e.value.codigo == "lugar_no_encontrado"
    assert "Nuevo Pangui" in e.value.detalle and e.value.pregunta


def test_faltan_origen_o_destino():
    with pytest.raises(ErrorNegocio) as e:
        _cliente([]).ruta(["Santiago"])
    assert e.value.status == 422


def test_sin_clave_o_con_falla_del_servicio_responde_502():
    sin_clave = ClienteORS(None, http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200))))
    with pytest.raises(ErrorNegocio) as e:
        sin_clave.geocodificar("Santiago")
    assert e.value.status == 502
    caido = ClienteORS("k", http=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(410))))
    with pytest.raises(ErrorNegocio):
        caido.geocodificar("Santiago")


def test_respuesta_inesperada():
    with pytest.raises(ErrorNegocio):
        interpretar_respuesta({"features": []}, [Lugar("a", 0, 0, "a")])


# --------------------------------------------------------------------------- caché, restricciones y link

def test_geocodificar_lanza_lugar_no_encontrado_y_cachea():
    from app.modulos.cotizador.ruta import LugarNoEncontrado
    vistas = []
    c = _cliente(vistas)
    with pytest.raises(LugarNoEncontrado) as e:
        c.geocodificar("Nuevo Pangui")
    assert e.value.texto == "Nuevo Pangui"
    a, b = c.geocodificar("Santiago"), c.geocodificar("  santiago ")
    assert a is b and len([v for v in vistas if v.url.path.endswith("/search")]) == 2  # 1 fallida + 1 acierto


def test_geocodifica_con_pelias_de_heigit_en_chile():
    vistas = []
    _cliente(vistas).geocodificar("Santiago")
    assert vistas[0].url.host == "api.heigit.org" and vistas[0].url.params["boundary.country"] == "CL"
    assert "openrouteservice.org" not in str(vistas[0].url)


def test_las_rutas_se_cachean_por_puntos_y_camion():
    from types import SimpleNamespace
    vistas = []
    c = _cliente(vistas)
    lugares = [c.geocodificar("Santiago"), c.geocodificar("Los Andes")]
    camion = SimpleNamespace(peso_bruto_t=18, altura_m=4.0)
    a, b = c.calcular_ruta(lugares, camion), c.calcular_ruta(lugares, camion)
    assert a is b and len([v for v in vistas if v.method == "POST"]) == 1
    c.calcular_ruta(lugares, None)
    assert len([v for v in vistas if v.method == "POST"]) == 2   # otro camión, otra ruta


def test_restricciones_solo_si_el_camion_las_tiene():
    import json
    from types import SimpleNamespace
    vistas = []
    c = _cliente(vistas)
    lugares = [c.geocodificar("Santiago"), c.geocodificar("Los Andes")]
    c.calcular_ruta(lugares, SimpleNamespace(peso_bruto_t=None, altura_m=None))
    c.calcular_ruta(lugares, SimpleNamespace(peso_bruto_t=20, altura_m=None))
    sin, solo_peso = [json.loads(v.content) for v in vistas if v.method == "POST"]
    assert "options" not in sin
    assert solo_peso["options"]["profile_params"]["restrictions"] == {"weight": 20}


def test_link_de_google_maps_con_paradas():
    from urllib.parse import parse_qs, urlparse
    from app.modulos.cotizador.ruta import link_navegacion
    u = urlparse(link_navegacion("Santiago", ["Quintero", "Los Vilos"], "Papudo"))
    q = parse_qs(u.query)
    assert u.netloc == "www.google.com" and u.path == "/maps/dir/" and q["api"] == ["1"]
    assert q["origin"] == ["Santiago"] and q["destination"] == ["Papudo"] and q["waypoints"] == ["Quintero|Los Vilos"]
    assert "waypoints" not in link_navegacion("Santiago", [], "Papudo")


# --------------------------------------------------------------------------- elegir entre los resultados de Pelias
# Formas copiadas de respuestas reales de api.heigit.org/pelias (2026-12-06).

def _f(capa, nombre, lon, lat, label):
    return {"geometry": {"coordinates": [lon, lat]},
            "properties": {"layer": capa, "name": nombre, "label": label, "confidence": 1}}


VALPARAISO = [
    _f("region", "De Valparaiso", -70.881, -32.500, "De Valparaiso, Chile"),
    _f("locality", "Valparaiso", -71.528, -33.013, "Valparaiso, VS, Chile"),
    _f("county", "Marga Marga", -71.213, -33.103, "Marga Marga, VS, Chile"),
]
VINA = [
    _f("locality", "Valparaiso", -71.528, -33.013, "Valparaiso, VS, Chile"),
    _f("localadmin", "Viña del Mar", -71.516, -33.029, "Viña del Mar, VS, Chile"),
]
LOS_ANDES_PELIAS = [
    _f("locality", "Los Andes", -70.623, -32.835, "Los Andes, VS, Chile"),
    _f("localadmin", "Los Andes", -70.240, -32.950, "Los Andes, VS, Chile"),  # centroide de la comuna, en la cordillera
]


def _cliente_con(features):
    return ClienteORS("k", http=httpx.Client(transport=httpx.MockTransport(
        lambda req: httpx.Response(200, json={"features": features}))))


def test_valparaiso_no_cae_en_el_centroide_de_la_region():
    lugar = _cliente_con(VALPARAISO).geocodificar("Valparaíso, Chile")
    assert (lugar.lon, lugar.lat) == (-71.528, -33.013) and lugar.etiqueta == "Valparaiso, VS, Chile"


def test_vina_del_mar_no_se_confunde_con_valparaiso():
    lugar = _cliente_con(VINA).geocodificar("Viña del Mar, Chile")
    assert lugar.etiqueta == "Viña del Mar, VS, Chile"


def test_con_el_mismo_nombre_gana_la_localidad_y_no_el_centroide_de_la_comuna():
    lugar = _cliente_con(LOS_ANDES_PELIAS).geocodificar("Los Andes, Chile")
    assert (lugar.lon, lugar.lat) == (-70.623, -32.835)


def test_si_solo_hay_un_area_grande_la_usa_en_vez_de_decir_que_no_existe():
    solo_region = [_f("region", "De Aysen", -72.0, -46.0, "De Aysen, Chile")]
    assert _cliente_con(solo_region).geocodificar("Aysén").etiqueta == "De Aysen, Chile"


def test_pide_varios_candidatos_a_pelias():
    vistas = []
    c = _cliente(vistas)
    c.geocodificar("Santiago")
    assert vistas[0].url.params["size"] == "5"


# --------------------------------------------------------------------------- cómo lo dicen los camioneros
# Con el texto tal cual, Pelias respondía una calle de otro lugar: «puerto de Valparaíso» -> Quilicura,
# «puerto de San Antonio» -> Algarrobo, «el puerto de Valparaíso» -> Puerto Varas, «Con Con» -> Cartagena.

@pytest.mark.parametrize("dicho, consulta", [
    ("puerto de Valparaíso", "Valparaíso"),
    ("el puerto de Valparaíso", "Valparaíso"),
    ("Puerto de San Antonio", "San Antonio"),
    ("al puerto de San Antonio, Chile", "San Antonio, Chile"),
    ("puerto del Callao", "Callao"),
    ("Con Con", "Concón"),
    ("valpo", "Valparaíso"),
    ("Stgo", "Santiago"),
    ("Viña", "Viña del Mar"),
])
def test_consulta_traduce_el_puerto_y_la_jerga(dicho, consulta):
    assert consulta_geocodificador(dicho) == consulta


@pytest.mark.parametrize("dicho", ["Puerto Montt", "Puerto Varas", "Puerto Natales", "Valparaíso", "Santiago, Chile", "Viña del Mar"])
def test_consulta_no_toca_lo_que_ya_es_un_lugar(dicho):
    assert consulta_geocodificador(dicho) == dicho


def test_geocodificar_pregunta_por_la_ciudad_pero_guarda_lo_dictado():
    vistas = []

    def manejar(req):
        vistas.append(req)
        return httpx.Response(200, json={"features": VALPARAISO})

    c = ClienteORS("k", http=httpx.Client(transport=httpx.MockTransport(manejar)))
    lugar = c.geocodificar("el puerto de Valparaíso")
    assert vistas[0].url.params["text"] == "Valparaíso"
    assert lugar.etiqueta == "Valparaiso, VS, Chile"
    assert lugar.texto == "el puerto de Valparaíso"      # el link de Google Maps usa lo que dijo el camionero
