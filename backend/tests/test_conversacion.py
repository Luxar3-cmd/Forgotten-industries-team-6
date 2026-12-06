"""POST /conversacion/turno con el LLM simulado: ninguna prueba toca la red.

Estos tests revisan el contrato y la revisión del servidor. Si el modelo clasifica bien las frases
reales se mide aparte, con Mistral de verdad: `pruebas/conductor_casos.py`.
"""
import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.config import Config
from app.llm import ClienteFalso
from app.main import crear_app
from app.modulos.conversacion import servicio
from app.modulos.conversacion.esquemas import MAX_TURNOS

COTIZACION = {"origen": "Santiago", "destino": "Rancagua", "precio_cliente": 124000, "ganancia": 29183,
              "no_sumados": ["SOAP"], "estado": "abierta"}


def turno(motor, respuesta_modelo, texto="hola", estado=None, historial=None, config=None):
    fake = ClienteFalso(respuestas=[respuesta_modelo])
    app = crear_app(config or Config(), motor=motor)
    app.state.cliente_llm = fake
    with TestClient(app) as c:
        r = c.post("/conversacion/turno", json={"texto": texto, "estado": estado or {}, "historial": historial or []})
    return r, fake


def test_devuelve_la_decision_del_modelo(motor):
    r, _ = turno(motor, {"accion": "corregir"}, "oye, me quedo a dormir allá, son dos días", {"cotizacion": COTIZACION})
    assert r.status_code == 200
    # la frase va tal cual: un resumen del modelo puede perder datos («son dos días» sin la noche)
    assert r.json() == {"accion": "corregir", "texto": "oye, me quedo a dormir allá, son dos días", "respuesta": [],
                        "ajuste": None}


def test_el_prompt_lleva_la_base_de_conocimiento_sin_lo_por_confirmar(motor, tmp_path, monkeypatch):
    archivo = tmp_path / "conocimiento.md"
    archivo.write_text("# Título\nreglas del archivo\n\n## Plan\n- Cuesta 35 mil.\n> por confirmar: sale gratis\n")
    monkeypatch.setattr(servicio, "ARCHIVO_CONOCIMIENTO", archivo)
    servicio.conocimiento.cache_clear()
    servicio._montos_conocidos.cache_clear()
    try:
        _, fake = turno(motor, {"accion": "responder", "respuesta": ["Cuesta 35 mil al mes."]})
        prompt = fake.llamadas[0][0]["content"]
        assert "## Plan" in prompt and "Cuesta 35 mil." in prompt
        assert "por confirmar" not in prompt and "sale gratis" not in prompt and "reglas del archivo" not in prompt
    finally:
        servicio.conocimiento.cache_clear()
        servicio._montos_conocidos.cache_clear()


def test_la_base_de_conocimiento_no_pasa_el_tope():
    assert len(servicio.ARCHIVO_CONOCIMIENTO.read_text(encoding="utf-8")) <= servicio.MAX_CONOCIMIENTO


def test_el_historial_se_recorta_a_los_ultimos_turnos(motor):
    historial = [{"quien": "camionero" if i % 2 else "ia", "texto": f"turno {i}"} for i in range(10)]
    _, fake = turno(motor, {"accion": "responder", "respuesta": ["Hola."]}, historial=historial)
    usuario = fake.llamadas[0][1]["content"]
    assert "turno 9" in usuario and f"turno {10 - MAX_TURNOS}" in usuario and f"turno {9 - MAX_TURNOS}" not in usuario


def test_una_accion_imposible_pasa_a_responder_con_la_guia(motor):
    r, _ = turno(motor, {"accion": "corregir"}, "son 3 días")  # sin cotización
    j = r.json()
    assert j["accion"] == "responder" and j["texto"] is None and j["ajuste"]
    assert j["respuesta"] == ["Cuéntame el viaje: de dónde a dónde y qué llevas."]


def test_confirmar_sin_propuesta_no_ejecuta_nada(motor):
    r, _ = turno(motor, {"accion": "confirmar_si"}, "sí", {"cotizacion": COTIZACION, "espera": "confirmar"})
    assert r.json()["accion"] == "responder"
    r, _ = turno(motor, {"accion": "confirmar_si"}, "sí",
                 {"cotizacion": COTIZACION, "espera": "confirmar", "propuesta": "mandar"})
    assert r.json()["accion"] == "confirmar_si"


@pytest.mark.parametrize("dicho", ["Son $124.000.", "Te quedan 29 lucas.", "El diésel suma 45.300 pesos."])
def test_un_monto_inventado_pasa_a_explicar_con_los_datos_de_la_app(motor, dicho):
    r, _ = turno(motor, {"accion": "responder", "respuesta": [dicho]}, "¿cuánto es?", {"cotizacion": COTIZACION})
    j = r.json()
    assert j["accion"] == "explicar" and j["texto"] == "¿cuánto es?" and j["respuesta"] == []


def test_un_monto_inventado_sin_cotizacion_dice_que_no_tiene_el_dato(motor):
    r, _ = turno(motor, {"accion": "responder", "respuesta": ["Un flete a Rancagua sale 120 mil."]}, "¿cuánto sale?")
    assert r.json()["respuesta"][0] == "No tengo ese dato."


def test_los_montos_de_la_base_de_conocimiento_se_pueden_decir(motor):
    r, _ = turno(motor, {"accion": "responder", "respuesta": ["El plan cuesta 35 mil pesos al mes.", "Son 3 gratis."]},
                 "cuánto cuesta", {"espera": "suscripcion"})
    assert r.json()["accion"] == "responder" and r.json()["respuesta"][0] == "El plan cuesta 35 mil pesos al mes."


def test_responder_sin_respuesta_usa_la_guia_y_se_corta_en_tres_frases(motor):
    r, _ = turno(motor, {"accion": "responder", "respuesta": []}, "eh", {"espera": "post_viaje"})
    assert r.json()["respuesta"] == ["Cuéntame si en el viaje pasó algo distinto a lo cotizado, o dime «salió todo bien»."]
    r, _ = turno(motor, {"accion": "responder", "respuesta": ["Uno.", "Dos.", "Tres.", "Cuatro."]})
    assert r.json()["respuesta"] == ["Uno.", "Dos.", "Tres."]


def test_las_acciones_con_datos_no_llevan_respuesta_y_sin_texto_usan_lo_dicho(motor):
    r, _ = turno(motor, {"accion": "cotizar", "respuesta": ["Voy."]}, "de Santiago a Rancagua con fierro")
    assert r.json()["texto"] == "de Santiago a Rancagua con fierro" and r.json()["respuesta"] == []


def test_apagado_responde_503(motor):
    r, fake = turno(motor, {"accion": "responder"}, config=dataclasses.replace(Config(), conductor_activo=False))
    assert r.status_code == 503 and r.json()["codigo"] == "conductor_apagado" and fake.llamadas == []


def test_json_invalido_dos_veces_es_422(motor):
    r, fake = turno(motor, "esto no es json")
    assert r.status_code == 422 and len(fake.llamadas) == 2


def test_montos_entiende_las_formas_chilenas():
    assert servicio.montos("$35.000, 900 lucas, 1,5 millones, 3 días y 8 horas") == {35000, 900000, 1500000}


def test_otro_precio_sin_la_pregunta_del_cliente_es_una_correccion(motor):
    # anotar otro precio cierra la cotización como aceptada: «le cobro 200 lucas» no puede hacer eso
    r, _ = turno(motor, {"accion": "otro_precio"}, "le cobro 200 lucas", {"cotizacion": COTIZACION})
    assert r.json()["accion"] == "corregir" and r.json()["ajuste"]
    r, _ = turno(motor, {"accion": "otro_precio"}, "quedamos en 110 lucas",
                 {"cotizacion": COTIZACION, "espera": "precio_cliente"})
    assert r.json()["accion"] == "otro_precio"


def test_con_la_cotizacion_enviada_la_guia_pide_la_respuesta_del_cliente(motor):
    r, _ = turno(motor, {"accion": "confirmar_no"}, "no, espera", {"cotizacion": {**COTIZACION, "estado": "enviada"}})
    assert r.json()["respuesta"] == ["Cuando el cliente te responda, dime si aceptó."]


@pytest.mark.parametrize("accion", ["camion", "cotizar", "corregir"])
def test_en_el_primer_uso_todo_va_al_perfil(motor, accion):
    r, _ = turno(motor, {"accion": accion}, "mi camión es un Scania de 3 ejes", {"espera": "perfil"})
    assert r.json()["accion"] == "perfil" and r.json()["texto"] == "mi camión es un Scania de 3 ejes"
