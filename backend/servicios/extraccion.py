"""Extracción con LLM: convierte lo que dijo el camionero en datos que el backend puede calcular.

Tres usos, uno por momento del flujo:
- extraer_viaje(texto): pedido nuevo -> origen, paradas, destino, carga, cliente, retorno, fecha.
- interpretar_correccion(texto, borrador): corrección dictada -> solo los campos que cambian.
- extraer_imprevistos(texto): post viaje -> imprevistos con monto y gastos reales distintos de lo cotizado.

Usa la API de chat de Mistral con salida JSON, sin dependencias (solo la biblioteca estándar).
La respuesta del modelo nunca se usa tal cual: pasa por normalizar_*(), que corrige tipos,
convierte montos a enteros en CLP y descarta lo que no corresponde.

La clave se lee de MISTRAL_API_KEY (entorno o archivo .env en la raíz del repo, ignorado por git).
Nunca la pegues en el código. El modelo se cambia con MISTRAL_MODEL.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

URL_CHAT = "https://api.mistral.ai/v1/chat/completions"
MODELO_POR_DEFECTO = "mistral-small-latest"
RAIZ = Path(__file__).resolve().parents[2]


class ErrorExtraccion(Exception):
    """Falló la llamada a Mistral o la respuesta no se pudo usar. El backend responde 502."""


# ---------------------------------------------------------------- configuración

def _leer_env(nombre: str) -> str | None:
    valor = os.environ.get(nombre)
    env = RAIZ / ".env"
    if not valor and env.exists():
        for linea in env.read_text().splitlines():
            if linea.startswith(nombre + "="):
                valor = linea.split("=", 1)[1].strip().strip('"').strip("'")
    return valor or None


def _clave() -> str:
    clave = _leer_env("MISTRAL_API_KEY")
    if not clave:
        raise ErrorExtraccion("Falta MISTRAL_API_KEY (entorno o .env en la raíz del repo).")
    return clave


# ---------------------------------------------------------------- llamada a Mistral

def _llamar_llm(sistema: str, usuario: str, intentos: int = 2) -> dict:
    """Pide una respuesta JSON a Mistral. Reintenta una vez si falla la red o el JSON viene mal."""
    cuerpo = {
        "model": _leer_env("MISTRAL_MODEL") or MODELO_POR_DEFECTO,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": sistema},
            {"role": "user", "content": usuario},
        ],
    }
    ultimo_error = "sin respuesta"
    for intento in range(intentos):
        req = urllib.request.Request(
            URL_CHAT,
            data=json.dumps(cuerpo).encode(),
            headers={
                "Authorization": f"Bearer {_clave()}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                res = json.load(r)
            contenido = res["choices"][0]["message"]["content"]
            return json.loads(contenido)
        except urllib.error.HTTPError as e:
            ultimo_error = f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}"
            if e.code in (400, 401, 403):
                break  # no sirve reintentar: la petición o la clave están mal
        except (urllib.error.URLError, TimeoutError) as e:
            ultimo_error = f"red: {e}"
        except (KeyError, IndexError, json.JSONDecodeError) as e:
            ultimo_error = f"respuesta no es JSON válido: {e}"
        if intento + 1 < intentos:
            time.sleep(1)
    raise ErrorExtraccion(f"Mistral no respondió bien ({ultimo_error}).")


# ---------------------------------------------------------------- ayudas de normalización

def _texto(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _lista_textos(v) -> list[str]:
    if not isinstance(v, list):
        return []
    return [s for s in (_texto(x) for x in v) if s]


def _bool(v, defecto=None):
    if isinstance(v, bool):
        return v
    if isinstance(v, str) and v.strip().lower() in ("true", "si", "sí"):
        return True
    if isinstance(v, str) and v.strip().lower() in ("false", "no"):
        return False
    return defecto


def monto_clp(v) -> int | None:
    """Convierte lo que venga a un entero en CLP: 900000, "900.000", "$900.000", "900 lucas", "900 mil"."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(round(v)) if v >= 0 else None
    s = str(v).lower().strip()
    m = re.search(r"(\d[\d.,]*)\s*(millones?|palos?|lucas?|mil|k)?", s)
    if not m:
        return None
    numero = m.group(1)
    # "1,5 millones" usa coma decimal; "900.000" usa punto de miles.
    if m.group(2) and re.search(r"millon|palo", m.group(2)):
        n = float(numero.replace(".", "").replace(",", "."))
        return int(round(n * 1_000_000))
    n = float(numero.replace(".", "").replace(",", "."))
    if m.group(2) in ("luca", "lucas", "mil", "k"):
        n *= 1000
    return int(round(n))


def _sin_articulo(s: str | None) -> str | None:
    if not s:
        return s
    return re.sub(r"^(la|el)\s+(?=[A-ZÁÉÍÓÚÑ])", "", s) or s


def _entero_positivo(v) -> int | None:
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


# ---------------------------------------------------------------- 1. pedido nuevo

SISTEMA_VIAJE = """Eres el asistente de un camionero independiente en Chile. Lees lo que dictó por voz \
(transcrito, puede traer errores) y sacas los datos del viaje que quiere cotizar.

Responde SOLO un objeto JSON con estas claves:
- "origen": ciudad o lugar de partida, o null si no lo dijo.
- "paradas": lista de lugares intermedios en orden ("pasando por", "con parada en"). [] si no hay.
- "destino": lugar final de entrega, o null si no lo dijo.
- "carga": qué y cuánto lleva, corto ("10 t", "3 toneladas de fierro", "carga seca"), o null.
- "cliente": nombre de la persona o empresa para quien es el flete, sin artículo ("pa la Rosa" -> "Rosa"), o null.
- "incluye_retorno": indica si hay que cobrarle al cliente el viaje de vuelta. Es false si dice \
"solo ida", "me quedo allá" o que trae carga de vuelta (otro cliente paga la vuelta). Es true si dice \
"vuelvo vacío" o no dice nada.
- "fecha": fecha del viaje en formato AAAA-MM-DD, o null. Para "mañana", "el viernes", etc., \
copia la fecha del calendario que te doy; no la calcules tú.
- "requisitos": lista de cosas que el cliente pidió considerar (frágil, factura, hora de entrega, \
medidas del portón, ayudante). [] si no hay.

Reglas:
- Escribe los lugares con mayúscula inicial y su tilde correcta (Concepción, Valparaíso, La Serena).
- Corrige errores evidentes de transcripción en nombres de ciudades chilenas ("la cerena" -> "La Serena").
- No inventes: si un dato no está, usa null o [].
- Si dice "de A a B", A es origen y B es destino."""


def extraer_viaje(texto: str, hoy: date | None = None) -> dict:
    """Texto del pedido -> datos del viaje normalizados, con 'faltan' para lo obligatorio que no está."""
    hoy = hoy or date.today()
    crudo = _llamar_llm(SISTEMA_VIAJE, f"{_calendario(hoy)}\n\nLo que dijo el camionero: «{texto}»")
    datos = normalizar_viaje(crudo)
    # Respaldos deterministas sobre el texto original, porque el modelo a veces rellena por su cuenta.
    if SOLO_IDA.search(texto):
        datos["incluye_retorno"] = False
    elif not HABLA_DE_VUELTA.search(texto):
        datos["incluye_retorno"] = True  # si no dijo nada de la vuelta, se cobra
    if datos["fecha"] and not HABLA_DE_FECHA.search(texto):
        datos["fecha"] = None  # no dijo cuándo: no se inventa
    return datos


DIAS_SEMANA = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
SOLO_IDA = re.compile(r"solo\s+(de\s+)?ida|sin\s+(la\s+)?vuelta|me\s+quedo\s+all[aá]|(traigo|tengo|vengo\s+con)\s+carga\s+de\s+vuelta|me\s+vengo\s+cargado", re.I)

HABLA_DE_VUELTA = re.compile(r"vuelta|\bida\b|regres|volver|vuelvo|quedo", re.I)
HABLA_DE_FECHA = re.compile(r"\bhoy\b|mañana|pasado|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|semana|\d{1,2}\s+de\s+\w+|\d{1,2}/\d{1,2}", re.I)


def _calendario(hoy: date) -> str:
    """Los próximos 14 días con su nombre, para que el modelo copie la fecha en vez de calcularla."""
    lineas = [f"Hoy es {DIAS_SEMANA[hoy.weekday()]} {hoy.isoformat()}. Calendario:"]
    for i in range(1, 15):
        d = hoy + timedelta(days=i)
        extra = " (mañana)" if i == 1 else " (pasado mañana)" if i == 2 else ""
        lineas.append(f"- {DIAS_SEMANA[d.weekday()]} {d.day}{extra}: {d.isoformat()}")
    return "\n".join(lineas)


def normalizar_viaje(crudo: dict) -> dict:
    fecha = _texto(crudo.get("fecha"))
    if fecha and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
        fecha = None
    datos = {
        "origen": _texto(crudo.get("origen")),
        "paradas": _lista_textos(crudo.get("paradas")),
        "destino": _texto(crudo.get("destino")),
        "carga": _texto(crudo.get("carga")),
        "cliente": _sin_articulo(_texto(crudo.get("cliente"))),
        "incluye_retorno": _bool(crudo.get("incluye_retorno"), True),
        "fecha": fecha,
        "requisitos": _lista_textos(crudo.get("requisitos")),
    }
    datos["faltan"] = [k for k in ("origen", "destino") if not datos[k]]
    return datos


# ---------------------------------------------------------------- 2. corrección

CAMPOS_CORREGIBLES = {
    "origen": "lugar de partida",
    "paradas": "lista completa de paradas intermedias",
    "destino": "lugar final",
    "carga": "qué y cuánto lleva",
    "cliente": "para quién es",
    "incluye_retorno": "true si cobra la vuelta, false si es solo ida",
    "dias_viaje": "días que dura el viaje (entero)",
    "precio_cliente": "precio total que le cobrará al cliente, en pesos (entero)",
    "alojamiento_dia": "costo de alojamiento por noche, en pesos (entero)",
    "comida_dia": "costo de comida por día, en pesos (entero)",
}

SISTEMA_CORRECCION = """Eres el asistente de un camionero independiente en Chile. Ya le propusiste una \
cotización y ahora te dicta por voz qué corregir. Tu trabajo es decir SOLO qué campos cambian.

Campos que se pueden cambiar:
{campos}

Responde SOLO un objeto JSON con:
- "cambios": objeto con únicamente los campos que el camionero quiere cambiar y su valor nuevo. \
Los montos van como número entero en pesos chilenos: "900 lucas" = 900000, "50 mil" = 50000, \
"1,2 millones" = 1200000.
- "ambiguo": si no queda claro a qué campo se refiere (por ejemplo "cámbialo a 30" y hay varios montos), \
lista de los nombres de campo posibles; si no, [].
- "no_entendi": true si lo que dijo no es una corrección de ningún campo; si no, false.

Reglas:
- "le cobro X", "sale X", "cobra X" -> precio_cliente.
- "son N días", "me demoro N días" -> dias_viaje.
- "vuelvo con carga", "solo ida" -> incluye_retorno false. "con la vuelta", "ida y vuelta" -> true.
- Si cambia una parada, devuelve la lista completa de paradas resultante.
- No incluyas campos que no mencionó, aunque te parezcan mal.
- Si hay ambigüedad, deja "cambios" vacío."""


def interpretar_correccion(texto: str, borrador: dict) -> dict:
    """Corrección dictada + borrador actual -> {'cambios', 'ambiguo', 'no_entendi'} normalizado."""
    campos = "\n".join(f"- {k}: {v}" for k, v in CAMPOS_CORREGIBLES.items())
    actual = _resumen_borrador(borrador)
    crudo = _llamar_llm(
        SISTEMA_CORRECCION.format(campos=campos),
        f"Cotización actual:\n{json.dumps(actual, ensure_ascii=False)}\n\nLo que dijo el camionero: «{texto}»",
    )
    return normalizar_correccion(crudo)


def _resumen_borrador(b: dict) -> dict:
    """Lo mínimo del borrador que el modelo necesita para entender la corrección."""
    d = b.get("datos", {})
    c = b.get("costos", {})
    valor = lambda x: x.get("valor") if isinstance(x, dict) else x
    return {
        "origen": d.get("origen"),
        "paradas": d.get("paradas", []),
        "destino": d.get("destino"),
        "carga": d.get("carga"),
        "cliente": d.get("cliente"),
        "incluye_retorno": d.get("incluye_retorno"),
        "dias_viaje": valor(d.get("dias_viaje")),
        "precio_cliente": valor(b.get("precio_cliente")),
        "alojamiento_total": valor(c.get("alojamiento")),
        "comida_total": valor(c.get("comida")),
    }


def normalizar_correccion(crudo: dict) -> dict:
    entrada = crudo.get("cambios") if isinstance(crudo.get("cambios"), dict) else {}
    cambios: dict = {}
    for k, v in entrada.items():
        if k not in CAMPOS_CORREGIBLES or v is None:
            continue
        if k in ("precio_cliente", "alojamiento_dia", "comida_dia"):
            v = monto_clp(v)
        elif k == "dias_viaje":
            v = _entero_positivo(v)
        elif k == "incluye_retorno":
            v = _bool(v)
        elif k == "paradas":
            v = _lista_textos(v) if isinstance(v, list) else None
        else:
            v = _texto(v)
        if v is not None:
            cambios[k] = v
    ambiguo = [k for k in _lista_textos(crudo.get("ambiguo")) if k in CAMPOS_CORREGIBLES]
    if ambiguo:
        cambios = {}
    no_entendi = bool(_bool(crudo.get("no_entendi"), False)) or (not cambios and not ambiguo)
    return {"cambios": cambios, "ambiguo": ambiguo, "no_entendi": no_entendi}


# ---------------------------------------------------------------- 3. post viaje

TIPOS_IMPREVISTO = ("pinchazo", "panne", "multa", "cambio_conductor", "peaje_extra", "espera", "otro")
AJUSTES = ("precio_cobrado", "diesel", "peajes", "alojamiento", "comida")

SISTEMA_IMPREVISTOS = f"""Eres el asistente de un camionero independiente en Chile. Terminó un viaje y te \
cuenta por voz qué pasó y cuánto gastó de verdad. Sacas los imprevistos y los gastos reales.

Responde SOLO un objeto JSON con:
- "imprevistos": lista de objetos {{"tipo", "descripcion", "monto_clp"}}. "tipo" es uno de: \
{", ".join(TIPOS_IMPREVISTO)}. "descripcion" es corta. "monto_clp" es entero en pesos.
- "ajustes_reales": objeto SOLO con los conceptos cuyo gasto real el camionero mencionó y que fueron \
distintos de lo cotizado: {", ".join(AJUSTES)}. Entero en pesos, gasto real total. "precio_cobrado" \
es lo que al final le pagó el cliente. Si no mencionó un concepto, no lo pongas.

Reglas:
- Montos: "45 lucas" = 45000, "20 mil" = 20000, "1,2 millones" = 1200000.
- Si dice que algo salió "X más caro" y te doy lo cotizado, suma X a lo cotizado para el gasto real.
- Un imprevisto sin monto lleva "monto_clp": null.
- No inventes imprevistos ni montos."""


def extraer_imprevistos(texto: str, cotizado: dict | None = None) -> dict:
    """Relato del post viaje -> {'imprevistos': [...], 'ajustes_reales': {...}} normalizado."""
    contexto = f"Lo cotizado era: {json.dumps(cotizado, ensure_ascii=False)}\n" if cotizado else ""
    crudo = _llamar_llm(SISTEMA_IMPREVISTOS, f"{contexto}Lo que dijo el camionero: «{texto}»")
    return normalizar_imprevistos(crudo, cotizado)


def normalizar_imprevistos(crudo: dict, cotizado: dict | None = None) -> dict:
    imprevistos = []
    for x in crudo.get("imprevistos") or []:
        if not isinstance(x, dict):
            continue
        tipo = _texto(x.get("tipo")) or "otro"
        imprevistos.append({
            "tipo": tipo if tipo in TIPOS_IMPREVISTO else "otro",
            "descripcion": _texto(x.get("descripcion")) or tipo,
            "monto_clp": monto_clp(x.get("monto_clp")),
        })
    entrada = crudo.get("ajustes_reales") if isinstance(crudo.get("ajustes_reales"), dict) else {}
    ajustes = {k: monto_clp(v) for k, v in entrada.items() if k in AJUSTES and monto_clp(v) is not None}
    # El modelo a veces repite lo cotizado: si no cambió, no es un ajuste.
    if cotizado:
        ajustes = {k: v for k, v in ajustes.items() if monto_clp(cotizado.get(k)) != v}
    return {"imprevistos": imprevistos, "ajustes_reales": ajustes}
