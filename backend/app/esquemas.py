"""Modelos Pydantic y enumeraciones compartidos por los módulos (entrada y salida)."""
from __future__ import annotations

from enum import Enum

from pydantic import BaseModel


class Origen(str, Enum):
    """De dónde sale cada valor. Siempre se guarda junto al valor."""

    dictado = "dictado"        # lo dijo el camionero
    tipico = "tipico"          # valor típico con respaldo en las notas del equipo (data/tipicos.json)
    en_vivo = "en_vivo"        # consultado a una API al cotizar (ORS, CNE)
    tabla = "tabla"            # tabla propia (tarifas de peajes del MOP)
    estimado = "estimado"      # supuesto del sistema; se avisa
    historial = "historial"    # viajes anteriores del mismo camionero
    calculado = "calculado"    # resultado de calculo.py


class TipoCalculo(str, Enum):
    por_km = "por_km"                                  # monto x km del viaje
    por_dia = "por_dia"                                # monto x días
    por_noche = "por_noche"                            # monto x noches
    por_viaje = "por_viaje"                            # monto una vez
    pct_subtotal = "pct_subtotal"                      # % sobre combustible + peajes + reglas no porcentuales
    fijo_mes_prorrateado = "fijo_mes_prorrateado"      # monto mensual x días / 30
    fijo_anual_prorrateado = "fijo_anual_prorrateado"  # monto anual x días / 365


class EstadoViaje(str, Enum):
    """borrador -> aceptado -> cliente_acepto | cliente_rechazo; cliente_acepto -> terminado."""

    borrador = "borrador"
    aceptado = "aceptado"
    cliente_acepto = "cliente_acepto"
    cliente_rechazo = "cliente_rechazo"
    terminado = "terminado"


# Transiciones válidas; un cambio fuera de esta tabla responde 409.
TRANSICIONES_VIAJE: dict[EstadoViaje, set[EstadoViaje]] = {
    EstadoViaje.borrador: {EstadoViaje.aceptado},
    EstadoViaje.aceptado: {EstadoViaje.cliente_acepto, EstadoViaje.cliente_rechazo},
    EstadoViaje.cliente_acepto: {EstadoViaje.terminado},
    EstadoViaje.cliente_rechazo: set(),
    EstadoViaje.terminado: set(),
}


class OrigenCampo(BaseModel):
    """Origen de un campo (p. ej. de Camion.origenes: campo -> OrigenCampo)."""

    origen: Origen
    fuente: str | None = None


class ValorConOrigen(BaseModel):
    valor: float | int | str | None
    origen: Origen
    fuente: str | None = None


class LineaCotizacion(BaseModel):
    """Una regla aplicada en la cotización (Cotizacion.lineas)."""

    clave: str
    nombre: str
    monto: int
    origen: Origen
    fuente: str | None = None
    formula: str


class ErrorRespuesta(BaseModel):
    """Forma única de toda respuesta de error."""

    detalle: str
    pregunta: str | None = None
    codigo: str
    # Solo cuando el viaje quedó guardado aunque no se pudo cotizar (p. ej. un lugar sin encontrar).
    id: int | None = None
