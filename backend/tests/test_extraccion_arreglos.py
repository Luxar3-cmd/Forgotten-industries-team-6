"""Arreglos deterministas sobre lo que extrae el modelo: día de la semana y paradas repetidas o de paso.

Casos de docs/ux/matriz-pruebas-conversacional.md (CO-15, CO-17, CO-27, CO-28), con Mistral simulado.
"""
from datetime import date

from app.modulos.cotizador.extraccion import _de_paso, ajustar_dia_semana, limpiar_paradas
from tests.test_cotizador_api import PEDIDO, api  # noqa: F401  (fixture)

DOMINGO_6 = date(2026, 12, 6)


def test_el_sabado_y_el_domingo_quedan_en_su_dia():
    # Verificado contra Mistral un domingo: «el sábado» daba el 13 y «el domingo» el lunes 7.
    assert ajustar_dia_semana(date(2026, 12, 13), "Llevo cemento el sábado", DOMINGO_6) == date(2026, 12, 12)
    assert ajustar_dia_semana(date(2026, 12, 7), "salgo el domingo", DOMINGO_6) == date(2026, 12, 13)
    assert ajustar_dia_semana(date(2026, 12, 13), "el SABADO", DOMINGO_6) == date(2026, 12, 12)


def test_se_respeta_la_fecha_del_modelo_cuando_calza_o_hay_otra_señal():
    assert ajustar_dia_semana(date(2026, 12, 8), "el martes", DOMINGO_6) == date(2026, 12, 8)
    assert ajustar_dia_semana(date(2026, 12, 8), "El lunes no, es el martes", DOMINGO_6) == date(2026, 12, 8)
    assert ajustar_dia_semana(date(2026, 12, 13), "el sábado 13", DOMINGO_6) == date(2026, 12, 13)
    assert ajustar_dia_semana(date(2026, 12, 7), "mañana a Santo Domingo", DOMINGO_6) == date(2026, 12, 7)
    assert ajustar_dia_semana(None, "el sábado", DOMINGO_6) is None


def test_la_parada_igual_al_destino_o_al_origen_sale():
    assert limpiar_paradas("Quintero", ["Papudo"], "Papudo") == []
    assert limpiar_paradas("Santiago", ["Quintero", "Papudo"], "Papudo") == ["Quintero"]
    assert limpiar_paradas("Santiago", ["Santiago", "Quintero"], "Papudo") == ["Quintero"]
    assert limpiar_paradas("Santiago", ["Quintero", "Papudo", "Zapallar"], "zapallar") == ["Quintero", "Papudo"]
    assert limpiar_paradas("Santiago", None, "Papudo") == []


def test_pasando_por_no_es_el_origen():
    assert _de_paso("pasando por Quintero, termino en Papudo", "Quintero")
    assert not _de_paso("de Quintero a Papudo", "Quintero")
    assert not _de_paso("salgo de Quintero y paso por Quintero", "Quintero")


def test_dictado_de_paso_sin_origen_pide_de_donde_sale(api):  # noqa: F811
    api.dicta({"origen": "Quintero", "paradas": ["Papudo"], "destino": "Papudo"})
    r = api.post("/borradores", json={"texto": "pasando por Quintero, termino en Papudo"})
    assert r.status_code == 422
    assert r.json()["codigo"] == "datos_faltantes"


def test_dictado_con_el_destino_repetido_como_parada(api):  # noqa: F811
    b = api.borrador({**PEDIDO, "paradas": ["Quintero", "Papudo"]})
    assert b["viaje"]["paradas"] == ["Quintero"]
    assert b["viaje"]["destino"] == "Papudo"


def test_una_correccion_que_deja_el_destino_como_parada_se_limpia(api):  # noqa: F811
    b = api.borrador()
    r = api.corrige(b["id"], {"op": "set_viaje", "campo": "paradas", "agregar": ["Papudo"]})
    assert r.status_code == 200, r.text
    assert r.json()["borrador"]["viaje"]["paradas"] == ["Quintero"]
