import json

from sqlalchemy import inspect
from sqlmodel import Session

from app.config import Config
from app.errores import TEXTO_NO_ENTENDI, no_entendi
from app.esquemas import Origen, TipoCalculo
from app.modelos import Camion, Camionero, Cotizacion, Imprevisto, ReglaCosto, Viaje
from app.tipicos import POR_INVESTIGAR, cargar_tipicos


def test_se_crean_todas_las_tablas(motor):
    tablas = set(inspect(motor).get_table_names())
    assert {"camionero", "camion", "reglacosto", "viaje", "cotizacion", "imprevisto"} <= tablas


def test_guarda_y_lee_columnas_json(motor):
    with Session(motor) as s:
        c = Camionero(nombre="Don Pedro", margen_pct=0.35, horas_manejo_dia=8)
        s.add(c)
        s.commit()
        cam = Camion(camionero_id=c.id, marca="Mercedes-Benz", modelo="Actros", ejes=3, es_principal=True,
                     origenes={"ejes": {"origen": "dictado", "fuente": None}})
        s.add(cam)
        s.commit()
        v = Viaje(camionero_id=c.id, camion_id=cam.id, origen="Santiago", paradas=["Quintero"], destino="Papudo",
                  ajustes_reglas={"viatico": {"activa": False}})
        s.add(v)
        s.add(ReglaCosto(camionero_id=c.id, clave="viatico", nombre="Viático", tipo_calculo=TipoCalculo.por_dia,
                         monto=50000, min_dias=3, origen="dictado"))
        s.commit()
        s.add(Cotizacion(viaje_id=v.id, distancia_km=250, duracion_h=3.5, precio_diesel_clp=1250, litros=71.4,
                         combustible=89000, peajes=9000, peajes_min=7000, peajes_max=9000, dias_viaje=1, noches=0,
                         costo_total=98000, margen_pct_aplicado=0.35, precio_cliente=132000, ganancia_cotizada=34000,
                         lineas=[{"clave": "x"}], avisos=["Falta el monto de SOAP"]))
        s.add(Imprevisto(viaje_id=v.id, tipo="espera", descripcion="Dos horas en el puerto", monto_clp=20000))
        s.commit()
        s.refresh(v)
        assert v.estado == "borrador"
        assert v.paradas == ["Quintero"]
        assert v.ajustes_reglas == {"viatico": {"activa": False}}
        assert v.requisitos_cliente == [] and v.peajes_manual == {} and v.conversacion == []
        assert s.get(Camion, cam.id).origenes["ejes"]["origen"] == "dictado"


def test_tipicos_carga_y_respeta_la_regla_de_las_fuentes():
    t = cargar_tipicos()
    claves = [r.clave for r in t.reglas]
    assert len(claves) == len(set(claves))
    assert {"viatico", "mantencion", "permiso_circulacion", "revision_tecnica", "soap", "seguro_camion",
            "neumaticos", "alojamiento"} == set(claves)

    viatico = t.regla("viatico")
    assert (viatico.tipo_calculo, viatico.monto, viatico.min_dias) == (TipoCalculo.por_dia, 50000, 3)
    assert t.regla("permiso_circulacion").monto == 300000
    # punto medio de 400.000 a 800.000 repartido en 60.000 km
    assert t.regla("mantencion").monto == (400000 + 800000) / 2 / 60000

    # Lo que no tiene respaldo en las notas va sin monto y con fuente que lo dice.
    for clave in ("revision_tecnica", "soap", "seguro_camion", "neumaticos", "alojamiento"):
        r = t.regla(clave)
        assert r.monto is None
        assert POR_INVESTIGAR in r.fuente or r.fuente == "sin fuente" or r.fuente == "Prensa 2023"
    assert all(r.origen == Origen.tipico for r in t.reglas)

    rend = t.camion["rendimiento_cargado_km_l"]
    assert rend.valor == 3.5 and rend.rango == (1.5, 6)


def test_salud(cliente_api):
    r = cliente_api.get("/salud")
    assert r.status_code == 200 and r.json() == {"estado": "ok"}


def test_cors_abierto(cliente_api):
    r = cliente_api.get("/salud", headers={"Origin": "http://localhost:5173"})
    assert r.headers["access-control-allow-origin"] == "*"


def test_error_404_tiene_la_forma_unica(cliente_api):
    r = cliente_api.get("/no-existe")
    assert r.status_code == 404
    assert set(r.json()) == {"detalle", "pregunta", "codigo"}
    assert r.json()["codigo"] == "no_existe"


def test_los_errores_del_negocio_usan_la_voz_de_la_marca():
    e = no_entendi()
    assert (e.status, e.detalle, e.codigo) == (422, TEXTO_NO_ENTENDI, "no_entendi")
    for prohibida in ("error", "por favor", "!"):
        assert prohibida not in e.detalle.lower()


def test_config_lee_env_y_trata_vacio_como_no_definido(tmp_path, monkeypatch):
    for n in ("MISTRAL_API_KEY", "ORS_API_KEY", "COTIZACIONES_GRATIS", "MISTRAL_MODELO_EXTRACCION",
              "DIESEL_PRECIO_RESPALDO_CLP", "MISTRAL_MODELO_TRANSCRIPCION"):
        monkeypatch.delenv(n, raising=False)
    env = tmp_path / ".env"
    env.write_text("ORS_API_KEY=abc\nMISTRAL_API_KEY=\nCOTIZACIONES_GRATIS=5\nDIESEL_PRECIO_RESPALDO_CLP=1.300 # ejemplo\n")
    c = Config.cargar(extra_env=[env])
    assert c.ors_api_key == "abc" and c.mistral_api_key is None
    assert c.cotizaciones_gratis == 5
    assert c.mistral_modelo_transcripcion == "voxtral-mini-transcribe-3-0"
    assert c.mistral_modelo_extraccion == "mistral-small-2603"
    assert Config.cargar(extra_env=[tmp_path / "no.env"]).cotizaciones_gratis == 3
