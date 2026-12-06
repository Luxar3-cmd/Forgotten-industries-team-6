"""Cálculo puro de la cotización, sin I/O.

Reciben datos y devuelven el `Borrador`. Todos los montos los calcula este módulo: el modelo de
lenguaje nunca los inventa. Orden del cálculo:

1. km cargados (ida con paradas) y km en vacío (ruta de retorno, si hay retorno).
2. combustible = km_cargado / rend_cargado x precio + km_vacio / rend_vacio x precio.
3. peajes = suma en punta de ida y retorno (ya resueltos por `peajes.resolver_peajes`).
4. días = los dictados o max(1, ceil(horas totales / horas de manejo al día)); noches = días - 1.
5. reglas efectivas (perfil + ajustes del viaje + reglas propias del viaje), las de `pct_subtotal` al final.
6. costo_total = combustible + peajes + líneas.
7. precio = el dictado o costo x (1 + margen) x (1 + recargo del cliente), redondeado hacia arriba a los mil.
8. ganancia_cotizada = precio - costo_total.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from ...esquemas import EstadoViaje, LineaCotizacion, Origen, TipoCalculo
from .esquemas import (
    Borrador,
    CombustibleBorrador,
    PeajesBorrador,
    RutaBorrador,
    ViajeBorrador,
)

PREGUNTA_REND = "¿Cuántos kilómetros por litro hace tu camión cargado?"


# --------------------------------------------------------------------------- formato

def _miles(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def clp(monto: float) -> str:
    """$1.234 (sin decimales)."""
    return f"${_miles(redondear(monto))}"


def num(valor: float, decimales: int = 1) -> str:
    """328,6 (coma decimal, punto de miles; sin decimales de más)."""
    texto = f"{valor:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return texto.rstrip("0").rstrip(",") if "," in texto else texto


def redondear(x: float) -> int:
    """Al entero más cercano, con .5 hacia arriba (round() de Python redondea .5 al par)."""
    return int(math.floor(x + 0.5))


def subir_a_mil(x: float) -> int:
    return int(math.ceil(round(x, 6) / 1000) * 1000)


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


# --------------------------------------------------------------------------- entradas

@dataclass
class ReglaEfectiva:
    clave: str
    nombre: str
    tipo_calculo: TipoCalculo
    monto: float | None
    min_dias: int | None
    activa: bool
    origen: str
    fuente: str | None = None


def reglas_efectivas(perfil: list[Any], ajustes: dict[str, dict] | None, propias: list[Any]) -> list[ReglaEfectiva]:
    """Reglas del perfil con los ajustes del viaje encima, más las reglas propias del viaje.

    `perfil` y `propias` traen `clave, nombre, tipo_calculo, monto, min_dias, activa_por_defecto, origen, fuente`.
    `ajustes` es {clave: {"activa"?: bool, "monto"?: número}}. Una regla propia con la misma clave
    que una del perfil la reemplaza. No filtra por días: eso lo hace `calcular`.
    """
    ajustes = ajustes or {}
    por_clave: dict[str, ReglaEfectiva] = {}
    for r in [*perfil, *propias]:
        por_clave[r.clave] = ReglaEfectiva(
            clave=r.clave, nombre=r.nombre, tipo_calculo=TipoCalculo(r.tipo_calculo), monto=r.monto,
            min_dias=r.min_dias, activa=bool(r.activa_por_defecto), origen=str(getattr(r.origen, "value", r.origen)),
            fuente=r.fuente,
        )
    for clave, aj in ajustes.items():
        regla = por_clave.get(clave)
        if regla is None:
            continue
        if aj.get("activa") is not None:
            regla.activa = bool(aj["activa"])
        if aj.get("monto") is not None:
            regla.monto, regla.origen, regla.fuente = aj["monto"], "dictado", "Dictado por el camionero para este viaje"
    return list(por_clave.values())


@dataclass
class EntradaCalculo:
    viaje: ViajeBorrador
    ruta: RutaBorrador
    peajes: PeajesBorrador
    reglas: list[ReglaEfectiva]
    rend_cargado: float | None
    rend_vacio: float | None
    precio_diesel_clp: int | None
    horas_manejo_dia: float
    margen_perfil: float
    duracion_retorno_h: float = 0.0
    diesel_origen: Origen = Origen.en_vivo
    diesel_fuente: str | None = None
    margen_viaje: float | None = None
    dias_viaje: int | None = None
    precio_fijado_clp: int | None = None
    avisos: list[str] = field(default_factory=list)  # los de ruta y diésel, que se arman antes
    id: int | None = None
    estado: EstadoViaje = EstadoViaje.borrador


# --------------------------------------------------------------------------- cálculo

def _linea(r: ReglaEfectiva, dias: int, noches: int, km_total: float) -> tuple[int, str]:
    m = r.monto or 0
    t = r.tipo_calculo
    if t == TipoCalculo.por_km:
        return redondear(m * km_total), f"{num(km_total)} km × {clp(m)}/km"
    if t == TipoCalculo.por_dia:
        return redondear(m * dias), f"{_plural(dias, 'día', 'días')} × {clp(m)}/día"
    if t == TipoCalculo.por_noche:
        return redondear(m * noches), f"{_plural(noches, 'noche', 'noches')} × {clp(m)}/noche"
    if t == TipoCalculo.por_viaje:
        return redondear(m), f"{clp(m)} por viaje"
    if t == TipoCalculo.fijo_mes_prorrateado:
        return redondear(m * dias / 30), f"{clp(m)} al mes × {_plural(dias, 'día', 'días')} / 30"
    if t == TipoCalculo.fijo_anual_prorrateado:
        return redondear(m * dias / 365), f"{clp(m)} al año × {_plural(dias, 'día', 'días')} / 365"
    raise ValueError(f"tipo de cálculo no soportado aquí: {t}")


def calcular(e: EntradaCalculo) -> Borrador:
    avisos = list(e.avisos)
    faltantes: list[str] = []
    pregunta: str | None = None

    # 1 y 2. Kilómetros y combustible.
    km_cargado = e.ruta.distancia_km
    km_vacio = (e.ruta.distancia_retorno_km or 0.0) if e.viaje.incluye_retorno else 0.0
    precio_litro = e.precio_diesel_clp or 0
    litros = 0.0
    if e.rend_cargado:
        litros = km_cargado / e.rend_cargado
        if km_vacio:
            rend_vacio = e.rend_vacio
            if not rend_vacio:
                rend_vacio = e.rend_cargado
                avisos.append("No sé cuánto rinde tu camión vacío: usé el rendimiento cargado para el retorno.")
            litros += km_vacio / rend_vacio
    else:
        faltantes.append("rendimiento_cargado_km_l")
        pregunta = PREGUNTA_REND
        avisos.append("Falta el rendimiento del camión: no pude calcular el combustible.")
    if not e.precio_diesel_clp:
        faltantes.append("precio_diesel")
    combustible = redondear(litros * precio_litro)

    # 3. Peajes (ya resueltos: tarifa, estimación o monto dictado).
    peajes = e.peajes
    estimados = sum(1 for p in peajes.detalle if p.origen == "estimado")
    if estimados:
        avisos.append(
            f"{_plural(estimados, 'peaje sin tarifa', 'peajes sin tarifa')}: "
            f"{'lo estimé' if estimados == 1 else 'los estimé'} con el promedio."
        )

    # 4. Días y noches.
    horas_totales = e.ruta.duracion_h + (e.duracion_retorno_h if e.viaje.incluye_retorno else 0.0)
    if e.dias_viaje:
        dias, dias_origen = e.dias_viaje, "dictado"
    else:
        dias = max(1, math.ceil(round(horas_totales / e.horas_manejo_dia, 6))) if e.horas_manejo_dia else 1
        dias_origen = "calculado"
    noches = dias - 1

    # 5. Reglas: activas y con los días mínimos cumplidos; las de porcentaje van al final.
    aplican = [r for r in e.reglas if r.activa and (r.min_dias is None or r.min_dias <= dias)]
    lineas: list[LineaCotizacion] = []
    suma_no_pct = 0
    km_total = km_cargado + km_vacio
    for r in aplican:
        if r.tipo_calculo == TipoCalculo.pct_subtotal:
            continue
        if r.monto is None:
            monto, formula = 0, "Falta el monto"
            avisos.append(f"Falta el monto de {r.nombre.lower()}: no lo sumé.")
        else:
            monto, formula = _linea(r, dias, noches, km_total)
        suma_no_pct += monto
        lineas.append(_a_linea(r, monto, formula))
    base_pct = combustible + peajes.monto + suma_no_pct
    for r in aplican:
        if r.tipo_calculo != TipoCalculo.pct_subtotal:
            continue
        if r.monto is None:
            monto, formula = 0, "Falta el monto"
            avisos.append(f"Falta el monto de {r.nombre.lower()}: no lo sumé.")
        else:
            monto = redondear(r.monto * base_pct)
            formula = f"{num(r.monto * 100, 2)} % de {clp(base_pct)}"
        lineas.append(_a_linea(r, monto, formula))

    # 6. Costo total.
    costo_total = combustible + peajes.monto + sum(l.monto for l in lineas)

    # 7 y 8. Precio y ganancia.
    if e.precio_fijado_clp is not None:
        precio, precio_origen = e.precio_fijado_clp, "dictado"
        margen = round((precio - costo_total) / costo_total, 4) if costo_total else 0.0
        if precio < costo_total:
            avisos.append(f"Con ese precio pierdes {clp(costo_total - precio)}.")
    else:
        margen = e.margen_viaje if e.margen_viaje is not None else e.margen_perfil
        recargo = e.viaje.recargo_cliente_pct or 0.0
        precio, precio_origen = subir_a_mil(costo_total * (1 + margen) * (1 + recargo)), "calculado"

    return Borrador(
        id=e.id,
        estado=e.estado,
        viaje=e.viaje,
        ruta=e.ruta,
        combustible=CombustibleBorrador(
            monto=combustible, litros=round(litros, 1), precio_diesel_clp=precio_litro,
            origen=e.diesel_origen, fuente=e.diesel_fuente,
        ),
        peajes=peajes,
        dias_viaje=dias,
        noches=noches,
        dias_origen=dias_origen,
        lineas=lineas,
        costo_total=costo_total,
        margen_pct=margen,
        precio_cliente=precio,
        precio_origen=precio_origen,
        ganancia_cotizada=precio - costo_total,
        avisos=avisos,
        faltantes=faltantes,
        pregunta=pregunta,
    )


def _a_linea(r: ReglaEfectiva, monto: int, formula: str) -> LineaCotizacion:
    return LineaCotizacion(
        clave=r.clave, nombre=r.nombre, monto=monto, origen=Origen(r.origen), fuente=r.fuente, formula=formula
    )
