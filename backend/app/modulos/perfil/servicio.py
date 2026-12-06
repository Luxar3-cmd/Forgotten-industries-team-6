"""Leer y guardar el perfil del camionero (id 1) con su camión principal y sus reglas base."""
from __future__ import annotations

from sqlmodel import Session, col, func, select

from ...config import Config
from ...errores import ErrorNegocio, no_existe
from ...esquemas import EstadoViaje, TipoCalculo
from ...modelos import Camion, Camionero, ReglaCosto, Viaje
from .esquemas import CamionPerfil, Perfil, ReglaPerfil

CAMIONERO_ID = 1
PREGUNTA_PRIMER_USO = "Cuéntame de tu camión: marca, modelo, cuántos ejes y cuánto margen le sacas."


def _invalido(detalle: str) -> ErrorNegocio:
    return ErrorNegocio(422, detalle, "datos_invalidos")


def validar(perfil: Perfil) -> None:
    """Revisa lo que hay que tener para guardar. Lanza 422 con la voz de la marca."""
    ejes = perfil.camion.ejes
    if ejes is None or ejes < 2:
        raise _invalido("Un camión tiene al menos 2 ejes. ¿Cuántos tiene el tuyo?")
    margen = perfil.margen_pct
    if margen is None or not 0 <= margen < 3:
        raise _invalido("El margen va entre 0 y 3 (0.35 es un 35 %). ¿Cuánto le sacas?")
    horas = perfil.horas_manejo_dia
    if horas is None or not 1 <= horas <= 24:
        raise _invalido("Las horas de manejo al día van entre 1 y 24. ¿Cuántas manejas?")

    vistas: set[str] = set()
    for r in perfil.reglas:
        if r.clave in vistas:
            raise _invalido(f"La regla «{r.clave}» está repetida. Deja una sola.")
        vistas.add(r.clave)
        if r.monto is not None and r.monto < 0:
            raise _invalido(f"El monto de {r.nombre} no puede ser negativo.")
        if r.tipo_calculo == TipoCalculo.pct_subtotal and r.monto is not None and not 0 <= r.monto <= 1:
            raise _invalido(f"El porcentaje de {r.nombre} va entre 0 y 1 (0.05 es un 5 %).")


def cotizaciones_gratis_restantes(sesion: Session, config: Config) -> int:
    usadas = sesion.exec(
        select(func.count())
        .select_from(Viaje)
        .where(Viaje.camionero_id == CAMIONERO_ID, Viaje.estado != EstadoViaje.borrador)
    ).one()
    return max(0, config.cotizaciones_gratis - usadas)


def _reglas_del_perfil(sesion: Session) -> list[ReglaCosto]:
    return list(
        sesion.exec(
            select(ReglaCosto)
            .where(ReglaCosto.camionero_id == CAMIONERO_ID, col(ReglaCosto.viaje_id).is_(None))
            .order_by(col(ReglaCosto.id))
        )
    )


def _camion_principal(sesion: Session) -> Camion | None:
    return sesion.exec(
        select(Camion)
        .where(Camion.camionero_id == CAMIONERO_ID, Camion.es_principal == True)  # noqa: E712
        .order_by(col(Camion.id))
    ).first()


def obtener_perfil(sesion: Session, config: Config) -> Perfil:
    camionero = sesion.get(Camionero, CAMIONERO_ID)
    camion = _camion_principal(sesion) if camionero else None
    if camionero is None or camion is None:
        raise ErrorNegocio(404, "Todavía no sé nada de ti ni de tu camión.", "no_existe", PREGUNTA_PRIMER_USO)
    return Perfil(
        nombre=camionero.nombre,
        margen_pct=camionero.margen_pct,
        horas_manejo_dia=camionero.horas_manejo_dia,
        camion=CamionPerfil.model_validate(camion, from_attributes=True),
        reglas=[ReglaPerfil.model_validate(r, from_attributes=True) for r in _reglas_del_perfil(sesion)],
        cotizaciones_gratis_restantes=cotizaciones_gratis_restantes(sesion, config),
        suscrito=camionero.suscrito,
    )


def guardar_perfil(sesion: Session, config: Config, perfil: Perfil) -> Perfil:
    """Upsert del camionero 1 y su camión principal; reemplaza sus reglas base.

    Las reglas se emparejan por `clave`: las que ya existen se actualizan, las nuevas se crean y
    las que no vienen se borran. Solo se tocan las del perfil (`camionero_id`), nunca las de un viaje.
    """
    validar(perfil)

    camionero = sesion.get(Camionero, CAMIONERO_ID)
    if camionero is None:
        camionero = Camionero(id=CAMIONERO_ID, nombre="", margen_pct=0, horas_manejo_dia=0)
    camionero.nombre = perfil.nombre
    camionero.margen_pct = perfil.margen_pct  # type: ignore[assignment]  # validar() garantiza que no es None
    camionero.horas_manejo_dia = perfil.horas_manejo_dia  # type: ignore[assignment]
    sesion.add(camionero)
    sesion.flush()

    camion = _camion_principal(sesion) or Camion(camionero_id=CAMIONERO_ID, marca="", modelo="", ejes=0, es_principal=True)
    c = perfil.camion
    camion.marca, camion.modelo, camion.anio, camion.ejes = c.marca, c.modelo, c.anio, c.ejes  # type: ignore[assignment]
    camion.rendimiento_cargado_km_l = c.rendimiento_cargado_km_l
    camion.rendimiento_vacio_km_l = c.rendimiento_vacio_km_l
    camion.peso_bruto_t, camion.altura_m = c.peso_bruto_t, c.altura_m
    camion.origenes = {k: v.model_dump(mode="json") for k, v in c.origenes.items()}
    sesion.add(camion)

    existentes = {r.clave: r for r in _reglas_del_perfil(sesion)}
    nuevas = {r.clave for r in perfil.reglas}
    for clave, fila in existentes.items():
        if clave not in nuevas:
            sesion.delete(fila)
    for r in perfil.reglas:
        fila = existentes.get(r.clave) or ReglaCosto(camionero_id=CAMIONERO_ID, **r.model_dump(exclude={"id"}))
        for campo, valor in r.model_dump(exclude={"id"}).items():
            setattr(fila, campo, valor)
        sesion.add(fila)

    sesion.commit()
    return obtener_perfil(sesion, config)
