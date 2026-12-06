"""El cotizador eligiendo camión: dos camiones del mismo camionero con reglas distintas."""
import copy

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.config import Config
from app.main import crear_app
from app.modelos import Camion, Viaje
from tests.fakes import CNEFalso, ORSFalso, OSMFalso, llm_falso
from tests.test_cotizador_api import PEDIDO, PERFIL, api  # noqa: F401  (api es una fixture)


def perfil_dos_camiones():
    p = copy.deepcopy(PERFIL)
    p["camiones"][0]["alias"] = "el 3/4"
    p["camiones"][0]["reglas"][0]["monto"] = 10
    rampla = copy.deepcopy(p["camiones"][0])
    rampla.update({"alias": "la rampla", "marca": "Volvo", "modelo": "FH", "ejes": 3,
                   "rendimiento_cargado_km_l": 2.6, "rendimiento_vacio_km_l": None, "es_principal": False})
    rampla["reglas"] = [dict(rampla["reglas"][0], monto=30)]
    p["camiones"].append(rampla)
    return p


def test_dos_camiones_con_reglas_distintas_dan_precios_distintos(api):
    assert api.c.put("/perfil", json=perfil_dos_camiones()).status_code == 200
    con_3_4 = api.borrador(camion_alias="el 3/4")
    con_rampla = api.borrador(camion_alias="la rampla")
    assert con_3_4["costo_total"] != con_rampla["costo_total"]
    assert con_3_4["precio_cliente"] != con_rampla["precio_cliente"]
    # El camión elegido queda guardado en el viaje.
    with Session(api.app.state.motor) as s:
        viajes = s.exec(select(Viaje).order_by(Viaje.id)).all()
    assert len(viajes) == 2
    with Session(api.app.state.motor) as s:
        camiones = s.exec(select(Camion).order_by(Camion.id)).all()
    ids = {c.alias: c.id for c in camiones}
    assert viajes[0].camion_id == ids["el 3/4"]
    assert viajes[1].camion_id == ids["la rampla"]


def test_un_solo_camion_no_pregunta(api):
    # Un solo camión: no se pregunta con cuál y no se exige alias.
    b = api.borrador()
    assert b["id"] is not None


def test_alias_sin_match_pregunta_con_cual(api):
    assert api.c.put("/perfil", json=perfil_dos_camiones()).status_code == 200
    api.dicta({**PEDIDO, "camion_alias": "el camion de Juan"})
    r = api.post("/borradores", json={"texto": "dictado"})
    assert r.status_code == 422
    assert r.json()["codigo"] == "camion_ambiguo"
    assert "el 3/4" in r.json()["pregunta"] and "la rampla" in r.json()["pregunta"]


def test_correccion_cambia_el_camion_y_recalcula(api):
    assert api.c.put("/perfil", json=perfil_dos_camiones()).status_code == 200
    b = api.borrador(camion_alias="el 3/4")
    viaje_id = b["id"]
    r = api.corrige(viaje_id, {"op": "set_camion", "alias": "la rampla"})
    assert r.status_code == 200
    despues = r.json()["borrador"]
    with Session(api.app.state.motor) as s:
        viaje = s.get(Viaje, viaje_id)
        camiones = s.exec(select(Camion).order_by(Camion.id)).all()
    ids = {c.alias: c.id for c in camiones}
    assert viaje.camion_id == ids["la rampla"]
    assert despues["costo_total"] != b["costo_total"]
