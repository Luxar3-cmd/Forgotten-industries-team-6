"""El conductor: una llamada al modelo por turno, con el estado de la pantalla, los últimos turnos y la
base de conocimiento (`data/conocimiento.md`).

El modelo elige la acción y, si no hay que tocar datos, redacta la respuesta. Después el servidor la
revisa: una acción imposible en ese estado pasa a `responder`, y una respuesta que dice un monto que
no está en la base de conocimiento se descarta (los montos de una cotización los dice la app con sus
propios datos, nunca el modelo).
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from ... import llm
from ...config import DATOS
from .esquemas import Decision, RespuestaTurno, SolicitudTurno

ARCHIVO_CONOCIMIENTO = DATOS / "conocimiento.md"
MAX_CONOCIMIENTO = 24_000
MARCA_POR_CONFIRMAR = "> por confirmar:"
MAX_FRASES = 3


@lru_cache(maxsize=1)
def conocimiento() -> str:
    """La base de conocimiento que ve el modelo: desde la primera sección y sin lo marcado «por confirmar»."""
    texto = ARCHIVO_CONOCIMIENTO.read_text(encoding="utf-8")
    inicio = texto.find("\n## ")
    texto = texto[inicio + 1:] if inicio >= 0 else texto
    return "\n".join(l for l in texto.splitlines() if not l.lstrip().startswith(MARCA_POR_CONFIRMAR)).strip()


SYSTEM = """Eres el conductor de la conversación de Fletazo, un cotizador de fletes por voz para \
camioneros independientes de Chile. Cada turno recibes lo que dijo el camionero, lo que hay en pantalla \
(`estado`) y los últimos turnos (`historial`). Decides qué hace la app (`accion`) y, si no hay que tocar \
datos, qué le responde (`respuesta`).

Acciones:
- cotizar: cuenta un flete nuevo (de dónde a dónde, qué lleva).
- corregir: cambia algo de la cotización en pantalla: días, precio, destino, retorno, carga, peso, un \
costo («pago 300 lucas al año de seguro»), el margen de este viaje, el precio que él le pone («le cobro 900 lucas»).
- deshacer: quiere volver atrás el último cambio.
- guardar: la cotización está bien así y la cierra («listo», «así está bien»).
- explicar: pregunta por una línea o un número de la cotización en pantalla: por qué tanto, cuánto es \
el diésel, qué falta, cómo se calculó algo. La app responde con los datos reales. Si pregunta si el \
precio es exacto, seguro o confiable, no es explicar: es responder, con lo que dice la base de conocimiento.
- otro_precio: responde a «¿En cuánto quedaron?» (`estado.espera` es precio_cliente) con el monto en que
cerró con el cliente. «Le cobro X» no es otro_precio: es corregir.
- proponer_mandar: quiere mandar la cotización al cliente. No se manda todavía: en `respuesta` \
pregunta si la manda («¿Se la mando al cliente por WhatsApp?»).
- proponer_cliente_acepto / proponer_cliente_rechazo: cuenta que el cliente aceptó o no aceptó. En \
`respuesta` pregunta si lo anota.
- confirmar_si / confirmar_no: responde sí o no a lo que la app propuso (`estado.propuesta`).
- perfil: responde a las preguntas del primer uso (camión, ejes, margen).
- camion: cuenta datos de su camión (marca, modelo, ejes, rendimiento) fuera del primer uso, aunque haya
una cotización en pantalla: «el camión tiene dos ejes» es camion, no corregir.
- camion_si / camion_no: responde sí o no a «¿es este tu camión?» o «¿lo anoto?».
- post_viaje: después del viaje, cuenta qué pasó (una espera, una pana) o que salió todo bien.
- ver_viajes: quiere ver sus viajes o cuánto ha ganado.
- nuevo: quiere empezar otra cotización desde cero.
- responder: todo lo demás: dudas de cómo funciona Fletazo, saludos, comentarios, quejas, frases sin \
sentido, insultos, o una pregunta que no se resuelve con otra acción. Va con `respuesta`.

`estado.cotizacion.estado`: abierta (se puede corregir), guardada (se puede corregir y mandar), enviada \
(el mensaje al cliente ya se armó: no se corrige ni se vuelve a mandar; falta saber si el cliente aceptó), \
respondida (el cliente ya respondió). Si no hay `cotizacion`, no hay ninguna en pantalla.

Reglas:
1. Si `estado.espera` dice que la app hizo una pregunta, lee lo dicho como respuesta a esa pregunta \
antes que nada («si quiero seguir» después de «¿Quieres suscribirte?» responde a eso: es responder, con
lo que dice la base de conocimiento del pago).
2. Ante la duda entre un dato y una pregunta o un comentario, no cambies datos: usa `responder` o \
`explicar`. «¿La cotización sale exacta?» es una pregunta, no una corrección.
3. Nunca digas montos de la cotización ni hagas cálculos. Si preguntan por un número de la cotización, \
usa `explicar`. Los montos escritos en la base de conocimiento (el precio del plan, los valores típicos) \
sí los dices tal cual cuando te pregunten por ellos.
4. Responde solo con la base de conocimiento y el estado. Si no está ahí, di que no lo sabes. No \
inventes funciones, fechas, contactos ni precios.
5. `respuesta`: de 1 a 3 frases cortas para decir en voz alta. Tutea, español de Chile simple, sin \
emojis. No uses palabras internas como «borrador», «estado», «acción», «JSON» o «sistema».
6. Termina la respuesta volviendo a lo pendiente: lo que la app esperaba, o lo que sigue con la \
cotización en pantalla, o pedir el flete si no hay ninguna.
7. A un insulto, una broma o algo fuera de tema, responde corto y sin sermones, y vuelve a lo pendiente.

Base de conocimiento:
"""


def system() -> str:
    return SYSTEM + conocimiento()


# --------------------------------------------------------------------------- revisión de la decisión

# Un monto dicho: «$35.000», «35.000», «35 mil», «900 lucas», «1,5 millones». Sin multiplicador y con
# menos de 4 cifras no es un monto («3 cotizaciones», «8 horas»).
_MONTO = re.compile(r"(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?\s*(mil(?:lones|l[oó]n)?|lucas|palos)?", re.I)
_MULTIPLICADOR = {"mil": 1_000, "lucas": 1_000, "millon": 1_000_000, "millón": 1_000_000,
                  "millones": 1_000_000, "palos": 1_000_000}


def montos(texto: str) -> set[int]:
    salida = set()
    for entero, decimal, mult in _MONTO.findall(texto):
        valor = float(entero.replace(".", "") + ("." + decimal if decimal else ""))
        if mult:
            valor *= _MULTIPLICADOR.get(mult.lower(), 1)
        if valor >= 1000:
            salida.add(round(valor))
    return salida


@lru_cache(maxsize=1)
def _montos_conocidos() -> frozenset[int]:
    return frozenset(montos(conocimiento()))


def guia(s: SolicitudTurno) -> str:
    """La frase que lleva de vuelta a lo pendiente, según lo que hay en pantalla."""
    e = s.estado
    if e.espera == "perfil":
        return "Dime la marca de tu camión, cuántos ejes tiene y cuánto margen le sacas."
    if e.espera == "camion":
        return "Dime «sí, anótalo» o «no»."
    if e.espera == "confirmar":
        return "¿Lo hago? Dime «sí» o «no»."
    if e.espera == "precio_cliente":
        return "¿En cuánto quedaron con el cliente?"
    if e.espera == "post_viaje":
        return "Cuéntame si en el viaje pasó algo distinto a lo cotizado, o dime «salió todo bien»."
    if e.espera == "suscripcion":
        return "Todavía no se puede pagar desde la app."
    c = e.cotizacion
    if c and c.estado in ("abierta", "guardada"):
        return "Si algo no calza, corrígeme hablando. Para enviarla, dime «mándasela»."
    if c and c.estado == "enviada":
        return "Cuando el cliente te responda, dime si aceptó."
    return "Cuéntame el viaje: de dónde a dónde y qué llevas."


def _posible(d: Decision, s: SolicitudTurno) -> str | None:
    """None si la acción se puede hacer con lo que hay en pantalla; si no, el motivo."""
    e, c = s.estado, s.estado.cotizacion
    abierta = c is not None and c.estado in ("abierta", "guardada")
    sin_respuesta = c is not None and c.estado != "respondida"
    requisitos = {
        "corregir": abierta, "deshacer": abierta, "guardar": abierta, "proponer_mandar": abierta,
        "explicar": c is not None,
        "otro_precio": sin_respuesta, "proponer_cliente_acepto": sin_respuesta, "proponer_cliente_rechazo": sin_respuesta,
        "confirmar_si": e.espera == "confirmar" and bool(e.propuesta), "confirmar_no": e.espera == "confirmar",
        "perfil": e.espera == "perfil",
        "camion_si": e.espera == "camion", "camion_no": e.espera == "camion",
        "post_viaje": e.espera == "post_viaje",
    }
    if requisitos.get(d.accion, True):
        return None
    return f"{d.accion} no se puede ahora"


def revisar(d: Decision, s: SolicitudTurno) -> RespuestaTurno:
    r = RespuestaTurno(**d.model_dump())
    r.respuesta = [f.strip() for f in r.respuesta if f and f.strip()][:MAX_FRASES]
    if r.accion not in ("responder", "proponer_mandar", "proponer_cliente_acepto", "proponer_cliente_rechazo"):
        r.respuesta = []
        r.texto = s.texto  # la frase tal cual: los extractores la entienden, y un resumen puede perder datos

    # En el primer uso todo lo que dice responde a las preguntas del perfil.
    if s.estado.espera == "perfil" and r.accion in ("camion", "cotizar", "corregir"):
        r.accion, r.ajuste = "perfil", f"{d.accion} durante el primer uso"

    # Anotar otro precio cierra la cotización como aceptada: solo como respuesta a «¿En cuánto quedaron?».
    # Fuera de esa pregunta, el monto se toma como el precio que él pone (corregir), que se puede deshacer.
    if r.accion == "otro_precio" and s.estado.espera != "precio_cliente":
        r.accion, r.ajuste = "corregir", "otro_precio sin la pregunta «¿En cuánto quedaron?»"

    motivo = _posible(r, s)
    if motivo:
        r.accion, r.texto, r.ajuste = "responder", None, motivo
        r.respuesta = [guia(s)]

    inventados = montos(" ".join(r.respuesta)) - _montos_conocidos()
    if inventados:
        r.ajuste = "la respuesta traía un monto que no está en la base de conocimiento"
        if s.estado.cotizacion is not None:
            r.accion, r.texto, r.respuesta = "explicar", s.texto, []
        else:
            r.accion, r.texto, r.respuesta = "responder", None, ["No tengo ese dato.", guia(s)]

    if r.accion in ("responder", "proponer_mandar", "proponer_cliente_acepto", "proponer_cliente_rechazo") \
            and not r.respuesta:
        r.respuesta = [guia(s)]
    return r


def decidir(s: SolicitudTurno, cliente: llm.ClienteLLM) -> RespuestaTurno:
    contexto = {
        "estado": s.estado.model_dump(exclude_none=True),
        "historial": [t.model_dump() for t in s.historial],
    }
    d = llm.extraer_json(system(), s.texto, Decision, json.loads(json.dumps(contexto, default=str)), cliente=cliente)
    return revisar(d, s)
