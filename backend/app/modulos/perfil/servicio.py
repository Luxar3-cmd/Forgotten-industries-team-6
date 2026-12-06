"""Leer y guardar el perfil del camionero (id 1): flota de camiones, reglas globales y reglas por camión.

Las reglas globales del camionero (viático, alojamiento, chofer extra) viven en `Perfil.reglas`;
las de cada camión (seguro, neumáticos, permiso, mantención, etc.) viven dentro de cada
`CamionPerfil.reglas`. Las reglas de un viaje (`ReglaCosto.viaje_id`) no pasan por aquí.
"""
from __future__ import annotations

from sqlmodel import Session, col, func, select

from ...config import Config
from ...errores import ErrorNegocio
from ...esquemas import EstadoViaje, Origen, TipoCalculo
from ...modelos import Camion, Camionero, ReglaCosto, Viaje
from .esquemas import CamionPerfil, Perfil, ReglaPerfil

CAMIONERO_ID = 1
PREGUNTA_PRIMER_USO = "Cuéntame de tu camión: marca, modelo, cuántos ejes y cuánto margen le sacas."

# Claves que viven en el camionero, no en un camión. Todo lo demás es de un camión.
GLOBAL_CLAVES = {"viatico", "alojamiento", "chofer_extra"}


def _plano(texto: str | None) -> str:
    import unicodedata
    return " ".join("".join(c for c in unicodedata.normalize("NFD", texto or "") if unicodedata.category(c) != "Mn").lower().split())


def _invalido(detalle: str) -> ErrorNegocio:
    return ErrorNegocio(422, detalle, "datos_invalidos")


def validar(perfil: Perfil) -> None:
    """Revisa lo que hay que tener para guardar. Lanza 422 con la voz de la marca."""
    if not perfil.camiones:
        raise _invalido("Necesito al menos un camión. ¿Cuál tienes?")
    for c in perfil.camiones:
        if c.ejes is None or c.ejes < 2:
            raise _invalido("Un camión tiene al menos 2 ejes. ¿Cuántos tiene el tuyo?")
    margen = perfil.margen_pct
    if margen is None or not 0 <= margen < 3:
        raise _invalido("El margen va entre 0 y 3 (0.35 es un 35 %). ¿Cuánto le sacas?")
    horas = perfil.horas_manejo_dia
    if horas is None or not 1 <= horas <= 24:
        raise _invalido("Las horas de manejo al día van entre 1 y 24. ¿Cuántas manejas?")

    def _revisar_reglas(reglas: list[ReglaPerfil], alcance: str) -> None:
        vistas: set[str] = set()
        for r in reglas:
            if r.clave in vistas:
                raise _invalido(f"La regla «{r.clave}» está repetida en {alcance}. Deja una sola.")
            vistas.add(r.clave)
            if r.monto is not None and r.monto < 0:
                raise _invalido(f"El monto de {r.nombre} no puede ser negativo.")
            if r.tipo_calculo == TipoCalculo.pct_subtotal and r.monto is not None and not 0 <= r.monto <= 1:
                raise _invalido(f"El porcentaje de {r.nombre} va entre 0 y 1 (0.05 es un 5 %).")

    _revisar_reglas(perfil.reglas, "el camionero")
    for c in perfil.camiones:
        _revisar_reglas(c.reglas, f"el camión «{c.alias or c.marca or c.modelo or 'sin nombre'}»")


def cotizaciones_gratis_restantes(sesion: Session, config: Config) -> int:
    usadas = sesion.exec(
        select(func.count())
        .select_from(Viaje)
        .where(Viaje.camionero_id == CAMIONERO_ID, Viaje.estado != EstadoViaje.borrador)
    ).one()
    return max(0, config.cotizaciones_gratis - usadas)


def _reglas_globales(sesion: Session) -> list[ReglaCosto]:
    return list(
        sesion.exec(
            select(ReglaCosto)
            .where(ReglaCosto.camionero_id == CAMIONERO_ID, col(ReglaCosto.viaje_id).is_(None), col(ReglaCosto.camion_id).is_(None))
            .order_by(col(ReglaCosto.id))
        )
    )


# Alias histórico: el cotizador y la vista dev lo usan para las reglas globales.
_reglas_del_perfil = _reglas_globales


def _reglas_del_camion(sesion: Session, camion_id: int) -> list[ReglaCosto]:
    return list(
        sesion.exec(
            select(ReglaCosto)
            .where(ReglaCosto.camion_id == camion_id, col(ReglaCosto.viaje_id).is_(None))
            .order_by(col(ReglaCosto.id))
        )
    )


def _camiones(sesion: Session) -> list[Camion]:
    return list(sesion.exec(select(Camion).where(Camion.camionero_id == CAMIONERO_ID).order_by(col(Camion.id))))


def _camion_principal(sesion: Session) -> Camion | None:
    return sesion.exec(
        select(Camion)
        .where(Camion.camionero_id == CAMIONERO_ID, Camion.es_principal == True)  # noqa: E712
        .order_by(col(Camion.id))
    ).first()


def _camion_perfil(sesion: Session, camion: Camion) -> CamionPerfil:
    return CamionPerfil(
        id=camion.id,
        alias=camion.alias,
        marca=camion.marca,
        modelo=camion.modelo,
        anio=camion.anio,
        ejes=camion.ejes,
        rendimiento_cargado_km_l=camion.rendimiento_cargado_km_l,
        rendimiento_vacio_km_l=camion.rendimiento_vacio_km_l,
        peso_bruto_t=camion.peso_bruto_t,
        altura_m=camion.altura_m,
        es_principal=camion.es_principal,
        origenes={k: v for k, v in (camion.origenes or {}).items()},
        reglas=[ReglaPerfil.model_validate(r, from_attributes=True) for r in _reglas_del_camion(sesion, camion.id)],
    )


def obtener_perfil(sesion: Session, config: Config) -> Perfil:
    camionero = sesion.get(Camionero, CAMIONERO_ID)
    camiones = _camiones(sesion) if camionero else []
    if camionero is None or not camiones:
        raise ErrorNegocio(404, "Todavía no sé nada de ti ni de tu camión.", "no_existe", PREGUNTA_PRIMER_USO)
    return Perfil(
        nombre=camionero.nombre,
        margen_pct=camionero.margen_pct,
        horas_manejo_dia=camionero.horas_manejo_dia,
        camiones=[_camion_perfil(sesion, c) for c in camiones],
        reglas=[ReglaPerfil.model_validate(r, from_attributes=True) for r in _reglas_globales(sesion)],
        cotizaciones_gratis_restantes=cotizaciones_gratis_restantes(sesion, config),
        suscrito=camionero.suscrito,
    )


def _guardar_reglas(sesion: Session, reglas: list[ReglaPerfil], existentes: dict, alcance_id: int | None) -> None:
    """Upsert de reglas por clave dentro de su alcance (global: alcance_id=None)."""
    nuevas = {r.clave for r in reglas}
    for clave, fila in existentes.items():
        if clave not in nuevas:
            sesion.delete(fila)
    for r in reglas:
        fila = existentes.get(r.clave)
        if fila is None:
            fila = ReglaCosto(camionero_id=CAMIONERO_ID if alcance_id is None else None,
                              camion_id=alcance_id,
                              clave=r.clave, nombre=r.nombre, tipo_calculo=r.tipo_calculo, origen=Origen.tipico.value)
        for campo, valor in r.model_dump(exclude={"id"}).items():
            setattr(fila, campo, valor)
        sesion.add(fila)


def _emparejar_camion(c: CamionPerfil, existentes: dict) -> Camion | None:
    """El camión del perfil (sin id) se empareja con el existente: por alias, por marca/modelo,
    o por un camión vacío (la precarga de la primera vez). Si no hay match, es nuevo."""
    t_alias = _plano(c.alias)
    if t_alias:
        for fila in existentes.values():
            if _plano(fila.alias) == t_alias:
                return fila
    t_marca, t_modelo = _plano(c.marca), _plano(c.modelo)
    if t_marca or t_modelo:
        for fila in existentes.values():
            if _plano(fila.marca) == t_marca and (not t_modelo or _plano(fila.modelo) == t_modelo):
                return fila
    for fila in existentes.values():
        if not fila.marca and not fila.modelo and not fila.alias and not fila.ejes:
            return fila
    return None


def guardar_perfil(sesion: Session, config: Config, perfil: Perfil) -> Perfil:
    """Upsert del camionero 1 y su flota de camiones; reemplaza sus reglas (globales y por camión).

    Los camiones se emparejan por `id`: los que no vienen se borran (y sus reglas). Las reglas se
    emparejan por `clave` dentro de su alcance: las que no vienen se borran, las nuevas se crean y
    las existentes se actualizan. Solo se tocan las del perfil; nunca las de un viaje.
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

    # Un solo principal: el primero marcado gana; si ninguno viene marcado, el primero se marca.
    principal_visto = False
    for c in perfil.camiones:
        if c.es_principal:
            if principal_visto:
                c.es_principal = False
            else:
                principal_visto = True
    if not principal_visto:
        perfil.camiones[0].es_principal = True

    existentes = {c.id: c for c in _camiones(sesion)}
    emparejados = []
    for c in perfil.camiones:
        fila = existentes.get(c.id) if c.id is not None else None
        if fila is None:
            fila = _emparejar_camion(c, existentes)
        emparejados.append((c, fila))
    enviados = {fila.id for _, fila in emparejados if fila is not None}
    for cid, fila in existentes.items():
        if cid in enviados:
            continue
        viajes = list(sesion.exec(select(Viaje).where(Viaje.camion_id == cid)))
        if viajes:
            raise _invalido("No puedo borrar un camión con viajes. Quítale los viajes primero.")
        for r in _reglas_del_camion(sesion, cid):
            sesion.delete(r)
        sesion.delete(fila)

    for c, fila in emparejados:
        if fila is None:
            fila = Camion(camionero_id=CAMIONERO_ID, marca="", modelo="", ejes=0, es_principal=False)
        fila.alias = c.alias
        fila.marca, fila.modelo, fila.anio, fila.ejes = c.marca, c.modelo, c.anio, c.ejes
        fila.rendimiento_cargado_km_l = c.rendimiento_cargado_km_l
        fila.rendimiento_vacio_km_l = c.rendimiento_vacio_km_l
        fila.peso_bruto_t, fila.altura_m = c.peso_bruto_t, c.altura_m
        fila.es_principal = c.es_principal
        fila.origenes = {k: v.model_dump(mode="json") for k, v in c.origenes.items()}
        sesion.add(fila)
        sesion.flush()
        _guardar_reglas(sesion, c.reglas, {r.clave: r for r in _reglas_del_camion(sesion, fila.id)}, fila.id)

    _guardar_reglas(sesion, perfil.reglas, {r.clave: r for r in _reglas_globales(sesion)}, None)

    sesion.commit()
    return obtener_perfil(sesion, config)
