"""POST /perfil/extraer: el camionero dicta su camión y cómo cobra; el backend propone un perfil.

El modelo solo extrae lo dicho (`ExtraccionPerfil`). Construir la propuesta, los valores típicos,
los orígenes, `faltantes` y la `pregunta` es código de aquí; no se guarda nada.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Literal, Optional

from pydantic import BaseModel, Field
from sqlmodel import Session

from ... import llm
from ...config import Config
from ...esquemas import Origen, OrigenCampo, TipoCalculo
from ...modelos import Camionero
from ...tipicos import Tipicos, cargar_tipicos
from .esquemas import CamionPerfil, Perfil, ReglaPerfil
from .montos import monto_esta_en_texto
from .servicio import CAMIONERO_ID, GLOBAL_CLAVES, cotizaciones_gratis_restantes

FUENTE_DICTADO = "Dictado por el camionero"

CLAVES_CONOCIDAS = [
    "viatico", "alojamiento", "mantencion", "neumaticos", "permiso_circulacion",
    "soap", "seguro_camion", "revision_tecnica", "chofer_extra",
]

SYSTEM = f"""Eres el oído de fletazo. Un camionero chileno te dicta su camión y cómo cobra; tú solo \
extractas lo que dijo.

Reglas:
1. Extrae solo lo que el camionero dijo. Nada inferido ni «típico»: lo que no dijo va en null (o no \
va en `reglas`). Si hay un perfil actual en el contexto, el texto es una corrección: extrae solo lo que \
cambia.
2. Convierte la jerga chilena a números: «lucas» son miles («50 lucas» = 50000); «palo» o «millón» = \
1000000 («medio palo» = 500000); hablando de margen, «un 35» o «35 por ciento» = 0.35.
3. Mapea cada concepto de costo a una de las claves conocidas: {", ".join(CLAVES_CONOCIDAS)}. Si el \
concepto no calza con ninguna, crea una clave nueva en snake_case sin tildes y dale `nombre` (como se \
lee en pantalla) y `tipo_calculo`. `tipo_calculo` es uno de: por_km, por_dia, por_noche, por_viaje, \
pct_subtotal (monto como fracción: 0.05 = 5 %), fijo_mes_prorrateado, fijo_anual_prorrateado.
4. En `reglas`, `accion` es «incluir» cuando cobra o corrige un monto («el viático son 60 lucas»), y \
«excluir» cuando dice que no lo cobra («no cobro alojamiento»). `monto` va en pesos, solo si lo dijo.
5. No inventes montos. Nunca calcules nada. Lo que cobra o quiere ganar («le saco 100 lucas por viaje», \
«cobro 1.500 el kilómetro», «unas 50 lucas diarias para vivir») no es un costo: no va en `reglas`. Solo \
cuenta como `margen_pct` si lo dijo como porcentaje; si no, déjalo en null.
6. Campos del camión: `camion_alias` (nombre corto que dice el camionero, como «el 3/4» o «la rampla»), \
marca, modelo, anio, ejes, rendimiento_cargado_km_l y rendimiento_vacio_km_l (kilómetros por litro, \
cargado o vacío), peso_bruto_t y altura_m. Del camionero: nombre, margen_pct (0.35 = 35 %) y \
horas_manejo_dia.
7. Si el camionero describe un camión nuevo o lo corrige («el 3/4», «el Volvo», «la rampla»), extrae \
`camion_alias` y los campos del camión; las reglas de ese dictado van al camión que describe. Las \
reglas globales del camionero (viático, alojamiento, chofer extra) van al camionero, no al camión."""


class ReglaExtraida(BaseModel):
    clave: str
    accion: Literal["incluir", "excluir"]
    monto: Optional[float] = None
    tipo_calculo: Optional[TipoCalculo] = None
    nombre: Optional[str] = None


class ExtraccionPerfil(BaseModel):
    nombre: Optional[str] = None
    camion_alias: Optional[str] = None
    marca: Optional[str] = None
    modelo: Optional[str] = None
    anio: Optional[int] = None
    ejes: Optional[int] = None
    margen_pct: Optional[float] = None
    horas_manejo_dia: Optional[float] = None
    rendimiento_cargado_km_l: Optional[float] = None
    rendimiento_vacio_km_l: Optional[float] = None
    peso_bruto_t: Optional[float] = None
    altura_m: Optional[float] = None
    reglas: Optional[list[ReglaExtraida]] = Field(default=None)


class SolicitudExtraccion(BaseModel):
    texto: str
    perfil_actual: Optional[Perfil] = None
    editando: bool = False  # true en la gestión de la flota: obliga a nombrar el camión que se cambia


class PropuestaPerfil(BaseModel):
    perfil: Perfil
    faltantes: list[str]
    pregunta: Optional[str] = None
    falta_camion: bool = False  # el dictado cambia algo de un camión pero no dijo cuál


_CAMPOS_CAMION = ("anio", "ejes", "rendimiento_cargado_km_l", "rendimiento_vacio_km_l", "peso_bruto_t", "altura_m")


def _toca_un_camion(ext: ExtraccionPerfil) -> bool:
    """El dictado cambia algo propio de un camión (no una regla global del camionero)."""
    if any(getattr(ext, c) is not None for c in _CAMPOS_CAMION):
        return True
    return any(_clave(e.clave) and _clave(e.clave) not in GLOBAL_CLAVES for e in (ext.reglas or []))


def _nombres_camiones(perfil: Perfil) -> list[str]:
    return [c.alias or " ".join(x for x in (c.marca, c.modelo) if x) or "sin apodo" for c in perfil.camiones]


def _clave(texto: str) -> str:
    sin = "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", sin).strip("_")


def _plano(texto: str | None) -> str:
    s = unicodedata.normalize("NFD", texto or "")
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").lower().split())


def perfil_inicial(tipicos: Tipicos) -> Perfil:
    """Perfil vacío con la precarga de tipicos.json: globales en `reglas`, las de camión en el principal."""
    def _regla(t) -> ReglaPerfil:
        return ReglaPerfil(
            clave=t.clave, nombre=t.nombre, tipo_calculo=t.tipo_calculo, monto=t.monto, min_dias=t.min_dias,
            activa_por_defecto=t.activa_por_defecto, origen=t.origen, fuente=t.fuente,
        )

    return Perfil(
        camiones=[CamionPerfil(es_principal=True, reglas=[_regla(t) for t in tipicos.reglas if t.clave not in GLOBAL_CLAVES])],
        reglas=[_regla(t) for t in tipicos.reglas if t.clave in GLOBAL_CLAVES],
    )


def _buscar_o_crear_camion(perfil: Perfil, ext: ExtraccionPerfil) -> CamionPerfil:
    alias = _plano(ext.camion_alias)
    if alias:
        for c in perfil.camiones:
            if _plano(c.alias) == alias:
                return c
    marca = _plano(ext.marca)
    modelo = _plano(ext.modelo)
    if marca or modelo:
        for c in perfil.camiones:
            if _plano(c.marca) == marca and (not modelo or _plano(c.modelo) == modelo):
                return c
    # Un camión vacío (precarga de la primera vez) se reutiliza.
    for c in perfil.camiones:
        if not c.marca and not c.modelo and not c.alias and not c.ejes:
            return c
    nuevo = CamionPerfil(alias=ext.camion_alias, es_principal=not perfil.camiones)
    perfil.camiones.append(nuevo)
    return nuevo


def _aplicar_dictado(perfil: Perfil, ext: ExtraccionPerfil, texto: str) -> None:
    if ext.nombre:
        perfil.nombre = ext.nombre
    if ext.margen_pct is not None:
        perfil.margen_pct = ext.margen_pct
    if ext.horas_manejo_dia is not None:
        perfil.horas_manejo_dia = ext.horas_manejo_dia

    describe_camion = bool(ext.camion_alias or ext.marca or ext.modelo)
    camion: CamionPerfil | None = None
    if describe_camion:
        camion = _buscar_o_crear_camion(perfil, ext)
        if ext.camion_alias:
            camion.alias = ext.camion_alias
    foco = camion or next((c for c in perfil.camiones if c.es_principal), perfil.camiones[0] if perfil.camiones else None)
    if foco is not None:
        for campo in ("marca", "modelo", "anio", "ejes", "rendimiento_cargado_km_l", "rendimiento_vacio_km_l",
                      "peso_bruto_t", "altura_m"):
            valor = getattr(ext, campo)
            if valor is not None and valor != "":
                setattr(foco, campo, valor)
                foco.origenes[campo] = OrigenCampo(origen=Origen.dictado, fuente=FUENTE_DICTADO)

    for e in ext.reglas or []:
        clave = _clave(e.clave)
        if not clave:
            continue
        es_global = clave in GLOBAL_CLAVES
        destino = perfil.reglas if es_global else (foco.reglas if foco else [])
        por_clave = {r.clave: r for r in destino}
        regla = por_clave.get(clave)
        # El monto solo vale si sale del texto del camionero: el modelo no decide plata.
        monto = e.monto if e.monto is not None and monto_esta_en_texto(e.monto, texto) else None

        if e.accion == "excluir":
            if regla:  # se queda en la lista, inactiva, para activarla en un viaje
                regla.activa_por_defecto = False
            continue

        if regla is None:
            regla = ReglaPerfil(
                clave=clave, nombre=e.nombre or clave.replace("_", " ").capitalize(),
                tipo_calculo=e.tipo_calculo or TipoCalculo.por_viaje, origen=Origen.dictado, fuente=FUENTE_DICTADO,
            )
            destino.append(regla)
        regla.activa_por_defecto = True
        if e.tipo_calculo and e.tipo_calculo != regla.tipo_calculo:
            regla.tipo_calculo = e.tipo_calculo
        if monto is not None:
            regla.monto = monto
            regla.origen, regla.fuente = Origen.dictado, FUENTE_DICTADO


def _poner_tipico_de_rendimiento(perfil: Perfil, tipicos: Tipicos) -> None:
    t = tipicos.camion.get("rendimiento_cargado_km_l")
    if not t:
        return
    foco = next((c for c in perfil.camiones if c.es_principal), perfil.camiones[0] if perfil.camiones else None)
    if foco and foco.rendimiento_cargado_km_l is None:
        foco.rendimiento_cargado_km_l = t.valor
        foco.origenes["rendimiento_cargado_km_l"] = OrigenCampo(origen=t.origen, fuente=t.fuente)


def faltantes_y_pregunta(perfil: Perfil) -> tuple[list[str], Optional[str]]:
    """`faltantes`: lo indispensable para cotizar y lo que conviene tener; `pregunta`: lo más importante."""
    foco = next((c for c in perfil.camiones if c.es_principal), perfil.camiones[0] if perfil.camiones else None)
    falta_ejes = foco is None or foco.ejes is None
    falta_margen = perfil.margen_pct is None
    falta_horas = perfil.horas_manejo_dia is None
    sin_monto = [r for r in [*perfil.reglas, *(foco.reglas if foco else [])]
                 if r.activa_por_defecto and r.monto is None]

    faltantes = [
        *(["ejes"] if falta_ejes else []),
        *(["margen_pct"] if falta_margen else []),
        *(["horas_manejo_dia"] if falta_horas else []),
        *(["rendimiento_vacio_km_l"] if foco and foco.rendimiento_vacio_km_l is None else []),
        *[f"monto_{r.clave}" for r in sin_monto],
    ]

    if falta_ejes and falta_margen:
        pregunta = "¿Cuántos ejes tiene y cuánto margen le sacas?"
    elif falta_ejes:
        pregunta = "¿Cuántos ejes tiene tu camión?"
    elif falta_margen:
        # En porcentaje: «100 lucas por viaje» o «1.500 el kilómetro» no son un margen y no se guardan.
        pregunta = "¿Cuánto margen le sacas, en porcentaje? Por ejemplo, un 30 %."
    elif falta_horas:
        pregunta = "¿Cuántas horas manejas al día?"
    elif sin_monto:
        pregunta = f"¿Cuánto te sale {sin_monto[0].nombre}?"
    else:
        pregunta = None
    return faltantes, pregunta


def _contexto(perfil_actual: Optional[Perfil]) -> dict:
    contexto: dict = {"claves_conocidas": CLAVES_CONOCIDAS}
    if perfil_actual:
        contexto["perfil_actual"] = {
            "nombre": perfil_actual.nombre,
            "margen_pct": perfil_actual.margen_pct,
            "horas_manejo_dia": perfil_actual.horas_manejo_dia,
            "camiones": [
                {"alias": c.alias, "marca": c.marca, "modelo": c.modelo, "ejes": c.ejes,
                 "es_principal": c.es_principal,
                 "reglas": [
                     {"clave": r.clave, "nombre": r.nombre, "monto": r.monto, "activa": r.activa_por_defecto}
                     for r in c.reglas
                 ]}
                for c in perfil_actual.camiones
            ],
            "reglas": [
                {"clave": r.clave, "nombre": r.nombre, "monto": r.monto, "activa": r.activa_por_defecto}
                for r in perfil_actual.reglas
            ],
        }
    return contexto


def proponer_perfil(
    sesion: Session,
    config: Config,
    cliente: llm.ClienteLLM,
    texto: str,
    perfil_actual: Optional[Perfil],
    tipicos: Optional[Tipicos] = None,
    editando: bool = False,
) -> PropuestaPerfil:
    """Extrae del texto y arma la propuesta. No escribe en la base."""
    tipicos = tipicos or cargar_tipicos()
    ext = llm.extraer_json(SYSTEM, texto, ExtraccionPerfil, _contexto(perfil_actual), cliente=cliente, config=config)

    camionero = sesion.get(Camionero, CAMIONERO_ID)

    # Editando la flota, un cambio de un camión obliga a decir cuál: no se asume ninguno. No se
    # aplica nada hasta que el camionero diga el apodo; el dato queda en el cliente y se reenvía.
    identifica = bool(ext.camion_alias or ext.marca or ext.modelo)
    if editando and perfil_actual and not identifica and _toca_un_camion(ext):
        perfil = perfil_actual.model_copy(deep=True)
        perfil.suscrito = camionero.suscrito if camionero else False
        perfil.cotizaciones_gratis_restantes = cotizaciones_gratis_restantes(sesion, config)
        nombres = ", ".join(_nombres_camiones(perfil))
        pregunta = f"No dijiste el nombre del camión. Tienes: {nombres}. ¿Cuál?"
        return PropuestaPerfil(perfil=perfil, faltantes=[], pregunta=pregunta, falta_camion=True)

    perfil = perfil_actual.model_copy(deep=True) if perfil_actual else perfil_inicial(tipicos)
    _aplicar_dictado(perfil, ext, texto)
    _poner_tipico_de_rendimiento(perfil, tipicos)

    # Campos de solo lectura: siempre salen del servidor, no del cliente.
    perfil.suscrito = camionero.suscrito if camionero else False
    perfil.cotizaciones_gratis_restantes = cotizaciones_gratis_restantes(sesion, config)

    faltantes, pregunta = faltantes_y_pregunta(perfil)
    return PropuestaPerfil(perfil=perfil, faltantes=faltantes, pregunta=pregunta)
