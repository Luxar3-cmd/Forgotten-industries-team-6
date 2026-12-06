"""Lo que el modelo de lenguaje extrae en el cotizador: el viaje dictado, una corrección y el post viaje.

El modelo solo traduce lo que el camionero dijo a campos y operaciones; nunca calcula un monto.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Any

from ... import llm
from .esquemas import Correccion, ExtraccionPostViaje, ExtraccionViaje

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

JERGA = (
    "«lucas» son miles («50 lucas» = 50000; «900 lucas» = 900000), «palo» o «millón» = 1000000 "
    "(«medio palo» = 500000). Un porcentaje va como fracción (35 % = 0.35)."
)


def hoy_chile() -> date:
    """La fecha de hoy en Chile (América/Santiago); si el sistema no trae zonas horarias, UTC-3."""
    try:
        from zoneinfo import ZoneInfo

        return datetime.now(ZoneInfo("America/Santiago")).date()
    except Exception:  # noqa: BLE001  (sin tzdata)
        return datetime.now(timezone(timedelta(hours=-3))).date()


def contexto_fecha(hoy: date | None = None) -> dict[str, Any]:
    """Fecha de hoy y la fecha de cada día de la semana que viene, para que «el martes» no se adivine."""
    hoy = hoy or hoy_chile()
    proximos = {DIAS[(hoy + timedelta(days=i)).weekday()]: (hoy + timedelta(days=i)).isoformat() for i in range(1, 8)}
    return {"hoy": hoy.isoformat(), "dia_de_hoy": DIAS[hoy.weekday()], "proximo_dia_de_la_semana": proximos}


def _lista_camiones(camiones: list[dict] | None) -> str:
    if not camiones:
        return "(sin camiones)"
    return "; ".join(f"{c['alias'] or (c['marca'] + ' ' + c['modelo']).strip() or 'sin nombre'}" for c in camiones)


def system_viaje(claves_reglas: list[str], camiones: list[dict] | None = None) -> str:
    return f"""Eres el oído de fletazo. Un camionero chileno te dicta un viaje que le piden; tú solo \
extraes lo que dijo.

Reglas:
1. Extrae solo lo que dijo. Lo que no dijo va en null. No inventes lugares, fechas, montos ni clientes.
2. Ruta: `origen` es de dónde sale, `destino` es donde termina y `paradas` son los lugares del medio, \
en orden. Si nombra lugares en orden sin decir desde dónde sale, el primero es el origen y el último el destino. \
«Ida y vuelta» o «con retorno» es `incluye_retorno: true`. «Pasando por X» o «paso por X» es siempre una parada, \
nunca el origen ni el destino. «A X», «hasta X», «para X» o «pa X» es el destino. Si se corrige un lugar \
(«a Quintero, no, a Papudo», «perdón, es a Papudo»), queda solo el corregido: el anterior se descarta y no es \
parada. Solo son lugares las ciudades, comunas, puertos o direcciones: lo que lleva (cemento, fierro) es carga, \
nunca un lugar.
3. `fecha` va como AAAA-MM-DD. Resuelve «mañana», «el martes» o «el 12» con las fechas del contexto \
(`proximo_dia_de_la_semana` dice qué fecha es cada día). `hora_salida` va como HH:MM.
4. Carga: `carga_descripcion` es qué lleva y `peso_t` son toneladas. Cliente: `cliente` es quién \
lo pide, `requisitos_cliente` son sus condiciones («carga frágil», «entrega antes de las 10») y \
`recargo_cliente_pct` es un recargo que le cobra a ese cliente.
5. Jerga: {JERGA}
6. `precio_fijado_clp` solo si el camionero dijo cuánto le cobra al cliente por el viaje. Lo que quiere \
ganar o que le quede («200 lucas limpias», «que me queden 200 lucas») no es el precio: va en null. `dias_viaje` solo si dijo \
cuántos días dura. `margen_pct_viaje` solo si dijo un margen distinto para este viaje.
7. Las reglas de costo del camionero tienen estas claves: {", ".join(claves_reglas) or "(ninguna)"}. \
«Este no lleva viático» es {{"clave": "viatico", "activa": false}} en `ajustes_reglas`; «el viático son \
60 lucas» es {{"clave": "viatico", "monto": 60000}}. Un costo que no calza con ninguna clave y que dijo \
solo para este viaje va en `reglas_viaje` con `clave` (snake_case sin tildes), `nombre`, \
`tipo_calculo` (por_km, por_dia, por_noche, por_viaje, pct_subtotal con monto como fracción, \
fijo_mes_prorrateado o fijo_anual_prorrateado) y `monto`.
8. Camiones del camionero: {_lista_camiones(camiones)}. `camion_alias` es el nombre corto con qué \
camión es el viaje («con el 3/4», «la rampla», «el Volvo»): usa el alias o la marca/modelo de la lista, \
tal como lo dijo. Si no dijo con qué camión es, va en null. Si menciona más de un camión, usa el último \
que dijo.
9. `estacion_carga` es la estación donde dijo que carga combustible («cargo en la Copec de Los Vilos»), \
tal como la dijo.
10. Nunca calcules nada."""


def system_correccion(claves_reglas: list[str], camiones: list[dict] | None = None) -> str:
    return f"""Eres el oído de fletazo. Hay un borrador de cotización (en el contexto) y el camionero \
dicta una corrección. Devuelve una lista de `operaciones` de este conjunto cerrado, sin inventar nada:

Camiones del camionero: {_lista_camiones(camiones)}.

- set_viaje {{campo, valor}}: cambia un dato del viaje. Campos: origen, paradas, destino, fecha (AAAA-MM-DD), \
hora_salida (HH:MM), carga_descripcion, peso_t, incluye_retorno, cliente, requisitos_cliente, \
recargo_cliente_pct. Para `requisitos_cliente` y `paradas` usa `agregar` (lista) o `quitar` (lista) en vez de `valor` \
cuando solo suma o saca algo.
- set_dias {{dias}}: «son 3 días».
- set_precio {{monto}}: «le cobro 900 lucas» es 900000. quitar_precio: vuelve al precio calculado. \
Lo que quiere ganar o que le quede («200 lucas limpias», «que me queden 200») no es el precio: usa `aclarar` \
y pregunta si eso es lo que le cobra al cliente.
- set_margen_viaje {{pct}}: margen de este viaje, como fracción.
- ajustar_regla {{clave, activa?, monto?, alcance}}: claves del perfil: {", ".join(claves_reglas) or "(ninguna)"} \
y las reglas del viaje que aparecen en el contexto. `alcance` es "perfil" solo si dijo «siempre», \
«de ahora en adelante» o algo equivalente; si no, "viaje".
- agregar_regla_viaje {{clave, nombre, tipo_calculo, monto}}: un costo nuevo solo para este viaje.
- set_peaje {{id, monto}}: usa el `id` de la lista `peajes` del contexto.
- set_camion {{alias}}: «cambia al otro camión», «con la rampla», «usa el Volvo». Alias, marca o modelo \
del camión al que se cambia.
- set_estacion_carga {{texto}}: dónde carga combustible.
- aclarar {{pregunta, opciones}}: solo si la corrección es ambigua y no puedes elegir sin adivinar \
(«súbele 50 lucas» puede ser al precio o a una regla). No combines `aclarar` con otras operaciones. \
La `pregunta` se la dice la app en voz alta al camionero: una sola frase corta, en tú, en español chileno \
simple, y sin palabras internas como «borrador», «corrección», «operación» o «campo» \
(«¿Los 50 lucas se los sumo al precio o al peaje?»).

- Si cambia el destino («no, a Papudo», «al final es a Papudo»), es `set_viaje` de `destino`: el destino \
anterior se descarta y no pasa a ser parada.

Jerga: {JERGA}
Resuelve las fechas con el contexto. Nunca calcules montos derivados: solo traduce lo que dijo."""


SYSTEM_POST_VIAJE = f"""Eres el oído de fletazo. El camionero terminó un viaje y cuenta los imprevistos \
que tuvo. Extrae cada uno en `imprevistos` con `tipo` (pinchazo, reparacion, chofer_extra, peaje_extra, \
combustible_extra, alojamiento_extra, multa u otro), `descripcion` corta y `monto_clp` en pesos solo si lo dijo.

Jerga: {JERGA}
Si dice «todo bien» o «sin imprevistos», la lista va vacía. Un imprevisto sin monto lleva `monto_clp: null`. \
No inventes montos ni imprevistos."""


# --------------------------------------------------------------------------- arreglos deterministas
# Lo que el modelo suele equivocar y se puede corregir sin él: el día de la semana de la fecha y los
# lugares repetidos o de paso en la ruta.

def _plano(s: str | None) -> str:
    s = unicodedata.normalize("NFD", s or "")
    return " ".join("".join(c for c in s if unicodedata.category(c) != "Mn").lower().split())


DIAS_PLANOS = [_plano(d) for d in DIAS]


def ajustar_dia_semana(fecha: date | None, texto: str, hoy: date | None = None) -> date | None:
    """Si el camionero nombró un solo día de la semana y la fecha del modelo cae otro día, la mueve a
    la fecha con ese día más cercana a la del modelo, posterior a hoy. Con el número del día dicho
    («el sábado 13») o con dos días («el lunes no, el martes»), se respeta lo del modelo."""
    if fecha is None:
        return None
    t = re.sub(r"\bsanto domingo\b", " ", _plano(texto))
    nombrados = {i for i, d in enumerate(DIAS_PLANOS) if re.search(rf"\b{d}\b", t)}
    if len(nombrados) != 1 or re.search(rf"\b{fecha.day}\b", t):
        return fecha
    objetivo = nombrados.pop()
    if fecha.weekday() == objetivo:
        return fecha
    hoy = hoy or hoy_chile()
    candidatas = [fecha + timedelta(days=k) for k in range(-6, 7)]
    candidatas = [d for d in candidatas if d.weekday() == objetivo and d > hoy]
    return min(candidatas, key=lambda d: abs((d - fecha).days))


def _de_paso(texto: str, lugar: str) -> bool:
    """El lugar solo aparece como «pasando por X» o «paso por X»: no es el origen."""
    t, l = _plano(texto), _plano(lugar)
    if not l or l not in t:
        return False
    return all(re.search(r"\b(pasando|paso|pasar|pasamos|pasa) por (el |la )?$", t[: m.start()])
               for m in re.finditer(re.escape(l), t))


def limpiar_paradas(origen: str | None, paradas: list[str] | None, destino: str | None) -> list[str]:
    """Saca la parada final igual al destino y la inicial igual al origen («Quintero → Papudo → Papudo»)."""
    ps = [p for p in (paradas or []) if p and p.strip()]
    while ps and destino and _plano(ps[-1]) == _plano(destino):
        ps.pop()
    while ps and origen and _plano(ps[0]) == _plano(origen):
        ps.pop(0)
    return ps


def extraer_viaje(cliente: llm.ClienteLLM, texto: str, claves_reglas: list[str],
                  camiones: list[dict] | None = None) -> ExtraccionViaje:
    ext = llm.extraer_json(system_viaje(claves_reglas, camiones), texto, ExtraccionViaje, contexto_fecha(), cliente=cliente)
    ext.fecha = ajustar_dia_semana(ext.fecha, texto)
    if ext.origen and _de_paso(texto, ext.origen):
        # «pasando por Quintero, termino en Papudo»: Quintero es parada y falta de dónde sale.
        ext.paradas = [ext.origen, *(ext.paradas or [])]
        ext.origen = None
    if ext.paradas is not None:
        ext.paradas = limpiar_paradas(ext.origen, ext.paradas, ext.destino)
    return ext


def extraer_correccion(cliente: llm.ClienteLLM, texto: str, claves_reglas: list[str], contexto: dict,
                       camiones: list[dict] | None = None) -> Correccion:
    corr = llm.extraer_json(
        system_correccion(claves_reglas, camiones), texto, Correccion, {**contexto, **contexto_fecha()}, cliente=cliente
    )
    for op in corr.operaciones:
        if op.op == "set_viaje" and op.campo == "fecha" and isinstance(op.valor, str):
            try:
                op.valor = ajustar_dia_semana(date.fromisoformat(op.valor), texto).isoformat()
            except ValueError:
                pass
    return corr


def extraer_post_viaje(cliente: llm.ClienteLLM, texto: str) -> ExtraccionPostViaje:
    return llm.extraer_json(SYSTEM_POST_VIAJE, texto, ExtraccionPostViaje, None, cliente=cliente)
