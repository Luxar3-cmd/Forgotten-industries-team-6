"""Ciclo de vida del viaje después del borrador: aceptar, respuesta del cliente, post viaje y listado.

Nada de aquí llama a ORS, a la CNE ni al modelo (salvo `post_viaje`, que extrae los imprevistos).
"""
from __future__ import annotations

from sqlmodel import Session, col, select

from ...config import Config
from ...errores import ErrorNegocio, datos_faltantes, estado_invalido, no_existe, sin_cotizaciones_gratis
from ...esquemas import EstadoViaje, TRANSICIONES_VIAJE
from ...modelos import Camionero, Cotizacion, Imprevisto, Viaje, ahora
from ..perfil.servicio import CAMIONERO_ID, cotizaciones_gratis_restantes
from . import extraccion, servicio
from .dependencias import Dependencias
from .esquemas import (
    FilaPostViaje,
    ImprevistoSalida,
    ItemViaje,
    RespuestaAceptar,
    RespuestaPostViaje,
    VistaBorrador,
    VistaDashboard,
)
from .mensaje import armar_mensaje_cliente


def _transicion(viaje: Viaje, nuevo: EstadoViaje, detalle: str, codigo: str) -> None:
    if nuevo not in TRANSICIONES_VIAJE[viaje.estado]:
        raise estado_invalido(detalle, codigo)
    viaje.estado = nuevo
    viaje.actualizado = ahora()


# --------------------------------------------------------------------------- aceptar

def aceptar(sesion: Session, config: Config, viaje_id: int) -> RespuestaAceptar:
    viaje = servicio.obtener_viaje(sesion, viaje_id)
    if viaje.estado != EstadoViaje.borrador:
        raise estado_invalido("Este viaje ya está aceptado o cerrado.", "viaje_cerrado")
    cot = servicio.cotizacion_de(sesion, viaje.id)
    borrador = servicio.borrador_guardado(viaje, cot)
    if cot is None or borrador.faltantes:
        pregunta = borrador.pregunta or servicio.PREGUNTA_VIAJE
        raise datos_faltantes("Todavía no puedo calcular el precio.", pregunta, "faltan_datos")

    camionero = sesion.get(Camionero, CAMIONERO_ID)
    if not (camionero and camionero.suscrito) and cotizaciones_gratis_restantes(sesion, config) <= 0:
        raise sin_cotizaciones_gratis()

    _transicion(viaje, EstadoViaje.aceptado, "Este viaje ya está aceptado o cerrado.", "viaje_cerrado")
    sesion.add(viaje)
    sesion.commit()
    borrador.estado = viaje.estado
    return RespuestaAceptar(
        mensaje_cliente=armar_mensaje_cliente(borrador),
        link_navegacion=borrador.ruta.link_navegacion or "",
        cotizaciones_gratis_restantes=cotizaciones_gratis_restantes(sesion, config),
    )


# --------------------------------------------------------------------------- respuesta del cliente

def responder_cliente(sesion: Session, viaje_id: int, acepto: bool) -> EstadoViaje:
    viaje = servicio.obtener_viaje(sesion, viaje_id)
    nuevo = EstadoViaje.cliente_acepto if acepto else EstadoViaje.cliente_rechazo
    if viaje.estado != EstadoViaje.aceptado:
        raise estado_invalido("Ese viaje todavía no está aceptado por ti, o ya tiene respuesta.", "estado_invalido")
    _transicion(viaje, nuevo, "Ese viaje ya tiene respuesta.", "estado_invalido")
    viaje.conversacion = [*viaje.conversacion, {"texto": "", "cuando": ahora().isoformat(),
                                                "operaciones": [{"op": "respuesta_cliente", "acepto": acepto}]}]
    sesion.add(viaje)
    sesion.commit()
    return nuevo


# --------------------------------------------------------------------------- post viaje

def _imprevistos_de(sesion: Session, viaje_id: int) -> list[Imprevisto]:
    return list(sesion.exec(select(Imprevisto).where(Imprevisto.viaje_id == viaje_id).order_by(col(Imprevisto.id))))


def respuesta_post_viaje(viaje: Viaje, cot: Cotizacion, imprevistos: list[Imprevisto]) -> RespuestaPostViaje:
    """Una fila por línea de la cotización y por imprevisto. El flete no cambia: los imprevistos
    se descuentan de la ganancia."""
    filas = [FilaPostViaje(concepto="Combustible", cotizado=cot.combustible, real=cot.combustible, diferencia=0),
             FilaPostViaje(concepto="Peajes", cotizado=cot.peajes, real=cot.peajes, diferencia=0)]
    filas += [FilaPostViaje(concepto=l["nombre"], cotizado=l["monto"], real=l["monto"], diferencia=0) for l in cot.lineas]
    filas += [FilaPostViaje(concepto=i.descripcion or i.tipo, cotizado=0, real=i.monto_clp, diferencia=i.monto_clp)
              for i in imprevistos]
    return RespuestaPostViaje(
        filas=filas,
        imprevistos=[ImprevistoSalida(id=i.id, tipo=i.tipo, descripcion=i.descripcion, monto_clp=i.monto_clp)
                     for i in imprevistos],
        ganancia_cotizada=cot.ganancia_cotizada,
        ganancia_real=cot.ganancia_cotizada - sum(i.monto_clp for i in imprevistos),
    )


def post_viaje(sesion: Session, deps: Dependencias, viaje_id: int, texto: str) -> RespuestaPostViaje:
    viaje = servicio.obtener_viaje(sesion, viaje_id)
    if viaje.estado not in (EstadoViaje.cliente_acepto, EstadoViaje.terminado):
        raise estado_invalido("Ese viaje todavía no está en marcha o ya no admite cambios.", "estado_invalido")
    cot = servicio.cotizacion_de(sesion, viaje.id)
    if cot is None:
        raise estado_invalido("Ese viaje no tiene cotización.", "estado_invalido")

    ext = extraccion.extraer_post_viaje(deps.llm, texto)
    for i in ext.imprevistos:
        if i.monto_clp is None:
            nombre = {"pinchazo": "el pinchazo", "reparacion": "la reparación", "chofer_extra": "el chofer extra",
                      "peaje_extra": "el peaje extra", "combustible_extra": "el combustible extra",
                      "alojamiento_extra": "el alojamiento extra", "multa": "la multa"}.get(i.tipo)
            ref = nombre or (i.descripcion.lower() if i.descripcion else "ese imprevisto")
            raise datos_faltantes(f"Me falta el monto de {ref}.", f"¿Cuánto te costó {ref}?", "falta_monto")
    for i in ext.imprevistos:  # recién aquí, con todos los montos, se guarda
        sesion.add(Imprevisto(viaje_id=viaje.id, tipo=i.tipo, descripcion=i.descripcion or i.tipo, monto_clp=i.monto_clp))
    if viaje.estado == EstadoViaje.cliente_acepto:
        _transicion(viaje, EstadoViaje.terminado, "Ese viaje ya no admite cambios.", "estado_invalido")
    else:
        viaje.actualizado = ahora()
    viaje.conversacion = [*viaje.conversacion, {"texto": texto, "cuando": ahora().isoformat(),
                                                "operaciones": [{"op": "post_viaje", "imprevistos": len(ext.imprevistos)}]}]
    sesion.add(viaje)
    sesion.commit()
    return respuesta_post_viaje(viaje, cot, _imprevistos_de(sesion, viaje.id))


# --------------------------------------------------------------------------- historial

def ganancia_real(sesion: Session, viaje: Viaje, cot: Cotizacion | None) -> int | None:
    if viaje.estado != EstadoViaje.terminado or cot is None:
        return None
    return cot.ganancia_cotizada - sum(i.monto_clp for i in _imprevistos_de(sesion, viaje.id))


def listar_viajes(sesion: Session, estados: list[EstadoViaje] | None) -> list[ItemViaje]:
    consulta = select(Viaje).order_by(col(Viaje.actualizado).desc(), col(Viaje.id).desc())
    if estados:
        consulta = consulta.where(col(Viaje.estado).in_(estados))
    salida = []
    for v in sesion.exec(consulta):
        cot = servicio.cotizacion_de(sesion, v.id)
        salida.append(ItemViaje(
            id=v.id, origen=v.origen, destino=v.destino, fecha=v.fecha, estado=v.estado,
            precio_cliente=cot.precio_cliente if cot else None,
            ganancia_cotizada=cot.ganancia_cotizada if cot else None,
            ganancia_real=ganancia_real(sesion, v, cot),
        ))
    return salida


def estados_de(texto: str | None) -> list[EstadoViaje] | None:
    if not texto:
        return None
    try:
        return [EstadoViaje(e.strip()) for e in texto.split(",") if e.strip()]
    except ValueError as e:
        raise ErrorNegocio(422, "Ese estado no existe.", "datos_invalidos") from e


def ver_viaje(sesion: Session, viaje_id: int) -> VistaBorrador | VistaDashboard:
    """Lo guardado, sin recalcular ni llamar a nadie: dashboard si está terminado, si no el borrador."""
    viaje = servicio.obtener_viaje(sesion, viaje_id)
    cot = servicio.cotizacion_de(sesion, viaje.id)
    borrador = servicio.borrador_guardado(viaje, cot)
    if viaje.estado == EstadoViaje.terminado and cot is not None:
        r = respuesta_post_viaje(viaje, cot, _imprevistos_de(sesion, viaje.id))
        return VistaDashboard(**r.model_dump(), viaje=borrador.viaje, ruta=borrador.ruta)
    return VistaBorrador(**borrador.model_dump())
