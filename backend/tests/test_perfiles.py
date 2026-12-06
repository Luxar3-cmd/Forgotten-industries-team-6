"""El mismo cálculo con tres camioneros distintos: camión chico, mediano y grande.

Los perfiles salen de la llamada con el camionero (5 dic 2026): rendimiento entre 1,5 y 6 km/l,
peaje que sube con los ejes, viático desde el tercer día y margen entre 30 % y 40 %. Los montos
esperados están hechos a mano (cuenta en cada caso), no copiados de la salida del código.

Dos capas:
- `calcular` puro, con tres perfiles y tres rutas (corta, media con retorno y larga de varios días).
- La API, con ORS, CNE y Mistral simulados: el mismo pedido contra tres perfiles guardados.
"""
import copy
from types import SimpleNamespace

import pytest

from app.esquemas import TipoCalculo
from app.modulos.cotizador.calculo import EntradaCalculo, calcular, reglas_efectivas, redondear, subir_a_mil
from app.modulos.cotizador.esquemas import PeajeDetalle, PeajesBorrador, RutaBorrador, ViajeBorrador
from tests.test_cotizador_api import PEDIDO, PERFIL, api, lineas  # noqa: F401  (api es una fixture)

DIESEL = 1000  # un precio redondo para que la cuenta a mano sea legible


def regla(clave, tipo, monto, min_dias=None, nombre=None):
    return SimpleNamespace(clave=clave, nombre=nombre or clave.capitalize(), tipo_calculo=tipo, monto=monto,
                           min_dias=min_dias, activa_por_defecto=True, origen="tipico", fuente="prueba")


def peajes(monto):
    p = PeajeDetalle(id="X", nombre="X", km=1, monto=monto, fp=monto, punta=monto, origen="tabla")
    return PeajesBorrador(monto=monto, min=monto, max=monto, detalle=[p])


def calcula(*, km, horas, rend, rend_vacio=None, retorno=None, peaje, margen, horas_dia, reglas):
    """`retorno` es (km, horas) de la vuelta; sin él, el viaje es solo de ida."""
    ruta = RutaBorrador(distancia_km=km, duracion_h=horas, distancia_retorno_km=retorno[0] if retorno else None)
    return calcular(EntradaCalculo(
        viaje=ViajeBorrador(origen="A", destino="B", incluye_retorno=bool(retorno)),
        ruta=ruta, peajes=peajes(peaje), reglas=reglas_efectivas(reglas, {}, []),
        rend_cargado=rend, rend_vacio=rend_vacio, precio_diesel_clp=DIESEL, horas_manejo_dia=horas_dia,
        margen_perfil=margen, duracion_retorno_h=retorno[1] if retorno else 0.0,
    ))


# --------------------------------------------------------------------------- tres perfiles, tres rutas

def test_camion_chico_ruta_corta_de_un_dia():
    """6 km/l, margen 30 %, peaje de 2 ejes. Santiago - Papudo, 150 km en 2 h, solo ida."""
    b = calcula(km=150, horas=2, rend=6.0, peaje=12000, margen=0.30, horas_dia=9, reglas=[
        regla("viatico", TipoCalculo.por_dia, 50000, min_dias=3),
        regla("mantencion", TipoCalculo.por_km, 10),
    ])
    assert b.dias_viaje == 1 and b.noches == 0
    assert b.combustible.litros == 25.0 and b.combustible.monto == 25000      # 150 / 6 x 1.000
    assert {l.clave: l.monto for l in b.lineas} == {"mantencion": 1500}       # 150 x 10; sin viático
    assert b.costo_total == 25000 + 12000 + 1500 == 38500
    assert b.precio_cliente == 51000                                          # 38.500 x 1,30 = 50.050 -> 51.000
    assert b.ganancia_cotizada == 51000 - 38500 == 12500
    assert b.avisos == [] and b.faltantes == []


def test_camion_mediano_con_retorno_y_una_noche():
    """Actros 3,5 km/l cargado y 4,5 vacío, margen 35 %. Santiago - La Serena, 470 km en 6,5 h, ida y vuelta."""
    b = calcula(km=470, horas=6.5, rend=3.5, rend_vacio=4.5, retorno=(470, 6.5), peaje=36000,
                margen=0.35, horas_dia=8, reglas=[
                    regla("viatico", TipoCalculo.por_dia, 50000, min_dias=3),
                    regla("mantencion", TipoCalculo.por_km, 10),
                    regla("alojamiento", TipoCalculo.por_noche, 50000),
                ])
    assert (b.dias_viaje, b.noches) == (2, 1)                                 # 13 h / 8 h = 1,6 -> 2 días
    assert b.combustible.litros == 238.7                                      # 470/3,5 + 470/4,5
    assert b.combustible.monto == 238730                                      # 238,73 l x 1.000
    lin = {l.clave: l.monto for l in b.lineas}
    assert lin == {"mantencion": 9400, "alojamiento": 50000}                  # 940 km x 10; 1 noche; viático pide 3 días
    assert b.costo_total == 238730 + 36000 + 9400 + 50000 == 334130
    assert b.precio_cliente == 452000                                         # 334.130 x 1,35 = 451.075,5 -> 452.000
    assert b.ganancia_cotizada == 452000 - 334130 == 117870
    assert b.avisos == []                                                     # sí hay rendimiento en vacío


def test_camion_grande_ruta_larga_de_tres_dias_sin_rendimiento_en_vacio():
    """1,8 km/l, margen 40 %, peaje de más de 2 ejes. Santiago - Arica, 2.050 km en 27 h, solo ida."""
    b = calcula(km=2050, horas=27, rend=1.8, peaje=180000, margen=0.40, horas_dia=9, reglas=[
        regla("viatico", TipoCalculo.por_dia, 50000, min_dias=3),
        regla("mantencion", TipoCalculo.por_km, 15),
        regla("alojamiento", TipoCalculo.por_noche, 50000),
    ])
    assert (b.dias_viaje, b.noches) == (3, 2)                                 # 27 h / 9 h justas
    assert b.combustible.litros == 1138.9 and b.combustible.monto == 1138889  # 2.050 / 1,8
    lin = {l.clave: l.monto for l in b.lineas}
    assert lin == {"viatico": 150000, "mantencion": 30750, "alojamiento": 100000}
    assert b.costo_total == 1138889 + 180000 + 150000 + 30750 + 100000 == 1599639
    assert b.precio_cliente == 2240000                                        # 1.599.639 x 1,40 = 2.239.494,6 -> 2.240.000
    assert b.ganancia_cotizada == 640361


def test_camion_grande_con_retorno_sin_rendimiento_vacio_usa_el_cargado_y_avisa():
    b = calcula(km=500, horas=6, rend=2.0, retorno=(500, 6), peaje=0, margen=0.40, horas_dia=9, reglas=[])
    assert b.combustible.litros == 500.0                                      # 250 de ida + 250 de vuelta, mismo rendimiento
    assert any("vacío" in a for a in b.avisos)


# --------------------------------------------------------------------------- mismo viaje, tres camiones

@pytest.mark.parametrize("rend, litros, combustible", [
    (6.0, 50.0, 50000),        # camión chico: 300 / 6
    (3.5, 85.7, 85714),        # mediano: 300 / 3,5 = 85,714 l
    (1.8, 166.7, 166667),      # grande: 300 / 1,8 = 166,667 l
])
def test_mismo_viaje_el_combustible_sigue_al_rendimiento_de_cada_camion(rend, litros, combustible):
    b = calcula(km=300, horas=4, rend=rend, peaje=0, margen=0.35, horas_dia=8, reglas=[])
    assert (b.combustible.litros, b.combustible.monto) == (litros, combustible)


def test_mismo_viaje_gasta_mas_el_camion_que_rinde_menos_y_el_precio_lo_sigue():
    def total(rend, margen):
        return calcula(km=300, horas=4, rend=rend, peaje=10000, margen=margen, horas_dia=8, reglas=[])

    chico, mediano, grande = total(6.0, 0.30), total(3.5, 0.35), total(1.8, 0.40)
    assert chico.costo_total < mediano.costo_total < grande.costo_total
    assert chico.precio_cliente < mediano.precio_cliente < grande.precio_cliente
    for b, margen in ((chico, 0.30), (mediano, 0.35), (grande, 0.40)):
        assert b.precio_cliente == subir_a_mil(b.costo_total * (1 + margen))   # cada uno usa su propio margen


def test_cada_perfil_tiene_su_viatico_y_sus_dias_minimos():
    """Uno cobra viático desde el día 2, otro desde el 3 y el tercero no lo cobra."""
    viaje = dict(km=900, horas=17, rend=3.0, peaje=0, margen=0.35, horas_dia=8)   # 3 días
    desde_dos = calcula(**viaje, reglas=[regla("viatico", TipoCalculo.por_dia, 40000, min_dias=2)])
    desde_tres = calcula(**viaje, reglas=[regla("viatico", TipoCalculo.por_dia, 60000, min_dias=3)])
    sin_viatico = calcula(**viaje, reglas=[])
    assert [l.monto for l in desde_dos.lineas] == [120000]
    assert [l.monto for l in desde_tres.lineas] == [180000]
    assert sin_viatico.lineas == []


# --------------------------------------------------------------------------- la API con tres perfiles guardados

def _perfil(nombre, ejes, rend, rend_vacio, margen, mantencion, horas_dia=9):
    p = copy.deepcopy(PERFIL)
    p["nombre"] = nombre
    p["margen_pct"] = margen
    p["horas_manejo_dia"] = horas_dia
    p["camiones"][0]["ejes"] = ejes
    p["camiones"][0]["rendimiento_cargado_km_l"] = rend
    p["camiones"][0]["rendimiento_vacio_km_l"] = rend_vacio
    next(r for r in p["camiones"][0]["reglas"] if r["clave"] == "mantencion")["monto"] = mantencion
    return p


CHICO = _perfil("Pedro", ejes=2, rend=6.0, rend_vacio=7.0, margen=0.30, mantencion=8)
MEDIANO = _perfil("Juan", ejes=2, rend=3.5, rend_vacio=4.5, margen=0.35, mantencion=10)
GRANDE = _perfil("Lucas", ejes=3, rend=1.8, rend_vacio=None, margen=0.40, mantencion=15)


def cotiza_con(api, perfil, **extra):
    assert api.c.put("/perfil", json=perfil).status_code == 200
    return api.borrador(**extra)


@pytest.mark.parametrize("perfil", [CHICO, MEDIANO, GRANDE], ids=["chico", "mediano", "grande"])
def test_api_cada_perfil_cotiza_con_sus_propios_numeros(api, perfil):
    b = cotiza_con(api, perfil)
    km, rend = b["ruta"]["distancia_km"], perfil["camiones"][0]["rendimiento_cargado_km_l"]
    mantencion = next(r for r in perfil["camiones"][0]["reglas"] if r["clave"] == "mantencion")["monto"]
    assert b["combustible"]["monto"] == redondear(km / rend * b["combustible"]["precio_diesel_clp"])
    assert lineas(b)["mantencion"]["monto"] == redondear(km * mantencion)
    assert b["margen_pct"] == perfil["margen_pct"]
    assert b["costo_total"] == b["combustible"]["monto"] + b["peajes"]["monto"] + sum(l["monto"] for l in b["lineas"])
    assert b["precio_cliente"] == subir_a_mil(b["costo_total"] * (1 + perfil["margen_pct"]))
    assert b["ganancia_cotizada"] == b["precio_cliente"] - b["costo_total"]


def test_api_el_mismo_pedido_cuesta_mas_con_el_camion_que_rinde_menos(api):
    chico, mediano, grande = (cotiza_con(api, p) for p in (CHICO, MEDIANO, GRANDE))
    assert chico["ruta"]["distancia_km"] == mediano["ruta"]["distancia_km"] == grande["ruta"]["distancia_km"]
    assert chico["combustible"]["litros"] < mediano["combustible"]["litros"] < grande["combustible"]["litros"]
    assert chico["costo_total"] < mediano["costo_total"] < grande["costo_total"]
    assert chico["precio_cliente"] < mediano["precio_cliente"] < grande["precio_cliente"]


def test_api_mas_de_dos_ejes_paga_mas_peaje_que_dos_ejes(api):
    de_dos, de_tres = cotiza_con(api, MEDIANO), cotiza_con(api, GRANDE)
    assert de_dos["peajes"]["detalle"] and len(de_dos["peajes"]["detalle"]) == len(de_tres["peajes"]["detalle"])
    assert de_tres["peajes"]["monto"] > de_dos["peajes"]["monto"]


def test_api_perfil_sin_rendimiento_vacio_avisa_solo_si_hay_retorno(api):
    ida = cotiza_con(api, GRANDE)
    assert not any("vacío" in a for a in ida["avisos"])
    ida_y_vuelta = api.borrador(incluye_retorno=True)
    assert any("vacío" in a for a in ida_y_vuelta["avisos"])
    con_vacio = cotiza_con(api, MEDIANO, incluye_retorno=True)
    assert not any("vacío" in a for a in con_vacio["avisos"])


def test_api_cambiar_de_perfil_no_arrastra_las_reglas_del_anterior(api):
    sin_mantencion = copy.deepcopy(CHICO)
    sin_mantencion["camiones"][0]["reglas"] = [r for r in sin_mantencion["camiones"][0]["reglas"] if r["clave"] != "mantencion"]
    assert "mantencion" not in lineas(cotiza_con(api, sin_mantencion))
    assert "mantencion" in lineas(cotiza_con(api, GRANDE))


def test_api_los_dias_dictados_activan_el_viatico_de_cada_perfil(api):
    chico = cotiza_con(api, CHICO, dias_viaje=3)
    grande = cotiza_con(api, GRANDE, dias_viaje=3)
    assert lineas(chico)["viatico"]["monto"] == lineas(grande)["viatico"]["monto"] == 150000
    caro = copy.deepcopy(GRANDE)
    caro["reglas"] = [dict(r, monto=70000) if r["clave"] == "viatico" else r for r in caro["reglas"]]
    assert lineas(cotiza_con(api, caro, dias_viaje=3))["viatico"]["monto"] == 210000
