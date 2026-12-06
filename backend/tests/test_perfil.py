"""GET /perfil y PUT /perfil."""
import copy

import pytest
from sqlmodel import Session, select

from app.esquemas import EstadoViaje
from app.modelos import Camion, ReglaCosto, Viaje
from app.modulos.perfil.esquemas import Perfil

PREGUNTA = "Cuéntame de tu camión: marca, modelo, cuántos ejes y cuánto margen le sacas."

PERFIL = {
    "nombre": "Juan",
    "margen_pct": 0.35,
    "horas_manejo_dia": 9,
    "camion": {
        "marca": "Mercedes-Benz", "modelo": "Actros", "anio": 2018, "ejes": 3,
        "rendimiento_cargado_km_l": 3.5, "rendimiento_vacio_km_l": None,
        "peso_bruto_t": None, "altura_m": None,
        "origenes": {"rendimiento_cargado_km_l": {"origen": "tipico", "fuente": "Llamada con camionero"}},
    },
    "reglas": [
        {"clave": "viatico", "nombre": "Viático", "tipo_calculo": "por_dia", "monto": 50000,
         "min_dias": 3, "activa_por_defecto": True, "origen": "tipico", "fuente": "Llamada con camionero, 5 dic 2026"},
        {"clave": "alojamiento", "nombre": "Alojamiento", "tipo_calculo": "por_noche", "monto": None,
         "activa_por_defecto": False, "origen": "tipico", "fuente": "sin fuente"},
    ],
}


def perfil(**cambios):
    p = copy.deepcopy(PERFIL)
    for k, v in cambios.items():
        p[k] = v
    return p


def sin_ids(p: dict) -> dict:
    p = copy.deepcopy(p)
    p["camion"].pop("id", None)
    for r in p["reglas"]:
        r.pop("id", None)
    return p


def test_get_sin_perfil_da_404_con_pregunta(cliente_api):
    r = cliente_api.get("/perfil")
    assert r.status_code == 404
    assert r.json()["pregunta"] == PREGUNTA
    assert r.json()["codigo"] == "no_existe"


def test_put_y_get_devuelven_lo_mismo(cliente_api):
    r = cliente_api.put("/perfil", json=PERFIL)
    assert r.status_code == 200
    g = cliente_api.get("/perfil")
    assert g.status_code == 200
    assert g.json() == r.json()
    guardado = g.json()
    assert guardado["camion"]["id"] is not None
    assert all(x["id"] is not None for x in guardado["reglas"])
    resto = sin_ids(guardado)
    resto.pop("cotizaciones_gratis_restantes"), resto.pop("suscrito")
    esperado = sin_ids(Perfil.model_validate(PERFIL).model_dump(mode="json"))
    esperado.pop("cotizaciones_gratis_restantes"), esperado.pop("suscrito")
    assert resto == esperado


def test_montos_enteros_salen_como_enteros(cliente_api):
    cuerpo = cliente_api.put("/perfil", json=PERFIL).text
    assert '"monto":50000,' in cuerpo.replace(" ", "")


def test_put_dos_veces_actualiza_sin_duplicar(cliente_api, motor):
    cliente_api.put("/perfil", json=PERFIL)
    cliente_api.put("/perfil", json=perfil(nombre="Juan Pérez"))
    g = cliente_api.get("/perfil").json()
    assert g["nombre"] == "Juan Pérez"
    with Session(motor) as s:
        assert len(s.exec(select(Camion)).all()) == 1


def test_put_reemplaza_las_reglas(cliente_api):
    primero = cliente_api.put("/perfil", json=PERFIL).json()
    id_viatico = next(r["id"] for r in primero["reglas"] if r["clave"] == "viatico")
    nuevo = perfil(reglas=[
        {"clave": "viatico", "nombre": "Viático", "tipo_calculo": "por_dia", "monto": 60000,
         "min_dias": 3, "origen": "dictado"},
        {"clave": "lavado", "nombre": "Lavado", "tipo_calculo": "por_viaje", "monto": 20000, "origen": "dictado"},
    ])
    r = cliente_api.put("/perfil", json=nuevo).json()
    assert [x["clave"] for x in r["reglas"]] == ["viatico", "lavado"]  # alojamiento se borró
    assert r["reglas"][0]["id"] == id_viatico  # se actualizó, no se recreó
    assert r["reglas"][0]["monto"] == 60000 and r["reglas"][0]["origen"] == "dictado"


def test_el_origen_del_cliente_es_el_que_vale(cliente_api):
    p = perfil()
    p["reglas"][0]["monto"] = 60000  # cambió un valor típico y lo marca dictado
    p["reglas"][0]["origen"] = "dictado"
    p["camion"]["origenes"]["rendimiento_cargado_km_l"] = {"origen": "dictado", "fuente": None}
    g = cliente_api.put("/perfil", json=p).json()
    assert g["reglas"][0]["origen"] == "dictado"
    assert g["camion"]["origenes"]["rendimiento_cargado_km_l"]["origen"] == "dictado"


@pytest.mark.parametrize(
    "cambio, texto",
    [
        (lambda p: p["camion"].update(ejes=1), "2 ejes"),
        (lambda p: p["camion"].update(ejes=None), "2 ejes"),
        (lambda p: p.update(margen_pct=-0.1), "margen"),
        (lambda p: p.update(margen_pct=3), "margen"),
        (lambda p: p.update(margen_pct=None), "margen"),
        (lambda p: p.update(horas_manejo_dia=0.5), "horas"),
        (lambda p: p.update(horas_manejo_dia=25), "horas"),
        (lambda p: p["reglas"][0].update(monto=-1), "negativo"),
        (lambda p: p["reglas"][0].update(tipo_calculo="pct_subtotal", monto=1.5), "entre 0 y 1"),
        (lambda p: p["reglas"][0].update(tipo_calculo="pct_subtotal", monto=-0.1), "negativo"),
        (lambda p: p["reglas"].append(dict(p["reglas"][0])), "repetida"),
    ],
)
def test_validaciones_dan_422_en_la_voz_de_la_marca(cliente_api, cambio, texto):
    p = perfil()
    cambio(p)
    r = cliente_api.put("/perfil", json=p)
    assert r.status_code == 422
    cuerpo = r.json()
    assert texto in cuerpo["detalle"]
    assert cuerpo["codigo"] == "datos_invalidos"
    for prohibida in ("error", "por favor", "!"):
        assert prohibida not in cuerpo["detalle"].lower()
    assert cliente_api.get("/perfil").status_code == 404  # no guardó nada


def test_limites_validos(cliente_api):
    p = perfil(margen_pct=0, horas_manejo_dia=24)
    p["camion"]["ejes"] = 2
    p["reglas"][0].update(tipo_calculo="pct_subtotal", monto=1)
    assert cliente_api.put("/perfil", json=p).status_code == 200


def test_las_reglas_de_un_viaje_sobreviven_al_put(cliente_api, motor):
    guardado = cliente_api.put("/perfil", json=PERFIL).json()
    with Session(motor) as s:
        viaje = Viaje(camionero_id=1, camion_id=guardado["camion"]["id"])
        s.add(viaje)
        s.commit()
        s.add(ReglaCosto(viaje_id=viaje.id, clave="lavado", nombre="Lavado", tipo_calculo="por_viaje",
                         monto=20000, origen="dictado"))
        s.commit()
    cliente_api.put("/perfil", json=perfil(reglas=[]))
    with Session(motor) as s:
        reglas = s.exec(select(ReglaCosto)).all()
    assert [(r.clave, r.viaje_id is not None, r.camionero_id) for r in reglas] == [("lavado", True, None)]
    assert cliente_api.get("/perfil").json()["reglas"] == []


def test_cotizaciones_gratis_restantes_cuenta_viajes_no_borrador(cliente_api, motor):
    guardado = cliente_api.put("/perfil", json=PERFIL).json()
    assert guardado["cotizaciones_gratis_restantes"] == 3
    with Session(motor) as s:
        for estado in (EstadoViaje.borrador, EstadoViaje.aceptado, EstadoViaje.terminado):
            s.add(Viaje(camionero_id=1, camion_id=guardado["camion"]["id"], estado=estado))
        s.commit()
    assert cliente_api.get("/perfil").json()["cotizaciones_gratis_restantes"] == 1


def test_cotizaciones_gratis_restantes_no_baja_de_cero(cliente_api, motor):
    guardado = cliente_api.put("/perfil", json=PERFIL).json()
    with Session(motor) as s:
        for _ in range(5):
            s.add(Viaje(camionero_id=1, camion_id=guardado["camion"]["id"], estado=EstadoViaje.aceptado))
        s.commit()
    assert cliente_api.get("/perfil").json()["cotizaciones_gratis_restantes"] == 0


def test_cotizaciones_gratis_restantes_se_ignora_en_el_put(cliente_api):
    r = cliente_api.put("/perfil", json=perfil(cotizaciones_gratis_restantes=99))
    assert r.json()["cotizaciones_gratis_restantes"] == 3
