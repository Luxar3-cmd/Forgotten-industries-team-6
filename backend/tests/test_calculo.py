"""calculo.py con casos hechos a mano: nada de red, nada de base de datos."""
from types import SimpleNamespace

import pytest

from app.esquemas import Origen, TipoCalculo
from app.modulos.cotizador import calculo
from app.modulos.cotizador.calculo import EntradaCalculo, calcular, reglas_efectivas
from app.modulos.cotizador.esquemas import PeajeDetalle, PeajesBorrador, RutaBorrador, ViajeBorrador


def regla(clave, tipo, monto, min_dias=None, activa=True, nombre=None):
    return SimpleNamespace(clave=clave, nombre=nombre or clave.capitalize(), tipo_calculo=tipo, monto=monto,
                           min_dias=min_dias, activa_por_defecto=activa, origen="tipico", fuente="prueba")


VIATICO = regla("viatico", TipoCalculo.por_dia, 50000, min_dias=3, nombre="Viático")
MANTENCION = regla("mantencion", TipoCalculo.por_km, 10, nombre="Mantención")


def peajes(monto=0, minimo=None):
    if not monto:
        return PeajesBorrador()
    p = PeajeDetalle(id="X", nombre="X", km=1, monto=monto, fp=minimo or monto, punta=monto, origen="tabla")
    return PeajesBorrador(monto=monto, min=minimo or monto, max=monto, detalle=[p])


def entrada(**kw):
    base = dict(
        viaje=ViajeBorrador(origen="Santiago", destino="Papudo"),
        ruta=RutaBorrador(distancia_km=150.0, duracion_h=2.0),
        peajes=peajes(),
        reglas=reglas_efectivas([VIATICO, MANTENCION], {}, []),
        rend_cargado=3.0, rend_vacio=None, precio_diesel_clp=1000,
        horas_manejo_dia=8, margen_perfil=0.35,
    )
    base.update(kw)
    return EntradaCalculo(**base)


def por_clave(b):
    return {l.clave: l for l in b.lineas}


def test_viaje_de_un_dia_no_lleva_viatico():
    b = calcular(entrada())
    assert b.dias_viaje == 1 and b.noches == 0 and b.dias_origen == "calculado"
    assert set(por_clave(b)) == {"mantencion"}            # el viático pide 3 días
    assert b.combustible.monto == 50000 and b.combustible.litros == 50.0
    assert por_clave(b)["mantencion"].monto == 1500
    assert por_clave(b)["mantencion"].formula == "150 km × $10/km"
    assert b.costo_total == 51500
    # 51.500 x 1,35 = 69.525 -> sube a los mil
    assert b.precio_cliente == 70000 and b.precio_origen == "calculado" and b.margen_pct == 0.35
    assert b.ganancia_cotizada == 70000 - 51500


def test_viaje_de_cuatro_dias_lleva_viatico():
    b = calcular(entrada(dias_viaje=4))
    assert (b.dias_viaje, b.noches, b.dias_origen) == (4, 3, "dictado")
    v = por_clave(b)["viatico"]
    assert v.monto == 200000 and v.formula == "4 días × $50.000/día" and v.origen == Origen.tipico
    assert b.costo_total == 50000 + 1500 + 200000


def test_dias_se_calculan_con_las_horas_de_manejo():
    b = calcular(entrada(ruta=RutaBorrador(distancia_km=900, duracion_h=17.0)))  # 17 h / 8 h al día
    assert (b.dias_viaje, b.noches) == (3, 2)
    assert "viatico" in por_clave(b)
    exacto = calcular(entrada(ruta=RutaBorrador(distancia_km=100, duracion_h=8.0)))
    assert exacto.dias_viaje == 1  # 8 h justas caben en un día


def test_regla_desactivada_en_el_viaje():
    reglas = reglas_efectivas([VIATICO, MANTENCION], {"viatico": {"activa": False}}, [])
    b = calcular(entrada(reglas=reglas, dias_viaje=4))
    assert "viatico" not in por_clave(b)
    # activar una regla apagada y cambiarle el monto, solo para este viaje
    apagada = regla("alojamiento", TipoCalculo.por_noche, 30000, activa=False, nombre="Alojamiento")
    reglas = reglas_efectivas([apagada], {"alojamiento": {"activa": True, "monto": 40000}}, [])
    b = calcular(entrada(reglas=reglas, dias_viaje=3))
    assert por_clave(b)["alojamiento"].monto == 80000
    assert por_clave(b)["alojamiento"].origen == Origen.dictado
    assert por_clave(b)["alojamiento"].formula == "2 noches × $40.000/noche"


def test_regla_propia_del_viaje():
    chofer = regla("chofer_extra", TipoCalculo.por_viaje, 60000, nombre="Chofer extra")
    b = calcular(entrada(reglas=reglas_efectivas([MANTENCION], {}, [chofer])))
    assert por_clave(b)["chofer_extra"].monto == 60000


def test_regla_porcentual_va_al_final_sobre_el_subtotal():
    seguro = regla("seguro_pct", TipoCalculo.pct_subtotal, 0.05, nombre="Imprevistos")
    b = calcular(entrada(reglas=reglas_efectivas([seguro, MANTENCION], {}, []), peajes=peajes(10000)))
    assert [l.clave for l in b.lineas] == ["mantencion", "seguro_pct"]  # el % siempre al final
    # base = combustible 50.000 + peajes 10.000 + mantención 1.500
    assert por_clave(b)["seguro_pct"].monto == 3075
    assert por_clave(b)["seguro_pct"].formula == "5 % de $61.500"
    assert b.costo_total == 61500 + 3075


def test_monto_nulo_suma_cero_y_avisa():
    soap = regla("soap", TipoCalculo.fijo_anual_prorrateado, None, nombre="SOAP")
    b = calcular(entrada(reglas=reglas_efectivas([soap], {}, [])))
    assert por_clave(b)["soap"].monto == 0
    assert "Falta el monto de soap: no lo sumé." in b.avisos


def test_fijos_prorrateados():
    permiso = regla("permiso", TipoCalculo.fijo_anual_prorrateado, 365000)
    mensual = regla("leasing", TipoCalculo.fijo_mes_prorrateado, 300000)
    b = calcular(entrada(reglas=reglas_efectivas([permiso, mensual], {}, []), dias_viaje=2))
    assert por_clave(b)["permiso"].monto == 2000 and por_clave(b)["leasing"].monto == 20000


def test_precio_dictado_manda_e_informa_el_margen_implicito():
    b = calcular(entrada(precio_fijado_clp=100000))
    assert (b.precio_cliente, b.precio_origen) == (100000, "dictado")
    assert b.margen_pct == pytest.approx((100000 - 51500) / 51500, abs=1e-4)
    assert b.ganancia_cotizada == 48500
    assert not any("pierdes" in a for a in b.avisos)


def test_precio_dictado_bajo_el_costo_avisa_la_perdida():
    b = calcular(entrada(precio_fijado_clp=40000))
    assert b.ganancia_cotizada == -11500
    assert "Con ese precio pierdes $11.500." in b.avisos


def test_margen_del_viaje_y_recargo_del_cliente():
    b = calcular(entrada(margen_viaje=0.5, viaje=ViajeBorrador(recargo_cliente_pct=0.10)))
    # 51.500 x 1,5 x 1,1 = 84.975 -> 85.000
    assert b.precio_cliente == 85000 and b.margen_pct == 0.5


def test_no_se_usa_la_regla_vieja_de_combustible_por_tres():
    b = calcular(entrada(reglas=[]))
    assert b.precio_cliente != b.combustible.monto * 3


def test_retorno_con_rendimiento_en_vacio():
    b = calcular(entrada(viaje=ViajeBorrador(incluye_retorno=True),
                         ruta=RutaBorrador(distancia_km=150.0, duracion_h=2.0, distancia_retorno_km=140.0),
                         duracion_retorno_h=2.0, rend_vacio=4.0))
    assert b.combustible.litros == pytest.approx(150 / 3 + 140 / 4)   # 85 L
    assert b.combustible.monto == 85000
    assert por_clave(b)["mantencion"].monto == 2900                   # (150 + 140) km x $10
    assert not any("vacío" in a for a in b.avisos)


def test_retorno_sin_rendimiento_en_vacio_usa_el_cargado_y_avisa():
    b = calcular(entrada(viaje=ViajeBorrador(incluye_retorno=True),
                         ruta=RutaBorrador(distancia_km=150.0, duracion_h=2.0, distancia_retorno_km=140.0),
                         duracion_retorno_h=2.0))
    assert b.combustible.litros == pytest.approx(290 / 3, abs=0.1)
    assert any("vacío" in a for a in b.avisos)


def test_retorno_suma_horas_para_los_dias():
    ida_y_vuelta = calcular(entrada(viaje=ViajeBorrador(incluye_retorno=True), duracion_retorno_h=7.0,
                                    ruta=RutaBorrador(distancia_km=400, duracion_h=7.0, distancia_retorno_km=400)))
    assert ida_y_vuelta.dias_viaje == 2
    solo_ida = calcular(entrada(duracion_retorno_h=7.0, ruta=RutaBorrador(distancia_km=400, duracion_h=7.0)))
    assert solo_ida.dias_viaje == 1 and solo_ida.ruta.distancia_retorno_km is None


def test_sin_rendimiento_cargado_queda_en_faltantes():
    b = calcular(entrada(rend_cargado=None))
    assert b.faltantes == ["rendimiento_cargado_km_l"] and b.pregunta and b.combustible.monto == 0


def test_peajes_estimados_avisan_y_suman_la_punta():
    detalle = [PeajeDetalle(id="OSM-1", nombre="Peaje X", km=5, monto=3450, fp=3450, punta=3450, origen="estimado"),
               PeajeDetalle(id="OSM-2", nombre="Peaje Y", km=9, monto=3450, fp=3450, punta=3450, origen="estimado")]
    b = calcular(entrada(peajes=PeajesBorrador(monto=6900, min=6900, max=6900, detalle=detalle)))
    assert "2 peajes sin tarifa: los estimé con el promedio." in b.avisos
    assert b.peajes.monto == 6900


def test_formato_chileno():
    assert calculo.num(328.6) == "328,6" and calculo.num(1234.0) == "1.234" and calculo.clp(1234567) == "$1.234.567"
    assert calculo.subir_a_mil(69525) == 70000 and calculo.subir_a_mil(70000) == 70000
