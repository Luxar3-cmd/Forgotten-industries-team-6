import httpx
import pytest

from app.errores import ErrorNegocio
from app.modulos.cotizador.ruta import ClienteORS, interpretar_respuesta, Lugar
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
