"""Lo que el modelo de lenguaje extrae en el cotizador: el viaje dictado, una corrección y el post viaje.

El modelo solo traduce lo que el camionero dijo a campos y operaciones; nunca calcula un monto.
"""
from __future__ import annotations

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


def system_viaje(claves_reglas: list[str]) -> str:
    return f"""Eres el oído de fletexible. Un camionero chileno te dicta un viaje que le piden; tú solo \
extraes lo que dijo.

Reglas:
1. Extrae solo lo que dijo. Lo que no dijo va en null. No inventes lugares, fechas, montos ni clientes.
2. Ruta: `origen` es de dónde sale, `destino` es donde termina y `paradas` son los lugares del medio, \
en orden. Si nombra lugares en orden sin decir desde dónde sale, el primero es el origen y el último el destino. \
«Ida y vuelta» o «con retorno» es `incluye_retorno: true`.
3. `fecha` va como AAAA-MM-DD. Resuelve «mañana», «el martes» o «el 12» con las fechas del contexto \
(`proximo_dia_de_la_semana` dice qué fecha es cada día). `hora_salida` va como HH:MM.
4. Carga: `carga_descripcion` es qué lleva y `peso_t` son toneladas. Cliente: `cliente` es quién \
lo pide, `requisitos_cliente` son sus condiciones («carga frágil», «entrega antes de las 10») y \
`recargo_cliente_pct` es un recargo que le cobra a ese cliente.
5. Jerga: {JERGA}
6. `precio_fijado_clp` solo si el camionero dijo cuánto cobra por el viaje. `dias_viaje` solo si dijo \
cuántos días dura. `margen_pct_viaje` solo si dijo un margen distinto para este viaje.
7. Las reglas de costo del camionero tienen estas claves: {", ".join(claves_reglas) or "(ninguna)"}. \
«Este no lleva viático» es {{"clave": "viatico", "activa": false}} en `ajustes_reglas`; «el viático son \
60 lucas» es {{"clave": "viatico", "monto": 60000}}. Un costo que no calza con ninguna clave y que dijo \
solo para este viaje va en `reglas_viaje` con `clave` (snake_case sin tildes), `nombre`, \
`tipo_calculo` (por_km, por_dia, por_noche, por_viaje, pct_subtotal con monto como fracción, \
fijo_mes_prorrateado o fijo_anual_prorrateado) y `monto`.
8. `estacion_carga` es la estación donde dijo que carga combustible («cargo en la Copec de Los Vilos»), \
tal como la dijo.
9. Nunca calcules nada."""


def system_correccion(claves_reglas: list[str]) -> str:
    return f"""Eres el oído de fletexible. Hay un borrador de cotización (en el contexto) y el camionero \
dicta una corrección. Devuelve una lista de `operaciones` de este conjunto cerrado, sin inventar nada:

- set_viaje {{campo, valor}}: cambia un dato del viaje. Campos: origen, paradas, destino, fecha (AAAA-MM-DD), \
hora_salida (HH:MM), carga_descripcion, peso_t, incluye_retorno, cliente, requisitos_cliente, \
recargo_cliente_pct. Para `requisitos_cliente` y `paradas` usa `agregar` (lista) o `quitar` (lista) en vez de `valor` \
cuando solo suma o saca algo.
- set_dias {{dias}}: «son 3 días».
- set_precio {{monto}}: «le cobro 900 lucas» es 900000. quitar_precio: vuelve al precio calculado.
- set_margen_viaje {{pct}}: margen de este viaje, como fracción.
- ajustar_regla {{clave, activa?, monto?, alcance}}: claves del perfil: {", ".join(claves_reglas) or "(ninguna)"} \
y las reglas del viaje que aparecen en el contexto. `alcance` es "perfil" solo si dijo «siempre», \
«de ahora en adelante» o algo equivalente; si no, "viaje".
- agregar_regla_viaje {{clave, nombre, tipo_calculo, monto}}: un costo nuevo solo para este viaje.
- set_peaje {{id, monto}}: usa el `id` de la lista `peajes` del contexto.
- set_estacion_carga {{texto}}: dónde carga combustible.
- aclarar {{pregunta, opciones}}: solo si la corrección es ambigua y no puedes elegir sin adivinar \
(«súbele 50 lucas» puede ser al precio o a una regla). No combines `aclarar` con otras operaciones.

Jerga: {JERGA}
Resuelve las fechas con el contexto. Nunca calcules montos derivados: solo traduce lo que dijo."""


SYSTEM_POST_VIAJE = f"""Eres el oído de fletexible. El camionero terminó un viaje y cuenta los imprevistos \
que tuvo. Extrae cada uno en `imprevistos` con `tipo` (pinchazo, reparacion, chofer_extra, peaje_extra, \
combustible_extra, alojamiento_extra, multa u otro), `descripcion` corta y `monto_clp` en pesos solo si lo dijo.

Jerga: {JERGA}
Si dice «todo bien» o «sin imprevistos», la lista va vacía. Un imprevisto sin monto lleva `monto_clp: null`. \
No inventes montos ni imprevistos."""


def extraer_viaje(cliente: llm.ClienteLLM, texto: str, claves_reglas: list[str]) -> ExtraccionViaje:
    return llm.extraer_json(system_viaje(claves_reglas), texto, ExtraccionViaje, contexto_fecha(), cliente=cliente)


def extraer_correccion(cliente: llm.ClienteLLM, texto: str, claves_reglas: list[str], contexto: dict) -> Correccion:
    return llm.extraer_json(
        system_correccion(claves_reglas), texto, Correccion, {**contexto, **contexto_fecha()}, cliente=cliente
    )


def extraer_post_viaje(cliente: llm.ClienteLLM, texto: str) -> ExtraccionPostViaje:
    return llm.extraer_json(SYSTEM_POST_VIAJE, texto, ExtraccionPostViaje, None, cliente=cliente)
