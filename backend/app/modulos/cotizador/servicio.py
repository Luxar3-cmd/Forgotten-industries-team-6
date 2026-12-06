"""Borradores: crear el viaje, cotizarlo (ruta, peajes, diésel y cálculo), guardarlo y corregirlo.

El modelo de lenguaje solo extrae lo dictado (`extraccion.py`); los montos salen de `calculo.py`.
Una cotización guardada tiene todo lo necesario para reconstruir el `Borrador` sin llamar a nadie
(`borrador_guardado`), y para recalcular sin volver a pedir la ruta cuando la corrección no la toca.
"""
from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from sqlmodel import Session, col, select

from ...errores import ErrorNegocio, datos_faltantes, estado_invalido, no_existe
from ...esquemas import EstadoViaje, Origen
from ...modelos import Camion, Camionero, Cotizacion, ReglaCosto, Viaje, ahora
from ..perfil.extraccion import _clave
from ..perfil.servicio import CAMIONERO_ID, _camion_principal, _reglas_del_camion, _reglas_globales
from . import calculo, diesel, extraccion, peajes
from .dependencias import Dependencias
from .esquemas import (
    Aclaracion,
    Borrador,
    Cambio,
    CAMPOS_VIAJE,
    CombustibleBorrador,
    EfectoTotal,
    ExtraccionViaje,
    Operacion,
    PeajeDetalle,
    PeajesBorrador,
    RespuestaCorreccion,
    RutaBorrador,
    ViajeBorrador,
)
from .ruta import AVISO_SIN_RESTRICCIONES, LugarNoEncontrado, link_navegacion

log = logging.getLogger("fletazo.cotizador")

PREGUNTA_PERFIL = "Antes cuéntame de tu camión y cuánto margen le sacas."
PREGUNTA_VIAJE = "Dime origen, paradas y fecha."
VIAJE_CERRADO = "Este viaje ya está cerrado."
MARCA_VIAJE = "Dictado por el camionero para este viaje"


# --------------------------------------------------------------------------- utilidades

@contextmanager
def etapa(nombre: str, tiempos: dict[str, float]) -> Iterator[None]:
    t0 = time.perf_counter()
    try:
        yield
    finally:
        tiempos[nombre] = round(time.perf_counter() - t0, 3)


def _nombre_camion(c: Camion) -> str:
    return c.alias or f"{c.marca} {c.modelo}".strip() or "sin nombre"


def _plano(texto: str | None) -> str:
    import unicodedata, re
    s = unicodedata.normalize("NFD", texto or "")
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").lower().split())


def _camiones_del_camionero(sesion: Session) -> list[Camion]:
    return list(sesion.exec(select(Camion).where(Camion.camionero_id == CAMIONERO_ID).order_by(col(Camion.id))))


def _lista_camiones(camiones: list[Camion]) -> list[dict]:
    return [{"alias": c.alias, "marca": c.marca, "modelo": c.modelo} for c in camiones]


def resolver_camion(sesion: Session, alias: str | None) -> Camion | None:
    """Resuelve el camión dicho en la extracción (alias, marca o modelo).

    Un solo camión → ese. No se dijo → principal. Ambiguo o sin match → 422 con pregunta.
    """
    camiones = _camiones_del_camionero(sesion)
    if len(camiones) == 1:
        return camiones[0]
    if not alias:
        return _camion_principal(sesion)
    t = _plano(alias)

    def _coincide(c):
        for campo in (c.alias, c.marca, c.modelo):
            t_campo = _plano(campo)
            if t_campo and (t_campo == t or t in t_campo or t_campo in t):
                return True
        return False

    coincidencias = [c for c in camiones if _coincide(c)]
    if len(coincidencias) == 1:
        return coincidencias[0]
    nombres = ", ".join(_nombre_camion(c) for c in camiones)
    if coincidencias:
        pregunta = f"¿Con cuál camión? {', '.join(_nombre_camion(c) for c in coincidencias)}"
    else:
        pregunta = f"¿Con cuál camión? {nombres}"
    raise ErrorNegocio(422, "¿Con cuál camión es el viaje?", "camion_ambiguo", pregunta)


def cargar_perfil(sesion: Session, camion_id: int | None = None) -> tuple[Camionero, Camion, list[ReglaCosto]]:
    """Camionero, camión (el pedido o el principal) y reglas globales del camionero.

    409 si falta lo mínimo para cotizar.
    """
    camionero = sesion.get(Camionero, CAMIONERO_ID)
    camion = sesion.get(Camion, camion_id) if camion_id else _camion_principal(sesion)
    if camionero is None or camion is None or not camion.ejes or camionero.margen_pct is None:
        raise ErrorNegocio(409, "Todavía no tengo tu perfil.", "perfil_incompleto", PREGUNTA_PERFIL)
    return camionero, camion, _reglas_globales(sesion)


def reglas_del_viaje(sesion: Session, viaje_id: int) -> list[ReglaCosto]:
    return list(sesion.exec(select(ReglaCosto).where(ReglaCosto.viaje_id == viaje_id).order_by(col(ReglaCosto.id))))


def obtener_viaje(sesion: Session, viaje_id: int) -> Viaje:
    viaje = sesion.get(Viaje, viaje_id)
    if viaje is None:
        raise no_existe("No encontré ese viaje.")
    return viaje


def cotizacion_de(sesion: Session, viaje_id: int) -> Cotizacion | None:
    return sesion.exec(select(Cotizacion).where(Cotizacion.viaje_id == viaje_id)).first()


def viaje_borrador(viaje: Viaje) -> ViajeBorrador:
    return ViajeBorrador(
        origen=viaje.origen, paradas=list(viaje.paradas), destino=viaje.destino, fecha=viaje.fecha,
        hora_salida=viaje.hora_salida, carga_descripcion=viaje.carga_descripcion, peso_t=viaje.peso_t,
        incluye_retorno=viaje.incluye_retorno, cliente=viaje.cliente,
        requisitos_cliente=list(viaje.requisitos_cliente), recargo_cliente_pct=viaje.recargo_cliente_pct,
    )


def _clave_ruta(viaje: Viaje) -> tuple:
    return (viaje.origen, tuple(viaje.paradas), viaje.destino, bool(viaje.incluye_retorno))


# --------------------------------------------------------------------------- crear el viaje

def crear_viaje(sesion: Session, camionero: Camionero, camion: Camion, ext: ExtraccionViaje, texto: str) -> Viaje:
    ajustes: dict[str, Any] = {}
    for a in ext.ajustes_reglas or []:
        aj = {k: v for k, v in (("activa", a.activa), ("monto", a.monto)) if v is not None}
        if aj and _clave(a.clave):
            ajustes[_clave(a.clave)] = aj
    viaje = Viaje(
        camionero_id=camionero.id, camion_id=camion.id, estado=EstadoViaje.borrador,
        origen=ext.origen, paradas=list(ext.paradas or []), destino=ext.destino, fecha=ext.fecha,
        hora_salida=ext.hora_salida, carga_descripcion=ext.carga_descripcion, peso_t=ext.peso_t,
        incluye_retorno=bool(ext.incluye_retorno), cliente=ext.cliente,
        requisitos_cliente=list(ext.requisitos_cliente or []), recargo_cliente_pct=ext.recargo_cliente_pct,
        precio_fijado_clp=ext.precio_fijado_clp, margen_pct_viaje=ext.margen_pct_viaje, dias_viaje=ext.dias_viaje,
        ajustes_reglas=ajustes, estacion_carga=ext.estacion_carga,
        conversacion=[{"texto": texto, "cuando": ahora().isoformat(),
                       "operaciones": [{"op": "extraer_viaje", **ext.model_dump(mode="json", exclude_none=True)}]}],
    )
    sesion.add(viaje)
    sesion.flush()
    for r in ext.reglas_viaje or []:
        sesion.add(ReglaCosto(
            viaje_id=viaje.id, clave=_clave(r.clave), nombre=r.nombre, tipo_calculo=r.tipo_calculo, monto=r.monto,
            activa_por_defecto=True, origen=Origen.dictado.value, fuente=MARCA_VIAJE,
        ))
    sesion.commit()
    sesion.refresh(viaje)
    return viaje


# --------------------------------------------------------------------------- cotizar

def _geocodificar(deps: Dependencias, viaje: Viaje) -> list:
    lugares = []
    for nombre in [viaje.origen, *viaje.paradas, viaje.destino]:
        try:
            lugares.append(deps.ors.geocodificar(nombre))
        except LugarNoEncontrado as e:
            raise ErrorNegocio(
                422, f"No encontré {e.texto}.", "lugar_no_encontrado", f"No encontré {e.texto}. ¿En qué comuna queda?"
            ) from e
    return lugares


def _datos_nuevos(deps: Dependencias, viaje: Viaje, camion: Camion, tiempos: dict[str, float]) -> dict[str, Any]:
    """Pide ruta, peajes y diésel a los servicios externos."""
    with etapa("geocodificar", tiempos):
        lugares = _geocodificar(deps, viaje)
    with etapa("ruta", tiempos):
        ida = deps.ors.calcular_ruta(lugares, camion)
        retorno = deps.ors.calcular_ruta([lugares[-1], lugares[0]], camion) if viaje.incluye_retorno else None
    with etapa("peajes", tiempos):
        base = peajes.peajes_en_ruta(ida.polilinea, camion.ejes, "ida", elementos=deps.osm(ida.polilinea))
        if retorno is not None:
            base += peajes.peajes_en_ruta(retorno.polilinea, camion.ejes, "retorno",
                                          elementos=deps.osm(retorno.polilinea))
    avisos_ruta = list(dict.fromkeys([*ida.avisos, *(retorno.avisos if retorno else [])]))
    if not (camion.peso_bruto_t and camion.altura_m):
        avisos_ruta.append(AVISO_SIN_RESTRICCIONES)
    detalle = ida.a_detalle_ruta()
    return {
        "km": round(ida.distancia_km, 1), "horas": round(ida.duracion_h, 2),
        "km_retorno": round(retorno.distancia_km, 1) if retorno else None,
        "horas_retorno": round(retorno.duracion_h, 2) if retorno else 0.0,
        "geojson": detalle["geojson"], "puntos": detalle["puntos"], "peajes_base": base, "avisos_ruta": avisos_ruta,
        "polilinea": ida.polilinea,
    }


def _datos_guardados(cot: Cotizacion) -> dict[str, Any]:
    d = cot.detalle_ruta
    return {
        "km": cot.distancia_km, "horas": cot.duracion_h, "km_retorno": cot.distancia_retorno_km,
        "horas_retorno": d.get("duracion_retorno_h", 0.0), "geojson": d.get("geojson"), "puntos": d.get("puntos", []),
        "peajes_base": list(cot.peajes_detalle), "avisos_ruta": list(d.get("avisos_ruta", [])),
        "polilinea": (d.get("geojson") or {}).get("geometry", {}).get("coordinates", []),
    }


def _precio_diesel(deps: Dependencias, viaje: Viaje, polilinea: list) -> dict[str, Any]:
    try:
        return diesel.resolver_precio_diesel(
            deps.cne, polilinea, deps.config.diesel_precio_respaldo_clp, viaje.estacion_carga
        )
    except diesel.SinPrecioDiesel as e:
        raise ErrorNegocio(
            502, "No tengo el precio del diésel de hoy.", "diesel_sin_precio",
            "Cuando se conecte la consulta del diésel, vuelve a cotizar.",
        ) from e


def _avisos_clima(deps: Dependencias, viaje: Viaje, polilinea: list) -> list[str]:
    """Pronóstico en la ruta para el día del viaje. Solo avisa; si falla, no hay aviso."""
    if deps.clima is None:
        return []
    try:
        return deps.clima(polilinea, viaje.fecha, viaje.origen, viaje.destino)
    except Exception as e:  # el clima nunca rompe una cotización
        log.info("clima sin aviso: %s", e)
        return []


def cotizar(sesion: Session, deps: Dependencias, viaje: Viaje, *, recalcular_ruta: bool = True,
            recalcular_diesel: bool = False) -> Borrador:
    """Arma la cotización del viaje y la guarda. Con `recalcular_ruta=False` reutiliza la guardada."""
    t0 = time.perf_counter()
    tiempos: dict[str, float] = {}
    camionero, camion, reglas_globales = cargar_perfil(sesion, viaje.camion_id)
    reglas_perfil = [*reglas_globales, *_reglas_del_camion(sesion, camion.id)]
    cot = cotizacion_de(sesion, viaje.id)
    reutiliza = cot is not None and not recalcular_ruta

    try:
        datos = _datos_guardados(cot) if reutiliza else _datos_nuevos(deps, viaje, camion, tiempos)
        if reutiliza and not recalcular_diesel:
            d = cot.detalle_ruta.get("diesel", {})
            diesel_res = {"precio_clp_litro": cot.precio_diesel_clp, "origen": d.get("origen", "en_vivo"),
                          "fuente": d.get("fuente"), "avisos": list(d.get("avisos", []))}
        else:
            with etapa("diesel", tiempos):
                diesel_res = _precio_diesel(deps, viaje, datos["polilinea"])
    except ErrorNegocio as e:
        e.id = e.id or viaje.id
        if cot is not None and recalcular_ruta:  # la cotización guardada ya no corresponde al viaje
            sesion.delete(cot)
            sesion.commit()
        raise

    with etapa("clima", tiempos):
        avisos_clima = _avisos_clima(deps, viaje, datos["polilinea"])

    resueltos = peajes.resolver_peajes(datos["peajes_base"], viaje.peajes_manual)
    ruta = RutaBorrador(
        distancia_km=datos["km"], duracion_h=datos["horas"], distancia_retorno_km=datos["km_retorno"],
        geojson=datos["geojson"], link_navegacion=link_navegacion(viaje.origen, viaje.paradas, viaje.destino),
    )
    entrada = calculo.EntradaCalculo(
        id=viaje.id, estado=viaje.estado, viaje=viaje_borrador(viaje), ruta=ruta,
        peajes=PeajesBorrador(**{**resueltos, "detalle": [PeajeDetalle(**d) for d in resueltos["detalle"]]}),
        reglas=calculo.reglas_efectivas(reglas_perfil, viaje.ajustes_reglas, reglas_del_viaje(sesion, viaje.id)),
        rend_cargado=camion.rendimiento_cargado_km_l, rend_vacio=camion.rendimiento_vacio_km_l,
        precio_diesel_clp=diesel_res["precio_clp_litro"], horas_manejo_dia=camionero.horas_manejo_dia,
        margen_perfil=camionero.margen_pct, margen_viaje=viaje.margen_pct_viaje,
        duracion_retorno_h=datos["horas_retorno"], diesel_origen=Origen(diesel_res["origen"]),
        diesel_fuente=diesel_res["fuente"], dias_viaje=viaje.dias_viaje, precio_fijado_clp=viaje.precio_fijado_clp,
        avisos=[*datos["avisos_ruta"], *diesel_res["avisos"], *avisos_clima],
    )
    with etapa("calculo", tiempos):
        borrador = calculo.calcular(entrada)
    guardar_cotizacion(sesion, viaje, borrador, datos, diesel_res, resueltos["detalle"])
    tiempos["total"] = round(time.perf_counter() - t0, 3)
    log.info("cotización del viaje %s: %s", viaje.id, tiempos)
    return borrador


def guardar_cotizacion(sesion: Session, viaje: Viaje, b: Borrador, datos: dict[str, Any], diesel_res: dict[str, Any],
                       detalle_peajes: list[dict]) -> Cotizacion:
    cot = cotizacion_de(sesion, viaje.id) or Cotizacion(
        viaje_id=viaje.id, distancia_km=0, duracion_h=0, precio_diesel_clp=0, litros=0, combustible=0, peajes=0,
        peajes_min=0, peajes_max=0, dias_viaje=1, noches=0, costo_total=0, margen_pct_aplicado=0,
        precio_cliente=0, ganancia_cotizada=0,
    )
    cot.distancia_km, cot.duracion_h = b.ruta.distancia_km, b.ruta.duracion_h
    cot.distancia_retorno_km = b.ruta.distancia_retorno_km
    cot.precio_diesel_clp, cot.litros, cot.combustible = b.combustible.precio_diesel_clp, b.combustible.litros, b.combustible.monto
    cot.peajes, cot.peajes_min, cot.peajes_max = b.peajes.monto, b.peajes.min, b.peajes.max
    cot.peajes_detalle = detalle_peajes
    cot.lineas = [l.model_dump(mode="json") for l in b.lineas]
    cot.dias_viaje, cot.noches = b.dias_viaje, b.noches
    cot.costo_total, cot.margen_pct_aplicado = b.costo_total, b.margen_pct
    cot.precio_cliente, cot.ganancia_cotizada = b.precio_cliente, b.ganancia_cotizada
    cot.avisos = list(b.avisos)
    cot.detalle_ruta = {
        "geojson": datos["geojson"], "puntos": datos["puntos"], "link_navegacion": b.ruta.link_navegacion,
        "duracion_retorno_h": datos["horas_retorno"], "avisos_ruta": datos["avisos_ruta"],
        "diesel": {"origen": diesel_res["origen"], "fuente": diesel_res["fuente"], "avisos": diesel_res["avisos"]},
        "faltantes": b.faltantes, "pregunta": b.pregunta,
    }
    viaje.actualizado = ahora()
    sesion.add(cot)
    sesion.add(viaje)
    sesion.commit()
    return cot


def borrador_guardado(viaje: Viaje, cot: Cotizacion | None) -> Borrador:
    """El borrador tal como quedó guardado: no recalcula ni llama a ningún servicio."""
    if cot is None:
        return Borrador(id=viaje.id, estado=viaje.estado, viaje=viaje_borrador(viaje))
    d = cot.detalle_ruta
    return Borrador(
        id=viaje.id, estado=viaje.estado, viaje=viaje_borrador(viaje),
        ruta=RutaBorrador(
            distancia_km=cot.distancia_km, duracion_h=cot.duracion_h, distancia_retorno_km=cot.distancia_retorno_km,
            geojson=d.get("geojson"), link_navegacion=d.get("link_navegacion"),
        ),
        combustible=CombustibleBorrador(
            monto=cot.combustible, litros=cot.litros, precio_diesel_clp=cot.precio_diesel_clp,
            origen=Origen(d.get("diesel", {}).get("origen", "en_vivo")), fuente=d.get("diesel", {}).get("fuente"),
        ),
        peajes=PeajesBorrador(
            monto=cot.peajes, min=cot.peajes_min, max=cot.peajes_max,
            detalle=[PeajeDetalle(**p) for p in cot.peajes_detalle],
        ),
        dias_viaje=cot.dias_viaje, noches=cot.noches,
        dias_origen="dictado" if viaje.dias_viaje else "calculado",
        lineas=cot.lineas, costo_total=cot.costo_total, margen_pct=cot.margen_pct_aplicado,
        precio_cliente=cot.precio_cliente, precio_origen="dictado" if viaje.precio_fijado_clp is not None else "calculado",
        ganancia_cotizada=cot.ganancia_cotizada, avisos=list(cot.avisos),
        faltantes=list(d.get("faltantes", [])), pregunta=d.get("pregunta"),
    )


# --------------------------------------------------------------------------- POST /borradores

def crear_borrador(sesion: Session, deps: Dependencias, texto: str) -> Borrador:
    camionero = sesion.get(Camionero, CAMIONERO_ID)
    camiones = _camiones_del_camionero(sesion)
    if camionero is None or not camiones or camionero.margen_pct is None:
        raise ErrorNegocio(409, "Todavía no tengo tu perfil.", "perfil_incompleto", PREGUNTA_PERFIL)
    claves = list(dict.fromkeys(
        [r.clave for r in _reglas_globales(sesion)]
        + [r.clave for c in camiones for r in _reglas_del_camion(sesion, c.id)]
    ))
    ext = extraccion.extraer_viaje(deps.llm, texto, claves, _lista_camiones(camiones))
    if not (ext.origen and ext.destino):
        raise datos_faltantes("Me falta saber de dónde a dónde.", PREGUNTA_VIAJE)
    camion = resolver_camion(sesion, ext.camion_alias)
    if camion is None:
        raise ErrorNegocio(409, "Todavía no tengo tu perfil.", "perfil_incompleto", PREGUNTA_PERFIL)
    if not camion.ejes:
        raise ErrorNegocio(409, "Todavía no tengo tu perfil.", "perfil_incompleto", PREGUNTA_PERFIL)
    camionero, camion, _ = cargar_perfil(sesion, camion.id)
    viaje = crear_viaje(sesion, camionero, camion, ext, texto)
    return cotizar(sesion, deps, viaje)


# --------------------------------------------------------------------------- POST /borradores/{id}/corregir

def _texto_lista(valor: Any) -> str:
    return ", ".join(valor) if isinstance(valor, list) else valor


def _cambios(antes: Borrador, despues: Borrador) -> list[Cambio]:
    cambios: list[Cambio] = []

    def comparar(concepto: str, a: Any, d: Any) -> None:
        if a != d:
            cambios.append(Cambio(concepto=concepto, antes=a, despues=d))

    nombres = {
        "origen": "Origen", "paradas": "Paradas", "destino": "Destino", "fecha": "Fecha",
        "hora_salida": "Hora de salida", "carga_descripcion": "Carga", "peso_t": "Peso (t)",
        "incluye_retorno": "Retorno", "cliente": "Cliente", "requisitos_cliente": "Requisitos del cliente",
        "recargo_cliente_pct": "Recargo del cliente",
    }
    for campo in CAMPOS_VIAJE:
        a, d = getattr(antes.viaje, campo), getattr(despues.viaje, campo)
        a = a.isoformat() if hasattr(a, "isoformat") else _texto_lista(a)
        d = d.isoformat() if hasattr(d, "isoformat") else _texto_lista(d)
        comparar(nombres[campo], a, d)
    comparar("Distancia (km)", antes.ruta.distancia_km, despues.ruta.distancia_km)
    comparar("Días de viaje", antes.dias_viaje, despues.dias_viaje)
    comparar("Precio del diésel", antes.combustible.precio_diesel_clp, despues.combustible.precio_diesel_clp)
    comparar("Combustible", antes.combustible.monto, despues.combustible.monto)
    comparar("Peajes", antes.peajes.monto, despues.peajes.monto)
    previos = {(p.id, p.sentido): p for p in antes.peajes.detalle}
    for p in despues.peajes.detalle:
        previo = previos.get((p.id, p.sentido))
        if previo is not None:
            comparar(f"Peaje {p.nombre}" + (" (retorno)" if p.sentido == "retorno" else ""), previo.monto, p.monto)
    lineas_antes = {l.clave: l for l in antes.lineas}
    lineas_despues = {l.clave: l for l in despues.lineas}
    for clave in [*lineas_antes, *(c for c in lineas_despues if c not in lineas_antes)]:
        a, d = lineas_antes.get(clave), lineas_despues.get(clave)
        comparar((d or a).nombre, a.monto if a else 0, d.monto if d else 0)
    comparar("Costo total", antes.costo_total, despues.costo_total)
    comparar("Margen", antes.margen_pct, despues.margen_pct)
    comparar("Precio al cliente", antes.precio_cliente, despues.precio_cliente)
    comparar("Ganancia cotizada", antes.ganancia_cotizada, despues.ganancia_cotizada)
    return cambios


def _quitar_de_lista(lista: list[str], quitar: list[str]) -> list[str]:
    objetivos = [_clave(q) for q in quitar if _clave(q)]
    return [x for x in lista if not any(o == _clave(x) or o in _clave(x) or _clave(x) in o for o in objetivos)]


def _invalida(detalle: str, pregunta: str | None = None) -> ErrorNegocio:
    return ErrorNegocio(422, detalle, "operacion_invalida", pregunta)


def _aplicar(sesion: Session, viaje: Viaje, op: Operacion, ids_peajes: set[str], efectos: dict[str, bool]) -> None:
    tipo = op.op
    if tipo == "set_viaje":
        campo = op.campo
        if campo not in CAMPOS_VIAJE:
            raise _invalida("No entendí qué dato del viaje cambiar.", "¿Qué quieres cambiar del viaje?")
        if campo in ("requisitos_cliente", "paradas") and (op.agregar or op.quitar):
            lista = list(getattr(viaje, campo))
            if op.quitar:
                lista = _quitar_de_lista(lista, op.quitar)
            lista += [x for x in (op.agregar or []) if x not in lista]
            nuevo: Any = lista
        else:
            nuevo = getattr(ExtraccionViaje.model_validate({campo: op.valor}), campo)
            if nuevo is None:
                if campo in ("origen", "destino"):
                    return
                nuevo = [] if campo in ("requisitos_cliente", "paradas") else (False if campo == "incluye_retorno" else None)
        setattr(viaje, campo, nuevo)
        if campo in ("origen", "destino", "paradas", "incluye_retorno"):
            efectos["ruta"] = True
    elif tipo == "set_dias":
        if not op.dias or op.dias < 1:
            raise _invalida("Los días tienen que ser al menos 1.", "¿Cuántos días son?")
        viaje.dias_viaje = op.dias
    elif tipo == "set_precio":
        if op.monto is None or op.monto < 0:
            raise _invalida("No entendí el precio.", "¿Cuánto le cobras?")
        viaje.precio_fijado_clp = int(round(op.monto))
    elif tipo == "quitar_precio":
        viaje.precio_fijado_clp = None
    elif tipo == "set_margen_viaje":
        if op.pct is None or not 0 <= op.pct < 3:
            raise _invalida("El margen va entre 0 y 3 (0.35 es un 35 %).", "¿Qué margen le sacas a este viaje?")
        viaje.margen_pct_viaje = op.pct
    elif tipo == "ajustar_regla":
        clave = _clave(op.clave or "")
        reglas_perfil = {r.clave: r for r in _reglas_globales(sesion)}
        if viaje.camion_id is not None:
            reglas_perfil.update({r.clave: r for r in _reglas_del_camion(sesion, viaje.camion_id)})
        propias = {r.clave: r for r in reglas_del_viaje(sesion, viaje.id)}
        if clave not in reglas_perfil and clave not in propias:
            raise _invalida(f"No tengo una regla «{op.clave}».", "¿A qué costo te refieres?")
        if op.activa is None and op.monto is None:
            raise _invalida("No entendí qué cambiar de esa regla.", "¿La activo, la apago o le cambio el monto?")
        if op.alcance == "perfil" and clave in reglas_perfil:
            r = reglas_perfil[clave]
            if op.activa is not None:
                r.activa_por_defecto = op.activa
            if op.monto is not None:
                r.monto, r.origen, r.fuente = op.monto, Origen.dictado.value, "Dictado por el camionero"
            sesion.add(r)
            quedan = {k: v for k, v in viaje.ajustes_reglas.get(clave, {}).items()
                      if k not in ("activa", "monto")}  # el perfil manda desde ahora
            ajustes = {k: v for k, v in viaje.ajustes_reglas.items() if k != clave}
            if quedan:
                ajustes[clave] = quedan
            viaje.ajustes_reglas = ajustes
        else:
            aj = dict(viaje.ajustes_reglas.get(clave, {}))
            if op.activa is not None:
                aj["activa"] = op.activa
            if op.monto is not None:
                aj["monto"] = op.monto
            viaje.ajustes_reglas = {**viaje.ajustes_reglas, clave: aj}
    elif tipo == "agregar_regla_viaje":
        clave = _clave(op.clave or op.nombre or "")
        if not clave or not op.nombre or op.tipo_calculo is None:
            raise _invalida("No entendí ese costo.", "¿Cómo se llama el costo y cómo se cobra?")
        previa = next((r for r in reglas_del_viaje(sesion, viaje.id) if r.clave == clave), None)
        regla = previa or ReglaCosto(viaje_id=viaje.id, clave=clave, nombre=op.nombre, tipo_calculo=op.tipo_calculo,
                                     activa_por_defecto=True, origen=Origen.dictado.value, fuente=MARCA_VIAJE)
        regla.nombre, regla.tipo_calculo, regla.monto = op.nombre, op.tipo_calculo, op.monto
        sesion.add(regla)
    elif tipo == "set_peaje":
        if op.id not in ids_peajes:
            raise _invalida("No encontré ese peaje en tu ruta.", "¿Cuál peaje es?")
        if op.monto is None or op.monto < 0:
            raise _invalida("No entendí cuánto cuesta ese peaje.", "¿Cuánto cobra?")
        viaje.peajes_manual = {**viaje.peajes_manual, op.id: int(round(op.monto))}
    elif tipo == "set_camion":
        nuevo = resolver_camion(sesion, op.alias or "")
        if nuevo is None:
            raise _invalida("No sé con cuál camión es el viaje.", "¿Con cuál camión?")
        if nuevo.id != viaje.camion_id:
            viaje.camion_id = nuevo.id
            efectos["camion"] = True
    elif tipo == "set_estacion_carga":
        viaje.estacion_carga = (op.texto or "").strip() or None
        efectos["estacion"] = True


def corregir_borrador(sesion: Session, deps: Dependencias, viaje_id: int, texto: str) -> RespuestaCorreccion:
    viaje = obtener_viaje(sesion, viaje_id)
    if viaje.estado != EstadoViaje.borrador:
        raise estado_invalido(VIAJE_CERRADO, "viaje_cerrado")
    cot = cotizacion_de(sesion, viaje.id)
    antes = borrador_guardado(viaje, cot)
    reglas_perfil = [*_reglas_globales(sesion), *(_reglas_del_camion(sesion, viaje.camion_id) if viaje.camion_id else [])]

    contexto = {
        "borrador": antes.model_dump(mode="json", exclude={"ruta": {"geojson"}}),
        "peajes": [{"id": p.id, "nombre": p.nombre, "km": p.km, "sentido": p.sentido, "monto": p.monto}
                   for p in antes.peajes.detalle],
        "reglas": [{"clave": r.clave, "nombre": r.nombre, "tipo_calculo": r.tipo_calculo, "monto": r.monto,
                    "activa": viaje.ajustes_reglas.get(r.clave, {}).get("activa", r.activa_por_defecto)}
                   for r in [*reglas_perfil, *reglas_del_viaje(sesion, viaje.id)]],
    }
    camiones = _camiones_del_camionero(sesion)
    correccion = extraccion.extraer_correccion(deps.llm, texto, [r.clave for r in reglas_perfil], contexto, _lista_camiones(camiones))

    entrada = {"texto": texto, "cuando": ahora().isoformat()}
    aclarar = next((o for o in correccion.operaciones if o.op == "aclarar"), None)
    if aclarar is not None:
        if not aclarar.pregunta:
            raise _invalida("No te entendí, ¿me lo repites?")
        viaje.conversacion = [*viaje.conversacion, {**entrada, "operaciones": [], "aclaracion": aclarar.pregunta}]
        sesion.add(viaje)
        sesion.commit()
        return RespuestaCorreccion(
            borrador=antes, cambios=[], efecto_total=EfectoTotal(antes=antes.precio_cliente,
                                                                   despues=antes.precio_cliente, diferencia=0),
            aclaracion=Aclaracion(pregunta=aclarar.pregunta, opciones=aclarar.opciones or []),
        )

    ruta_antes = _clave_ruta(viaje)
    efectos = {"ruta": False, "estacion": False, "camion": False}
    ids_peajes = {p.id for p in antes.peajes.detalle}
    try:
        for op in correccion.operaciones:
            _aplicar(sesion, viaje, op, ids_peajes, efectos)
    except ErrorNegocio as e:
        if e.codigo == "camion_ambiguo":
            # Ambiguo: se pregunta en vez de adivinar.
            viaje.conversacion = [*viaje.conversacion, {**entrada, "operaciones": [], "aclaracion": e.pregunta}]
            sesion.add(viaje)
            sesion.commit()
            return RespuestaCorreccion(
                borrador=antes, cambios=[], efecto_total=EfectoTotal(antes=antes.precio_cliente,
                                                                     despues=antes.precio_cliente, diferencia=0),
                aclaracion=Aclaracion(pregunta=e.pregunta or e.detalle, opciones=[]),
            )
        raise
    viaje.paradas = extraccion.limpiar_paradas(viaje.origen, viaje.paradas, viaje.destino)
    viaje.conversacion = [*viaje.conversacion, {
        **entrada, "operaciones": [o.model_dump(mode="json", exclude_none=True) for o in correccion.operaciones]}]
    viaje.actualizado = ahora()
    sesion.add(viaje)
    sesion.commit()

    cambio_ruta = cot is None or _clave_ruta(viaje) != ruta_antes or efectos.get("camion", False)
    despues = cotizar(sesion, deps, viaje, recalcular_ruta=cambio_ruta, recalcular_diesel=efectos["estacion"])
    return RespuestaCorreccion(
        borrador=despues, cambios=_cambios(antes, despues),
        efecto_total=EfectoTotal(antes=antes.precio_cliente, despues=despues.precio_cliente,
                                 diferencia=despues.precio_cliente - antes.precio_cliente),
    )
