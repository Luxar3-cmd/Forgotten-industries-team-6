"""POST /perfil/extraer con el LLM simulado: ninguna prueba toca la red."""
import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.config import Config
from app.llm import ClienteFalso
from app.main import crear_app
from app.modelos import Camion, Camionero, ReglaCosto
from app.modulos.perfil.montos import monto_esta_en_texto
from app.tipicos import cargar_tipicos

TIPICOS = cargar_tipicos()
MONTOS_TIPICOS = {r.monto for r in TIPICOS.reglas if r.monto is not None}


def montar(motor, respuesta):
    fake = ClienteFalso(respuestas=[respuesta])
    app = crear_app(Config(), motor=motor)
    app.state.cliente_llm = fake
    return app, fake


def extraer(motor, respuesta, texto, perfil_actual=None, editando=False):
    app, fake = montar(motor, respuesta)
    with TestClient(app) as c:
        r = c.post("/perfil/extraer", json={"texto": texto, "perfil_actual": perfil_actual, "editando": editando})
    return r, fake


def camion(perfil, i=0):
    return perfil["camiones"][i]


def regla(perfil, clave):
    for r in perfil["reglas"]:
        if r["clave"] == clave:
            return r
    for c in perfil["camiones"]:
        for r in c["reglas"]:
            if r["clave"] == clave:
                return r
    raise AssertionError(f"regla {clave} no encontrada")


def test_primer_uso_precarga_tipicos_y_aplica_lo_dictado(motor):
    r, fake = extraer(
        motor,
        {"marca": None, "modelo": "Actros", "ejes": 3, "margen_pct": 0.35,
         "reglas": [{"clave": "alojamiento", "accion": "excluir"}]},
        "Tengo un Actros de 3 ejes, le saco un 35 y no cobro alojamiento",
    )
    assert r.status_code == 200
    p = r.json()["perfil"]
    assert camion(p)["ejes"] == 3 and camion(p)["modelo"] == "Actros"
    assert p["margen_pct"] == 0.35
    assert camion(p)["origenes"]["ejes"]["origen"] == "dictado"
    assert regla(p, "alojamiento")["activa_por_defecto"] is False
    # Las globales quedan globales; las de camión quedan en el camión.
    assert {x["clave"] for x in p["reglas"]} == {t.clave for t in TIPICOS.reglas if t.clave in ("viatico", "alojamiento", "chofer_extra")}
    assert {x["clave"] for x in camion(p)["reglas"]} == {t.clave for t in TIPICOS.reglas if t.clave not in ("viatico", "alojamiento", "chofer_extra")}
    viatico = regla(p, "viatico")
    assert (viatico["monto"], viatico["origen"], viatico["activa_por_defecto"]) == (50000, "tipico", True)
    assert "Llamada con camionero" in viatico["fuente"]
    # Rendimiento cargado: el típico.
    assert camion(p)["rendimiento_cargado_km_l"] == 3.5
    assert camion(p)["origenes"]["rendimiento_cargado_km_l"]["origen"] == "tipico"
    # El modelo recibió la jerga y las claves conocidas en el system prompt.
    system = fake.llamadas[0][0]["content"]
    assert "lucas" in system and "viatico" in system and "snake_case" in system


def test_no_guarda_nada(motor):
    extraer(motor, {"ejes": 3, "margen_pct": 0.35}, "3 ejes, le saco un 35")
    with Session(motor) as s:
        assert s.exec(select(Camionero)).all() == []
        assert s.exec(select(Camion)).all() == []
        assert s.exec(select(ReglaCosto)).all() == []


def test_correccion_sobre_perfil_actual_cambia_solo_ese_monto(motor):
    primero, _ = extraer(motor, {"ejes": 3, "margen_pct": 0.35}, "3 ejes, le saco un 35")
    actual = primero.json()["perfil"]
    r, fake = extraer(
        motor,
        {"reglas": [{"clave": "viatico", "accion": "incluir", "monto": 60000}]},
        "el viático son 60 lucas",
        actual,
    )
    p = r.json()["perfil"]
    assert regla(p, "viatico")["monto"] == 60000
    assert regla(p, "viatico")["origen"] == "dictado"
    esperado = json.loads(json.dumps(actual))
    regla(esperado, "viatico").update(monto=60000, origen="dictado", fuente="Dictado por el camionero")
    assert p == esperado
    # El perfil actual viaja como contexto para que el modelo entienda la corrección.
    assert "perfil_actual" in fake.llamadas[0][1]["content"]


def test_correccion_que_excluye_deja_la_regla_inactiva_sin_borrarla(motor):
    primero, _ = extraer(motor, {"ejes": 3, "margen_pct": 0.35}, "3 ejes, le saco un 35")
    r, _ = extraer(
        motor, {"reglas": [{"clave": "viatico", "accion": "excluir"}]}, "no cobro viático", primero.json()["perfil"]
    )
    v = regla(r.json()["perfil"], "viatico")
    assert v["activa_por_defecto"] is False and v["monto"] == 50000


def test_concepto_nuevo_crea_la_regla(motor):
    r, _ = extraer(
        motor,
        {"reglas": [{"clave": "Lavado", "accion": "incluir", "monto": 20000, "tipo_calculo": "por_viaje",
                     "nombre": "Lavado"}]},
        "cobro 20 lucas de lavado por viaje",
    )
    lav = regla(r.json()["perfil"], "lavado")
    assert (lav["nombre"], lav["tipo_calculo"], lav["monto"]) == ("Lavado", "por_viaje", 20000)
    assert (lav["origen"], lav["activa_por_defecto"]) == ("dictado", True)


def _perfil_dos_camiones():
    return {
        "margen_pct": 0.3, "horas_manejo_dia": 8,
        "camiones": [
            {"id": 1, "alias": "el 3/4", "ejes": 3, "es_principal": True, "reglas": []},
            {"id": 2, "alias": "la rampla", "ejes": 3, "es_principal": False, "reglas": []},
        ],
        "reglas": [],
    }


def test_edicion_sin_apodo_reclama_y_lista_los_camiones(motor):
    r, _ = extraer(
        motor, {"reglas": [{"clave": "seguro_camion", "accion": "incluir", "monto": 300000}]},
        "seguro 300 mil al mes", _perfil_dos_camiones(), editando=True,
    )
    cuerpo = r.json()
    assert cuerpo["falta_camion"] is True
    assert cuerpo["pregunta"].startswith("No dijiste el nombre del camión")
    assert "el 3/4" in cuerpo["pregunta"] and "la rampla" in cuerpo["pregunta"]
    # No se aplicó nada: ningún camión recibió la regla.
    assert all(not c["reglas"] for c in cuerpo["perfil"]["camiones"])


def test_edicion_con_un_solo_camion_tambien_pide_el_apodo(motor):
    perfil = {"margen_pct": 0.3, "horas_manejo_dia": 8,
              "camiones": [{"id": 1, "alias": "el 3/4", "ejes": 3, "es_principal": True, "reglas": []}],
              "reglas": []}
    r, _ = extraer(
        motor, {"reglas": [{"clave": "seguro_camion", "accion": "incluir", "monto": 300000}]},
        "seguro 300 mil al mes", perfil, editando=True,
    )
    assert r.json()["falta_camion"] is True


def test_sin_editar_no_reclama_el_apodo(motor):
    r, _ = extraer(
        motor, {"reglas": [{"clave": "seguro_camion", "accion": "incluir", "monto": 300000}]},
        "seguro 300 mil al mes", _perfil_dos_camiones(),
    )
    assert r.json()["falta_camion"] is False


def test_edicion_global_no_pide_apodo(motor):
    r, _ = extraer(
        motor, {"reglas": [{"clave": "viatico", "accion": "incluir", "monto": 60000}]},
        "el viático son 60 lucas", _perfil_dos_camiones(), editando=True,
    )
    assert r.json()["falta_camion"] is False


def test_edicion_con_apodo_aplica_al_camion(motor):
    r, _ = extraer(
        motor,
        {"camion_alias": "la rampla",
         "reglas": [{"clave": "seguro_camion", "accion": "incluir", "monto": 300000}]},
        'El camión "la rampla": seguro 300 mil al mes', _perfil_dos_camiones(), editando=True,
    )
    cuerpo = r.json()
    assert cuerpo["falta_camion"] is False
    rampla = next(c for c in cuerpo["perfil"]["camiones"] if c["alias"] == "la rampla")
    assert any(x["clave"] == "seguro_camion" and x["monto"] == 300000 for x in rampla["reglas"])


def test_sin_ejes_aparece_en_faltantes_y_en_pregunta(motor):
    r, _ = extraer(motor, {"margen_pct": 0.35}, "le saco un 35")
    cuerpo = r.json()
    assert "ejes" in cuerpo["faltantes"] and "margen_pct" not in cuerpo["faltantes"]
    assert cuerpo["pregunta"] == "¿Cuántos ejes tiene tu camión?"


def test_sin_ejes_ni_margen_pregunta_por_los_dos(motor):
    r, _ = extraer(motor, {}, "hola, tengo un camión")
    cuerpo = r.json()
    assert cuerpo["faltantes"][:2] == ["ejes", "margen_pct"]
    assert cuerpo["pregunta"] == "¿Cuántos ejes tiene y cuánto margen le sacas?"


def test_faltantes_incluye_rendimiento_vacio_y_reglas_activas_sin_monto(motor):
    r, _ = extraer(motor, {"ejes": 3, "margen_pct": 0.35, "horas_manejo_dia": 9}, "3 ejes, un 35, nueve horas")
    cuerpo = r.json()
    p = cuerpo["perfil"]
    assert camion(p)["rendimiento_vacio_km_l"] is None
    assert "rendimiento_vacio_km_l" in cuerpo["faltantes"]
    sin_monto = {x["clave"] for x in [*p["reglas"], *camion(p)["reglas"]] if x["activa_por_defecto"] and x["monto"] is None}
    assert sin_monto and {f"monto_{c}" for c in sin_monto} <= set(cuerpo["faltantes"])
    assert "monto_viatico" not in cuerpo["faltantes"]  # tiene típico
    assert "monto_alojamiento" not in cuerpo["faltantes"]  # inactiva por defecto
    assert cuerpo["pregunta"].startswith("¿Cuánto te sale")


def test_rendimiento_dictado_pisa_el_tipico(motor):
    r, _ = extraer(
        motor, {"rendimiento_cargado_km_l": 2.8, "rendimiento_vacio_km_l": 4}, "gasta 2,8 cargado y 4 vacío"
    )
    c = camion(r.json()["perfil"])
    assert (c["rendimiento_cargado_km_l"], c["rendimiento_vacio_km_l"]) == (2.8, 4)
    assert c["origenes"]["rendimiento_cargado_km_l"]["origen"] == "dictado"
    assert "rendimiento_vacio_km_l" not in r.json()["faltantes"]


def test_un_monto_que_el_modelo_inventa_se_descarta(motor):
    r, _ = extraer(
        motor,
        {"reglas": [
            {"clave": "lavado", "accion": "incluir", "monto": 99999, "tipo_calculo": "por_viaje", "nombre": "Lavado"},
            {"clave": "viatico", "accion": "incluir", "monto": 123456},
        ]},
        "cobro lavado y el viático lo subo",
    )
    p = r.json()["perfil"]
    assert regla(p, "lavado")["monto"] is None
    assert "monto_lavado" in r.json()["faltantes"]
    assert regla(p, "viatico")["monto"] == 50000 and regla(p, "viatico")["origen"] == "tipico"


@pytest.mark.parametrize(
    "texto, respuesta",
    [
        ("el viático son 60 lucas", {"reglas": [{"clave": "viatico", "accion": "incluir", "monto": 60000}]}),
        ("la mantención 850.000 pesos", {"reglas": [{"clave": "mantencion", "accion": "incluir", "monto": 850000}]}),
        ("seguro de medio palo", {"reglas": [{"clave": "seguro_camion", "accion": "incluir", "monto": 500000}]}),
    ],
)
def test_ningun_monto_fuera_del_texto_ni_de_tipicos(motor, texto, respuesta):
    r, _ = extraer(motor, respuesta, texto)
    p = r.json()["perfil"]
    for x in [*p["reglas"], *camion(p)["reglas"]]:
        if x["monto"] is not None:
            assert x["monto"] in MONTOS_TIPICOS or monto_esta_en_texto(x["monto"], texto), x


@pytest.mark.parametrize(
    "texto, monto, esperado",
    [
        ("50 lucas", 50000, True), ("cincuenta lucas", 50000, True), ("sesenta mil", 60000, True),
        ("doscientas cincuenta mil pesos", 250000, True), ("un palo", 1000000, True),
        ("medio palo", 500000, True), ("1,5 millones", 1500000, True), ("$50.000", 50000, True),
        ("un 5 por ciento", 0.05, True), ("treinta y cinco lucas", 35000, True),
        ("50 lucas", 5000, False), ("no cobro nada", 20000, False), ("tres ejes", 3000, False),
    ],
)
def test_lectura_de_montos_en_el_texto(texto, monto, esperado):
    assert monto_esta_en_texto(monto, texto) is esperado


def test_clave_nueva_se_normaliza_a_snake_case(motor):
    r, _ = extraer(
        motor,
        {"reglas": [{"clave": "Cuota del Camión", "accion": "incluir", "monto": 800000,
                     "tipo_calculo": "fijo_mes_prorrateado"}]},
        "pago 800 mil de cuota del camión al mes",
    )
    c = regla(r.json()["perfil"], "cuota_del_camion")
    assert c["monto"] == 800000 and c["nombre"] == "Cuota del camion"


def test_el_perfil_propuesto_se_puede_guardar_tras_confirmar(motor):
    app, _ = montar(motor, {"ejes": 3, "margen_pct": 0.35, "horas_manejo_dia": 9, "modelo": "Actros"})
    with TestClient(app) as c:
        propuesta = c.post("/perfil/extraer", json={"texto": "x"}).json()
        r = c.put("/perfil", json=propuesta["perfil"])
        assert r.status_code == 200
        assert camion(c.get("/perfil").json())["modelo"] == "Actros"


def test_respuesta_invalida_del_modelo_da_no_entendi(motor):
    r, _ = extraer(motor, "esto no es json", "hola")
    assert r.status_code == 422 and r.json()["codigo"] == "no_entendi"


def test_reglas_de_un_camion_nuevo_quedan_asociadas_al_camion(motor):
    r, _ = extraer(
        motor,
        {"camion_alias": "la rampla", "marca": "Volvo", "modelo": "FH", "ejes": 3, "margen_pct": 0.35,
         "reglas": [{"clave": "seguro_camion", "accion": "incluir", "monto": 300000, "tipo_calculo": "fijo_mes_prorrateado"}]},
        "la rampla, Volvo FH, 3 ejes, seguro 300 mil al mes",
    )
    p = r.json()["perfil"]
    # La precarga (vacía) se reutiliza como la rampla: sigue siendo un solo camión.
    assert len(p["camiones"]) == 1
    rampla = p["camiones"][0]
    assert rampla["alias"] == "la rampla"
    assert any(r["clave"] == "seguro_camion" and r["monto"] == 300000 for r in rampla["reglas"])
    # La regla no va a las globales.
    assert all(r["clave"] != "seguro_camion" for r in p["reglas"])
