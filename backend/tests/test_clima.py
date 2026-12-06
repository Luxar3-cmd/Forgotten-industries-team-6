"""Avisos de clima en la ruta (Open-Meteo), sin red: la consulta HTTP se reemplaza por una función."""
from datetime import date

from app.config import Config
from app.modulos.cotizador import clima

HOY = date(2026, 12, 6)
POLILINEA = [[-70.65 - i * 0.01, -33.44 + i * 0.1] for i in range(150)]  # GeoJSON: [lon, lat]


def _dia(codigo=3, lluvia=0.0, nieve=0.0, viento=20.0):
    return {"weather_code": codigo, "precipitation_sum": lluvia, "snowfall_sum": nieve, "wind_gusts_10m_max": viento}


def _respuesta(*dias):
    def consultar(url, params):
        assert params["start_date"] == params["end_date"]
        assert len(params["latitude"].split(",")) == clima.PUNTOS
        return [{"daily": {"time": [params["start_date"]], **{k: [v] for k, v in d.items()}}} for d in dias]
    return consultar


def test_puntos_repartidos_con_extremos():
    puntos = clima.puntos_muestra(POLILINEA)
    assert len(puntos) == clima.PUNTOS
    assert puntos[0] == (-33.44, -70.65)
    assert puntos[-1] == (round(-33.44 + 149 * 0.1, 3), round(-70.65 - 149 * 0.01, 3))


def test_avisa_lluvia_fuerte_y_niebla_sin_repetir():
    consultar = _respuesta(_dia(), _dia(63, lluvia=22.4), _dia(65, lluvia=30), _dia(45))
    avisos = clima.avisos_clima(POLILINEA, date(2026, 12, 7), "Santiago", "La Serena", hoy=HOY, consultar=consultar)
    assert len(avisos) == 2
    assert "lluvia fuerte (unos 22 mm)" in avisos[0] and "mañana" in avisos[0]
    assert "niebla llegando a La Serena" in avisos[1]


def test_tormenta_nieve_y_viento():
    consultar = _respuesta(_dia(95), _dia(nieve=2.0), _dia(viento=85), _dia())
    avisos = clima.avisos_clima(POLILINEA, None, "Santiago", "Temuco", hoy=HOY, consultar=consultar)
    assert [a.split("se pronostica ")[1].split(" ")[0] for a in avisos] == ["tormenta", "nieve", "viento"]
    assert "saliendo de Santiago hoy" in avisos[0]


def test_buen_tiempo_no_avisa():
    assert clima.avisos_clima(POLILINEA, None, hoy=HOY, consultar=_respuesta(*[_dia()] * 4)) == []


def test_fuera_del_pronostico_o_sin_ruta_no_consulta():
    def no_llamar(url, params):
        raise AssertionError("no debía consultar")
    assert clima.avisos_clima(POLILINEA, date(2026, 12, 30), hoy=HOY, consultar=no_llamar) == []
    assert clima.avisos_clima(POLILINEA, date(2026, 12, 1), hoy=HOY, consultar=no_llamar) == []
    assert clima.avisos_clima([], None, hoy=HOY, consultar=no_llamar) == []


def test_si_falla_la_consulta_no_hay_aviso():
    def falla(url, params):
        raise TimeoutError("lento")
    assert clima.avisos_clima(POLILINEA, None, hoy=HOY, consultar=falla) == []


def test_config_de_tests_no_sale_a_la_red():
    assert Config().clima_activo is False
