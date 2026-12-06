"""Endpoints del cotizador con ORS, CNE, OSM y Mistral simulados."""
import logging

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.config import Config
from app.esquemas import EstadoViaje
from app.main import crear_app
from app.modelos import Cotizacion, Imprevisto, ReglaCosto, Viaje
from app.modulos.cotizador import peajes
from tests.fakes import CNEFalso, ORSFalso, OSMFalso, Prohibido, llm_falso

PERFIL = {
    "nombre": "Juan", "margen_pct": 0.35, "horas_manejo_dia": 9,
    "camiones": [{"alias": "el 3/4", "marca": "Mercedes-Benz", "modelo": "Actros", "anio": 2018, "ejes": 2,
                  "rendimiento_cargado_km_l": 3.5, "rendimiento_vacio_km_l": 4.5, "peso_bruto_t": None,
                  "altura_m": None, "es_principal": True, "origenes": {},
                  "reglas": [
                      {"clave": "mantencion", "nombre": "Mantención", "tipo_calculo": "por_km", "monto": 10,
                       "activa_por_defecto": True, "origen": "tipico", "fuente": "Llamada con camionero"},
                  ]}],
    "reglas": [
        {"clave": "viatico", "nombre": "Viático", "tipo_calculo": "por_dia", "monto": 50000, "min_dias": 3,
         "activa_por_defecto": True, "origen": "tipico", "fuente": "Llamada con camionero"},
        {"clave": "alojamiento", "nombre": "Alojamiento", "tipo_calculo": "por_noche", "monto": None,
         "activa_por_defecto": False, "origen": "tipico", "fuente": "sin fuente"},
    ],
}

PEDIDO = {"origen": "Santiago", "paradas": ["Quintero"], "destino": "Papudo", "fecha": "2026-12-08",
          "carga_descripcion": "materiales de construcción", "peso_t": 18, "cliente": "Constructora X",
          "requisitos_cliente": ["carga frágil"]}


class Api:
    def __init__(self, cliente: TestClient, app):
        self.c, self.app = cliente, app
        self.ors, self.cne, self.osm = app.state.cliente_ors, app.state.cliente_cne, app.state.fuente_osm

    def dicta(self, *respuestas):
        self.app.state.cliente_llm = llm_falso(*respuestas)
        return self.app.state.cliente_llm

    def post(self, ruta, **kw):
        return self.c.post(ruta, **kw)

    def borrador(self, pedido=None, **extra):
        self.dicta({**(pedido or PEDIDO), **extra})
        r = self.post("/borradores", json={"texto": "dictado"})
        assert r.status_code == 201, r.text
        return r.json()

    def corrige(self, viaje_id, *operaciones):
        self.dicta({"operaciones": list(operaciones)})
        return self.post(f"/borradores/{viaje_id}/corregir", json={"texto": "corrección"})

    def sesion(self):
        return Session(self.app.state.motor)


@pytest.fixture
def api(motor):
    app = crear_app(Config(cotizaciones_gratis=3), motor=motor)
    app.state.cliente_ors, app.state.cliente_cne, app.state.fuente_osm = ORSFalso(), CNEFalso(), OSMFalso()
    app.state.cliente_llm = llm_falso({})
    with TestClient(app) as c:
        assert c.put("/perfil", json=PERFIL).status_code == 200
        yield Api(c, app)


def lineas(b):
    return {l["clave"]: l for l in b["lineas"]}


# --------------------------------------------------------------------------- POST /borradores

def test_dictado_completo_arma_el_borrador(api, caplog):
    caplog.set_level(logging.INFO, logger="fletazo.cotizador")
    b = api.borrador(ajustes_reglas=[{"clave": "viatico", "activa": False}], dias_viaje=4)
    assert b["id"] == 1 and b["estado"] == "borrador"
    assert b["viaje"]["origen"] == "Santiago" and b["viaje"]["paradas"] == ["Quintero"]
    assert b["viaje"]["destino"] == "Papudo" and b["viaje"]["cliente"] == "Constructora X"
    assert b["viaje"]["peso_t"] == 18 and b["viaje"]["fecha"] == "2026-12-08"
    assert "viatico" not in lineas(b)              # «este no lleva viático»
    assert b["dias_viaje"] == 4 and b["dias_origen"] == "dictado"
    assert api.ors.rutas == [["Santiago", "Quintero", "Papudo"]]  # ida con la parada, sin retorno
    assert b["ruta"]["distancia_km"] == pytest.approx(80.1, abs=0.1) and b["ruta"]["distancia_retorno_km"] is None
    assert b["ruta"]["link_navegacion"].startswith("https://www.google.com/maps/dir/?api=1")
    assert "waypoints=Quintero" in b["ruta"]["link_navegacion"]
    assert b["ruta"]["geojson"]["geometry"]["type"] == "LineString"
    assert b["combustible"]["origen"] == "en_vivo" and b["combustible"]["precio_diesel_clp"] > 1000
    assert "CNE" in b["combustible"]["fuente"]
    assert b["peajes"]["min"] <= b["peajes"]["monto"] == b["peajes"]["max"]
    assert {p["sentido"] for p in b["peajes"]["detalle"]} == {"ida"}
    assert [p["km"] for p in b["peajes"]["detalle"]] == sorted(p["km"] for p in b["peajes"]["detalle"])
    assert b["costo_total"] == b["combustible"]["monto"] + b["peajes"]["monto"] + sum(l["monto"] for l in b["lineas"])
    assert b["precio_cliente"] % 1000 == 0 and b["precio_origen"] == "calculado"
    assert b["ganancia_cotizada"] == b["precio_cliente"] - b["costo_total"]
    assert any("peajes sin tarifa" in a for a in b["avisos"])
    assert any("peso ni el alto" in a for a in b["avisos"])   # el camión no trae peso ni altura
    assert "Estoy" not in " ".join(b["avisos"])
    assert any("cotización del viaje 1" in m and "ruta" in m for m in caplog.messages)  # tiempos por etapa
    with api.sesion() as s:
        viaje = s.get(Viaje, 1)
        assert viaje.ajustes_reglas == {"viatico": {"activa": False}} and viaje.conversacion[0]["texto"] == "dictado"


def test_el_prompt_lleva_las_claves_la_jerga_y_las_fechas(api):
    llm = api.dicta(PEDIDO)
    api.post("/borradores", json={"texto": "Me piden un flete a Santiago, el martes"})
    sistema = llm.llamadas[0][0]["content"]
    assert "viatico" in sistema and "mantencion" in sistema and "alojamiento" in sistema and "lucas" in sistema and "No inventes" in sistema
    usuario = llm.llamadas[0][1]["content"]
    assert "proximo_dia_de_la_semana" in usuario and '"martes"' in usuario


def test_sin_perfil_responde_409_con_pregunta(motor):
    app = crear_app(Config(), motor=motor)
    with TestClient(app) as c:
        r = c.post("/borradores", json={"texto": "Santiago a Papudo"})
    assert r.status_code == 409
    assert r.json()["pregunta"] == "Antes cuéntame de tu camión y cuánto margen le sacas."


def test_sin_destino_responde_422_y_no_crea_el_viaje(api):
    api.dicta({"origen": "Santiago"})
    r = api.post("/borradores", json={"texto": "Santiago"})
    assert r.status_code == 422 and r.json()["pregunta"] == "Dime origen, paradas y fecha."
    assert "id" not in r.json()
    with api.sesion() as s:
        assert s.exec(select(Viaje)).all() == []
    assert api.ors.rutas == []


def test_lugar_no_encontrado_deja_el_viaje_guardado(api):
    api.ors.desconocidos = {"papudo"}
    api.dicta(PEDIDO)
    r = api.post("/borradores", json={"texto": "x"})
    assert r.status_code == 422 and r.json()["id"] == 1
    assert r.json()["pregunta"] == "No encontré Papudo. ¿En qué comuna queda?"
    with api.sesion() as s:
        assert s.get(Viaje, 1).destino == "Papudo" and s.exec(select(Cotizacion)).all() == []
    # la respuesta entra por /corregir y ya cotiza
    api.ors.desconocidos = set()
    r = api.corrige(1, {"op": "set_viaje", "campo": "destino", "valor": "Papudo, Valparaíso"})
    assert r.status_code == 200 and r.json()["borrador"]["viaje"]["destino"] == "Papudo, Valparaíso"
    assert r.json()["borrador"]["precio_cliente"] > 0


def test_precio_dictado_queda_como_dictado(api):
    b = api.borrador(precio_fijado_clp=900000)
    assert b["precio_cliente"] == 900000 and b["precio_origen"] == "dictado"
    assert b["margen_pct"] > 1  # margen implícito


def test_precio_bajo_el_costo_avisa(api):
    b = api.borrador(precio_fijado_clp=1000)
    assert any(a.startswith("Con ese precio pierdes $") for a in b["avisos"]) and b["ganancia_cotizada"] < 0


def test_con_retorno_se_pide_la_ruta_de_vuelta_y_sus_peajes(api):
    b = api.borrador(incluye_retorno=True)
    assert api.ors.rutas == [["Santiago", "Quintero", "Papudo"], ["Papudo", "Santiago"]]
    assert b["ruta"]["distancia_retorno_km"] is not None
    assert {p["sentido"] for p in b["peajes"]["detalle"]} == {"ida", "retorno"}


def test_bajan_peajes_estimados_con_el_promedio_troncal(api):
    b = api.borrador()
    estimados = [p for p in b["peajes"]["detalle"] if p["origen"] == "estimado"]
    tabla = peajes.cargar_tarifas()
    troncal = round(peajes.promedio_troncal(tabla, "camion_2_ejes")[1])
    urbano = round(peajes.promedio_por_tipo(tabla, "camion_2_ejes", "urbano")[1])
    assert estimados and all(p["id"].startswith("OSM-") for p in estimados)
    # un pórtico de autopista urbana («P10 Ruta 5 Norte - Pedro Fontova») se estima con los urbanos; el resto, con los troncales
    assert all(p["monto"] == (urbano if peajes.CODIGO_URBANO.match(p["nombre"]) else troncal) for p in estimados)
    assert any(p["monto"] == urbano for p in estimados) and any(p["monto"] == troncal for p in estimados)


def test_estacion_dictada_se_usa_o_se_avisa(api):
    b = api.borrador(estacion_carga="cargo en la Copec de Colina")
    assert b["combustible"]["origen"] == "dictado" and b["combustible"]["precio_diesel_clp"] == 1249
    b2 = api.borrador(estacion_carga="cargo en la Shell de Arica")
    assert b2["combustible"]["origen"] == "en_vivo"
    assert "No encontré esa estación en la ruta; usé el precio de la zona." in b2["avisos"]


def test_cne_caida_usa_el_respaldo_o_falla(api):
    def caido(refrescar=False):
        raise __import__("app.errores", fromlist=["x"]).servicio_no_disponible("x")
    api.cne.estaciones = caido
    r = (api.dicta(PEDIDO), api.post("/borradores", json={"texto": "x"}))[1]
    assert r.status_code == 502 and r.json()["codigo"] == "diesel_sin_precio" and r.json()["id"] == 1
    api.app.state.config = Config(diesel_precio_respaldo_clp=1300)
    b = api.borrador()
    assert b["combustible"]["origen"] == "estimado" and b["combustible"]["precio_diesel_clp"] == 1300
    assert any("1.300" in a for a in b["avisos"])


# --------------------------------------------------------------------------- POST /borradores/{id}/corregir

def test_son_tres_dias_activa_el_viatico_sin_llamar_a_ors(api):
    b = api.borrador()
    assert "viatico" not in lineas(b)
    rutas, osm = len(api.ors.rutas), api.osm.llamadas
    r = api.corrige(1, {"op": "set_dias", "dias": 3})
    assert r.status_code == 200
    j = r.json()
    assert lineas(j["borrador"])["viatico"]["monto"] == 150000
    assert lineas(j["borrador"])["viatico"]["formula"] == "3 días × $50.000/día"
    assert {"concepto": "Viático", "antes": 0, "despues": 150000} in j["cambios"]
    assert {"concepto": "Días de viaje", "antes": 1, "despues": 3} in j["cambios"]
    assert j["efecto_total"]["antes"] == b["precio_cliente"]
    assert j["efecto_total"]["diferencia"] == j["efecto_total"]["despues"] - j["efecto_total"]["antes"] > 0
    assert j["aclaracion"] is None
    assert len(api.ors.rutas) == rutas and api.osm.llamadas == osm  # reutilizó ruta y peajes


def test_le_cobro_900_lucas(api):
    api.borrador()
    j = api.corrige(1, {"op": "set_precio", "monto": 900000}).json()
    assert j["borrador"]["precio_cliente"] == 900000 and j["borrador"]["precio_origen"] == "dictado"
    assert j["efecto_total"]["despues"] == 900000
    j = api.corrige(1, {"op": "quitar_precio"}).json()
    assert j["borrador"]["precio_origen"] == "calculado" and j["borrador"]["precio_cliente"] < 900000


def test_de_ahora_en_adelante_cambia_el_perfil(api):
    api.borrador()
    api.corrige(1, {"op": "ajustar_regla", "clave": "viatico", "monto": 60000, "alcance": "perfil"})
    perfil = api.c.get("/perfil").json()
    assert next(r for r in perfil["reglas"] if r["clave"] == "viatico")["monto"] == 60000
    # y vale para el próximo viaje
    b = api.borrador(dias_viaje=3)
    assert lineas(b)["viatico"]["monto"] == 180000


def test_ajuste_del_viaje_no_toca_el_perfil(api):
    api.borrador(dias_viaje=3)
    j = api.corrige(1, {"op": "ajustar_regla", "clave": "viatico", "monto": 70000, "alcance": "viaje"}).json()
    assert lineas(j["borrador"])["viatico"]["monto"] == 210000 and lineas(j["borrador"])["viatico"]["origen"] == "dictado"
    assert next(r for r in api.c.get("/perfil").json()["reglas"] if r["clave"] == "viatico")["monto"] == 50000


def test_sube_50_pide_aclarar_y_no_aplica_nada(api):
    antes = api.borrador()
    j = api.corrige(1, {"op": "aclarar", "pregunta": "¿Se lo subo al precio o a una regla?",
                        "opciones": ["Al precio", "A una regla"]}, {"op": "set_dias", "dias": 5}).json()
    assert j["aclaracion"] == {"pregunta": "¿Se lo subo al precio o a una regla?", "opciones": ["Al precio", "A una regla"]}
    assert j["borrador"] == antes and j["cambios"] == [] and j["efecto_total"]["diferencia"] == 0
    with api.sesion() as s:
        assert s.get(Viaje, 1).dias_viaje is None


def test_cambio_de_destino_recalcula_la_ruta(api):
    api.borrador()
    rutas = len(api.ors.rutas)
    j = api.corrige(1, {"op": "set_viaje", "campo": "destino", "valor": "Valparaíso"}).json()
    assert len(api.ors.rutas) == rutas + 1 and api.ors.rutas[-1] == ["Santiago", "Quintero", "Valparaíso"]
    assert {"concepto": "Destino", "antes": "Papudo", "despues": "Valparaíso"} in j["cambios"]


def test_pasar_a_ida_y_vuelta_pide_la_ruta_de_retorno(api):
    api.borrador()
    j = api.corrige(1, {"op": "set_viaje", "campo": "incluye_retorno", "valor": True}).json()
    assert api.ors.rutas[-1] == ["Papudo", "Santiago"] and j["borrador"]["ruta"]["distancia_retorno_km"]


def test_requisitos_se_agregan_y_se_quitan(api):
    api.borrador()
    j = api.corrige(1, {"op": "set_viaje", "campo": "requisitos_cliente", "agregar": ["con grúa"],
                        "quitar": ["carga frágil"]}).json()
    assert j["borrador"]["viaje"]["requisitos_cliente"] == ["con grúa"]


def test_dictar_un_peaje_manda_sobre_la_tabla(api):
    b = api.borrador()
    primero = b["peajes"]["detalle"][0]
    j = api.corrige(1, {"op": "set_peaje", "id": primero["id"], "monto": 9000}).json()
    nuevo = next(p for p in j["borrador"]["peajes"]["detalle"] if p["id"] == primero["id"])
    assert nuevo["monto"] == 9000 and nuevo["origen"] == "dictado"
    assert j["borrador"]["peajes"]["monto"] == b["peajes"]["monto"] - primero["monto"] + 9000
    r = api.corrige(1, {"op": "set_peaje", "id": "NO-EXISTE", "monto": 1})
    assert r.status_code == 422


def test_regla_nueva_solo_para_este_viaje(api):
    api.borrador()
    j = api.corrige(1, {"op": "agregar_regla_viaje", "clave": "grua", "nombre": "Grúa",
                        "tipo_calculo": "por_viaje", "monto": 120000}).json()
    assert lineas(j["borrador"])["grua"]["monto"] == 120000
    assert "grua" not in {r["clave"] for r in api.c.get("/perfil").json()["reglas"]}


def test_estacion_dictada_en_una_correccion(api):
    api.borrador()
    j = api.corrige(1, {"op": "set_estacion_carga", "texto": "la Copec de Colina"}).json()
    assert j["borrador"]["combustible"]["origen"] == "dictado"
    assert any(c["concepto"] == "Precio del diésel" for c in j["cambios"])


def test_corregir_un_viaje_aceptado_da_409(api):
    api.borrador()
    assert api.post("/borradores/1/aceptar").status_code == 200
    r = api.corrige(1, {"op": "set_dias", "dias": 2})
    assert r.status_code == 409 and r.json()["detalle"] == "Este viaje ya está cerrado."
    assert api.post("/borradores/99/corregir", json={"texto": "x"}).status_code == 404


def test_la_correccion_queda_en_la_conversacion(api):
    api.borrador()
    api.corrige(1, {"op": "set_dias", "dias": 3})
    with api.sesion() as s:
        c = s.get(Viaje, 1).conversacion
    assert len(c) == 2 and c[1]["texto"] == "corrección" and c[1]["operaciones"][0] == {"op": "set_dias", "dias": 3}


# --------------------------------------------------------------------------- aceptar

def test_aceptar_arma_el_mensaje_sin_montos_internos(api):
    b = api.borrador(hora_salida="07:30", incluye_retorno=True)
    r = api.post("/borradores/1/aceptar")
    assert r.status_code == 200
    j = r.json()
    m = j["mensaje_cliente"]
    assert j["estado"] == "aceptado" and j["link_navegacion"] == b["ruta"]["link_navegacion"]
    assert m.startswith("Hola Constructora X,") and "Santiago → Quintero → Papudo" in m
    assert "martes 8 de diciembre" in m and "materiales de construcción" in m and "carga frágil" in m
    assert f"${b['precio_cliente']:,}".replace(",", ".") in m
    for l in b["lineas"]:
        assert f"${l['monto']:,}".replace(",", ".") not in m or l["monto"] == b["precio_cliente"]
    assert f"${b['costo_total']:,}".replace(",", ".") not in m
    assert "IVA" not in m and "combustible" not in m.lower()
    assert j["cotizaciones_gratis_restantes"] == 2


def test_aceptar_dos_veces_da_409(api):
    api.borrador()
    api.post("/borradores/1/aceptar")
    assert api.post("/borradores/1/aceptar").status_code == 409


def test_la_cuarta_aceptacion_sin_suscripcion_da_402(api):
    for i in range(3):
        api.borrador()
        assert api.post(f"/borradores/{i + 1}/aceptar").status_code == 200
    api.borrador()
    r = api.post("/borradores/4/aceptar")
    assert r.status_code == 402
    assert r.json()["detalle"] == "Se acabaron tus 3 cotizaciones gratis. El plan cuesta $35.000 al mes."
    with api.sesion() as s:
        assert s.get(Viaje, 4).estado == EstadoViaje.borrador


def test_las_correcciones_no_cuentan_como_cotizacion_gratis(api):
    api.borrador()
    for _ in range(5):
        api.corrige(1, {"op": "set_dias", "dias": 2})
    assert api.post("/borradores/1/aceptar").json()["cotizaciones_gratis_restantes"] == 2


def test_suscrito_no_tiene_limite(api):
    perfil = api.c.get("/perfil").json()
    with api.sesion() as s:
        from app.modelos import Camionero
        c = s.get(Camionero, 1)
        c.suscrito = True
        s.add(c)
        s.commit()
    for i in range(5):
        api.borrador()
        assert api.post(f"/borradores/{i + 1}/aceptar").status_code == 200


def test_aceptar_con_faltantes_da_422_con_pregunta(api):
    with api.sesion() as s:
        from app.modelos import Camion
        c = s.exec(select(Camion)).first()
        c.rendimiento_cargado_km_l = None
        s.add(c)
        s.commit()
    b = api.borrador()
    assert b["faltantes"] == ["rendimiento_cargado_km_l"]
    r = api.post("/borradores/1/aceptar")
    assert r.status_code == 422 and r.json()["pregunta"]


# --------------------------------------------------------------------------- respuesta del cliente

def test_respuesta_del_cliente(api):
    api.borrador()
    api.borrador()
    assert api.post("/viajes/1/respuesta-cliente", json={"acepto": True}).status_code == 409  # borrador
    api.post("/borradores/1/aceptar")
    api.post("/borradores/2/aceptar")
    assert api.post("/viajes/1/respuesta-cliente", json={"acepto": True}).json() == {"estado": "cliente_acepto"}
    assert api.post("/viajes/2/respuesta-cliente", json={"acepto": False}).json() == {"estado": "cliente_rechazo"}
    assert api.post("/viajes/1/respuesta-cliente", json={"acepto": False}).status_code == 409
    assert api.post("/viajes/99/respuesta-cliente", json={"acepto": True}).status_code == 404


# --------------------------------------------------------------------------- post viaje

def en_marcha(api, **extra):
    b = api.borrador(**extra)
    api.post(f"/borradores/{b['id']}/aceptar")
    api.post(f"/viajes/{b['id']}/respuesta-cliente", json={"acepto": True})
    return b


def test_post_viaje_descuenta_los_imprevistos_de_la_ganancia(api):
    b = en_marcha(api)
    api.dicta({"imprevistos": [{"tipo": "pinchazo", "descripcion": "neumático", "monto_clp": 80000},
                               {"tipo": "chofer_extra", "descripcion": "chofer por un día", "monto_clp": 60000}]})
    r = api.post("/viajes/1/post-viaje", json={"texto": "Se me pinchó un neumático, 80 lucas, y un chofer 60"})
    assert r.status_code == 200
    j = r.json()
    assert len(j["imprevistos"]) == 2 and j["ganancia_cotizada"] == b["ganancia_cotizada"]
    assert j["ganancia_real"] == b["ganancia_cotizada"] - 140000
    conceptos = [f["concepto"] for f in j["filas"]]
    assert conceptos[:2] == ["Combustible", "Peajes"] and "Mantención" in conceptos   # una fila por línea cotizada
    assert all(f["real"] == f["cotizado"] and f["diferencia"] == 0 for f in j["filas"][: len(b["lineas"]) + 2])
    assert j["filas"][-1] == {"concepto": "chofer por un día", "cotizado": 0, "real": 60000, "diferencia": 60000}
    with api.sesion() as s:
        assert s.get(Viaje, 1).estado == EstadoViaje.terminado
        assert len(s.exec(select(Imprevisto)).all()) == 2


def test_las_filas_salen_de_las_condiciones_de_cada_viaje(api):
    en_marcha(api, dias_viaje=3)  # con viático
    api.dicta({"imprevistos": []})
    con = [f["concepto"] for f in api.post("/viajes/1/post-viaje", json={"texto": "todo bien"}).json()["filas"]]
    en_marcha(api, ajustes_reglas=[{"clave": "viatico", "activa": False}], dias_viaje=3)
    api.dicta({"imprevistos": []})
    sin = [f["concepto"] for f in api.post("/viajes/2/post-viaje", json={"texto": "todo bien"}).json()["filas"]]
    assert "Viático" in con and "Viático" not in sin


def test_todo_bien_termina_sin_imprevistos(api):
    b = en_marcha(api)
    api.dicta({"imprevistos": []})
    j = api.post("/viajes/1/post-viaje", json={"texto": "todo bien"}).json()
    assert j["imprevistos"] == [] and j["ganancia_real"] == b["ganancia_cotizada"]
    with api.sesion() as s:
        assert s.get(Viaje, 1).estado == EstadoViaje.terminado


def test_imprevisto_sin_monto_pregunta_y_no_guarda(api):
    en_marcha(api)
    api.dicta({"imprevistos": [{"tipo": "pinchazo", "descripcion": "neumático", "monto_clp": 80000},
                               {"tipo": "pinchazo", "descripcion": "otro neumático"}]})
    r = api.post("/viajes/1/post-viaje", json={"texto": "se pinchó"})
    assert r.status_code == 422 and r.json()["pregunta"] == "¿Cuánto te costó el pinchazo?"
    with api.sesion() as s:
        assert s.exec(select(Imprevisto)).all() == [] and s.get(Viaje, 1).estado == EstadoViaje.cliente_acepto


def test_un_segundo_post_viaje_suma_imprevistos(api):
    b = en_marcha(api)
    api.dicta({"imprevistos": [{"tipo": "multa", "descripcion": "multa", "monto_clp": 50000}]})
    api.post("/viajes/1/post-viaje", json={"texto": "una multa de 50"})
    api.dicta({"imprevistos": [{"tipo": "reparacion", "descripcion": "frenos", "monto_clp": 30000}]})
    j = api.post("/viajes/1/post-viaje", json={"texto": "y frenos 30"}).json()
    assert len(j["imprevistos"]) == 2 and j["ganancia_real"] == b["ganancia_cotizada"] - 80000


def test_post_viaje_desde_otros_estados_da_409(api):
    api.borrador()
    api.dicta({"imprevistos": []})
    assert api.post("/viajes/1/post-viaje", json={"texto": "x"}).status_code == 409  # borrador
    api.post("/borradores/1/aceptar")
    api.post("/viajes/1/respuesta-cliente", json={"acepto": False})
    assert api.post("/viajes/1/post-viaje", json={"texto": "x"}).status_code == 409  # cliente_rechazo
    assert api.post("/viajes/99/post-viaje", json={"texto": "x"}).status_code == 404


# --------------------------------------------------------------------------- GET /viajes

def prohibir_externos(api):
    api.app.state.cliente_ors = Prohibido()
    api.app.state.cliente_cne = Prohibido()
    api.app.state.fuente_osm = Prohibido()
    api.app.state.cliente_llm = Prohibido()


def test_lista_ordenada_por_actualizado_y_filtrada(api):
    for _ in range(3):
        api.borrador()
    api.post("/borradores/1/aceptar")
    api.post("/viajes/1/respuesta-cliente", json={"acepto": True})
    api.dicta({"imprevistos": [{"tipo": "multa", "descripcion": "multa", "monto_clp": 10000}]})
    api.post("/viajes/1/post-viaje", json={"texto": "multa"})
    api.post("/borradores/2/aceptar")          # lo último que se tocó

    todos = api.c.get("/viajes").json()
    assert [v["id"] for v in todos] == [2, 1, 3]
    assert [v["estado"] for v in todos] == ["aceptado", "terminado", "borrador"]
    uno = todos[1]
    assert set(uno) == {"id", "origen", "destino", "fecha", "estado", "precio_cliente", "ganancia_cotizada", "ganancia_real"}
    assert uno["origen"] == "Santiago" and uno["destino"] == "Papudo" and uno["fecha"] == "2026-12-08"
    assert uno["ganancia_real"] == uno["ganancia_cotizada"] - 10000
    assert todos[0]["ganancia_real"] is None

    assert [v["id"] for v in api.c.get("/viajes", params={"estado": "aceptado,terminado"}).json()] == [2, 1]
    assert [v["id"] for v in api.c.get("/viajes", params={"estado": "borrador"}).json()] == [3]
    assert api.c.get("/viajes", params={"estado": "inventado"}).status_code == 422
    assert api.c.get("/viajes", params={"estado": "cliente_rechazo"}).json() == []


def test_ver_un_viaje_lee_lo_guardado_sin_llamar_a_nadie(api):
    original = api.borrador()
    api.borrador()
    en_curso = en_marcha(api)
    api.dicta({"imprevistos": [{"tipo": "multa", "descripcion": "multa", "monto_clp": 10000}]})
    api.post("/viajes/3/post-viaje", json={"texto": "multa"})
    prohibir_externos(api)                       # ORS, CNE, OSM y Mistral fallan si se les llama

    j = api.c.get("/viajes/1").json()
    assert j["vista"] == "borrador"
    assert {k: v for k, v in j.items() if k != "vista"} == original   # idéntico al borrador que se entregó

    d = api.c.get("/viajes/3").json()
    assert d["vista"] == "dashboard" and d["ganancia_real"] == en_curso["ganancia_cotizada"] - 10000
    assert set(d) == {"vista", "filas", "imprevistos", "ganancia_cotizada", "ganancia_real", "viaje", "ruta"}
    assert d["viaje"]["destino"] == "Papudo" and d["ruta"]["geojson"]["geometry"]["type"] == "LineString"
    assert api.c.get("/viajes").status_code == 200
    assert api.c.get("/viajes/99").status_code == 404


def test_un_viaje_aceptado_se_ve_como_borrador_con_su_estado(api):
    api.borrador()
    api.post("/borradores/1/aceptar")
    j = api.c.get("/viajes/1").json()
    assert j["vista"] == "borrador" and j["estado"] == "aceptado"


def test_un_viaje_que_no_pudo_cotizarse_se_abre_sin_cotizacion(api):
    api.ors.desconocidos = {"papudo"}
    api.dicta(PEDIDO)
    api.post("/borradores", json={"texto": "x"})
    j = api.c.get("/viajes/1").json()
    assert j["vista"] == "borrador" and j["viaje"]["destino"] == "Papudo" and j["precio_cliente"] == 0
