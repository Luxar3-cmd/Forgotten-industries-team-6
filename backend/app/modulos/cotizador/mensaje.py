"""El mensaje para el cliente, armado con una plantilla en código (no con el modelo).

Lleva el saludo, la ruta, la fecha, la carga, los requisitos que se consideraron y el precio total.
Nunca lleva el desglose ni los costos internos, y no habla del IVA (falta definir si el precio es
neto o bruto).
"""
from __future__ import annotations

from datetime import date

from .calculo import clp
from .esquemas import Borrador

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre"]
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


def fecha_legible(f: date) -> str:
    return f"{DIAS[f.weekday()]} {f.day} de {MESES[f.month - 1]}"


def armar_mensaje_cliente(b: Borrador) -> str:
    v = b.viaje
    saludo = f"Hola {v.cliente}," if v.cliente else "Hola,"
    ruta = " → ".join([x for x in [v.origen, *v.paradas, v.destino] if x])
    lineas = [saludo, "", "Te cotizo este flete:", f"Ruta: {ruta}" + (" (con retorno)" if v.incluye_retorno else "")]
    if v.fecha:
        hora = f", salida a las {v.hora_salida:%H:%M}" if v.hora_salida else ""
        lineas.append(f"Fecha: {fecha_legible(v.fecha)}{hora}")
    if v.carga_descripcion or v.peso_t:
        peso = f"{v.peso_t:g} toneladas" if v.peso_t else ""
        lineas.append("Carga: " + ", ".join(x for x in [v.carga_descripcion, peso] if x))
    if v.requisitos_cliente:
        lineas.append("Lo que pediste y consideré: " + "; ".join(v.requisitos_cliente))
    lineas += ["", f"Precio total: {clp(b.precio_cliente)}", "", "Quedo atento a tu confirmación."]
    return "\n".join(lineas)
