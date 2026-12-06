"""Precio del diésel por estación desde la API de la CNE (Bencina en Línea), cruzado con la ruta.

Viene de spikes/cne_diesel.py con la misma lógica de normalizar, filtrar y cruzar con la ruta:
  1. POST /api/login con correo y contraseña -> token temporal (dura ~1 hora).
  2. GET /api/v4/estaciones -> todas las estaciones del país en una sola respuesta, que se
     guarda en memoria 6 horas (el límite de la CNE es de 60 consultas por minuto).
  3. Se queda con el diésel y descarta estaciones en mantención, precios fuera de rango
     (hay errores de tipeo, p. ej. $142/L) y precios sin actualizar hace más de `max_dias`.
  4. Deja solo las estaciones a `radio_km` de la polilínea y entrega la mediana como precio
     de referencia para multiplicar por los litros del viaje.

OJO: el esquema crudo de /api/v4/estaciones no está documentado en texto y el spike se escribió
sin poder consultarlo. `normalizar()` es tolerante a varios nombres de campo, y las pruebas usan
una fixture sintética (ver tests/fixtures/cne_estaciones_sintetico.json). Falta contrastarla con
una respuesta real.

Esto NO calcula el costo del viaje: combustible = round(distancia_km / rendimiento_km_l * precio)
es de calculo.py.
"""
from __future__ import annotations

import math
import statistics
import time
from datetime import datetime, timedelta
from typing import Any

import httpx

from ...errores import ErrorNegocio, servicio_no_disponible

BASE = "https://api.cne.cl/api"
CACHE_HORAS = 6
FUENTE = "Comisión Nacional de Energía, Bencina en Línea (api.cne.cl)"
# Rango razonable del diésel en Chile (pesos por litro). Fuera de esto es un error de tipeo de la estación.
PRECIO_MIN, PRECIO_MAX = 800, 3000
TIMEOUT = httpx.Timeout(60.0, connect=10.0)


class SinPrecioDiesel(LookupError):
    """No hay precios de diésel utilizables para esa ruta y antigüedad."""


# --------------------------------------------------------------------------- cliente

class ClienteCNE:
    """Login, descarga de estaciones y caché en memoria con TTL."""

    def __init__(self, email: str | None, password: str | None, http: httpx.Client | None = None,
                 base: str = BASE, ttl_horas: float = CACHE_HORAS):
        self.email, self.password = email, password
        self.http = http or httpx.Client()
        self.base = base
        self.ttl = ttl_horas * 3600
        self._estaciones: list | None = None
        self._bajadas_en = 0.0

    def _json(self, metodo: str, url: str, **kw) -> Any:
        try:
            r = self.http.request(metodo, url, timeout=TIMEOUT, **kw)
            r.raise_for_status()
            return r.json()
        except httpx.HTTPError as e:
            # No se registra el cuerpo enviado: lleva la contraseña.
            raise servicio_no_disponible("No pude traer el precio del diésel ahora.", "diesel_fallo") from e

    def obtener_token(self) -> str:
        if not self.email or not self.password:
            raise servicio_no_disponible("Me falta conectar el precio del diésel.", "diesel_sin_credenciales")
        res = self._json("POST", f"{self.base}/login", json={"email": self.email, "password": self.password},
                         headers={"Accept": "application/json"})
        # No se sabe cómo se llama la clave del token: se prueban las comunes, a primer y segundo nivel.
        for contenedor in (res, res.get("data") if isinstance(res.get("data"), dict) else {}):
            for k in ("token", "access_token", "accessToken"):
                if contenedor.get(k):
                    return contenedor[k]
        raise servicio_no_disponible("No pude traer el precio del diésel ahora.", "diesel_sin_token")

    def estaciones(self, refrescar: bool = False) -> list:
        if not refrescar and self._estaciones is not None and time.time() - self._bajadas_en < self.ttl:
            return self._estaciones
        res = self._json("GET", f"{self.base}/v4/estaciones",
                         headers={"Accept": "application/json", "Authorization": f"Bearer {self.obtener_token()}"})
        self._estaciones = extraer_lista(res)
        self._bajadas_en = time.time()
        return self._estaciones


# --------------------------------------------------------------------------- normalización (del spike)

def extraer_lista(res) -> list:
    if isinstance(res, list):
        return res
    for k in ("data", "estaciones", "results"):
        if isinstance(res.get(k), list):
            return res[k]
    raise servicio_no_disponible("No pude traer el precio del diésel ahora.", "diesel_respuesta_inesperada")


def primero(d: dict, *claves):
    """Primer valor no vacío entre varios nombres posibles de un campo."""
    for k in claves:
        if d.get(k) not in (None, ""):
            return d[k]
    return None


def numero(x) -> float | None:
    if x is None:
        return None
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def es_diesel(clave: str, p: dict) -> bool:
    nombre = str(primero(p, "nombre_combustible", "combustible", "nombre", "fuel") or "").lower()
    return str(clave).strip().upper() in ("DI", "DIESEL", "DIÉSEL") or "diesel" in nombre or "diésel" in nombre


def precios_de(est: dict) -> list[tuple[str, dict]]:
    """Los precios de una estación como pares (clave del combustible, detalle), venga como dict o lista."""
    p = primero(est, "precios", "prices", "combustibles")
    if isinstance(p, dict):
        return [(k, v) for k, v in p.items() if isinstance(v, dict)]
    if isinstance(p, list):
        return [(str(primero(v, "codigo", "codigo_combustible", "id") or ""), v) for v in p if isinstance(v, dict)]
    return []


def parse_fecha(p: dict) -> datetime | None:
    f = primero(p, "fecha_actualizacion", "fecha", "updated_at")
    h = primero(p, "hora_actualizacion", "hora")
    if not f:
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(f"{f} {h}" if h and fmt == "%Y-%m-%d %H:%M:%S" else str(f)[:len(fmt) + 2], fmt)
        except ValueError:
            continue
    return None


def normalizar(est: dict) -> list[dict]:
    """Una fila por (estación, tipo de atención) con el precio del diésel. Vacía si no vende diésel."""
    ub = est.get("ubicacion") if isinstance(est.get("ubicacion"), dict) else est
    dist = est.get("distribuidor") if isinstance(est.get("distribuidor"), dict) else {}
    base = {
        "codigo": primero(est, "codigo", "id", "stationCode"),
        "marca": primero(dist, "marca", "nombre") or primero(est, "marca", "distribuidor", "brand"),
        "region": primero(ub, "nombre_region", "region"),
        "comuna": primero(ub, "nombre_comuna", "comuna"),
        "direccion": primero(ub, "direccion", "address"),
        "lat": numero(primero(ub, "latitud", "latitude", "lat")),
        "lon": numero(primero(ub, "longitud", "longitude", "lon", "lng")),
        "en_mantencion": bool(primero(est, "en_mantencion", "mantencion", "inMaintenance")),
    }
    filas = []
    for clave, p in precios_de(est):
        if not es_diesel(clave, p):
            continue
        precio = numero(primero(p, "precio", "price"))
        if precio is None:
            continue
        filas.append({**base, "precio": precio,
                      "atencion": primero(p, "tipo_atencion", "atencion", "serviceType"),
                      "actualizado": parse_fecha(p)})
    return filas


def aceptable(f: dict, max_dias: int, ahora: datetime | None = None) -> bool:
    if f["en_mantencion"] or f["lat"] is None or f["lon"] is None:
        return False
    if not PRECIO_MIN <= f["precio"] <= PRECIO_MAX:
        return False
    if f["actualizado"] is None or (ahora or datetime.now()) - f["actualizado"] > timedelta(days=max_dias):
        return False
    return True


def xy(lat: float, lon: float, lat0: float) -> tuple[float, float]:
    """Metros sobre un plano local; suficiente para distancias de pocos km."""
    return math.radians(lon) * 6371000 * math.cos(math.radians(lat0)), math.radians(lat) * 6371000


def sobre_la_ruta(filas: list[dict], linea: list, radio_m: float) -> list[dict]:
    """Agrega km_ruta (donde la ruta pasa más cerca) y desvio_km; deja las que están dentro del radio."""
    lat0 = linea[len(linea) // 2][1]
    pts = [xy(c[1], c[0], lat0) for c in linea]
    acum = [0.0]
    for a, b in zip(pts, pts[1:]):
        acum.append(acum[-1] + math.dist(a, b))
    cerca = []
    for f in filas:
        # Cada estación se compara contra cada tramo solo si cae en el recuadro de la ruta, por rendimiento.
        x, y = xy(f["lat"], f["lon"], lat0)
        mejor, en = float("inf"), 0.0
        for i in range(len(pts) - 1):
            (x1, y1), (x2, y2) = pts[i], pts[i + 1]
            if min(x1, x2) - radio_m > x or x > max(x1, x2) + radio_m:
                continue
            if min(y1, y2) - radio_m > y or y > max(y1, y2) + radio_m:
                continue
            dx, dy = x2 - x1, y2 - y1
            t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
            d = math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))
            if d < mejor:
                mejor, en = d, acum[i] + t * math.hypot(dx, dy)
        if mejor <= radio_m:
            cerca.append({**f, "km_ruta": en / 1000, "desvio_km": mejor / 1000})
    return sorted(cerca, key=lambda f: f["km_ruta"])


def precio_diesel(estaciones: list, linea: list | None = None, radio_km: float = 3.0, max_dias: int = 14,
                  ahora: datetime | None = None) -> dict:
    """Precio de referencia del diésel a partir de la lista cruda de /api/v4/estaciones.

    linea: polilínea de la ruta como lista de [lon, lat] (lo que entrega ORS); None = todo el país.
    Devuelve {"precio_clp_litro": mediana, "min", "max", "n", "estaciones": [...], "fuente", "max_dias"}.
    Lanza SinPrecioDiesel si no queda ninguna estación utilizable.
    """
    buenas = [f for e in estaciones for f in normalizar(e) if aceptable(f, max_dias, ahora)]
    if linea:
        buenas = sobre_la_ruta(buenas, linea, radio_km * 1000)
    if not buenas:
        raise SinPrecioDiesel("Sin precios de diésel utilizables para esa ruta y antigüedad.")
    precios = [f["precio"] for f in buenas]
    return {"precio_clp_litro": round(statistics.median(precios)), "min": min(precios), "max": max(precios),
            "n": len(precios), "estaciones": buenas, "max_dias": max_dias, "fuente": FUENTE}


def precio_diesel_o_respaldo(cliente: ClienteCNE, linea: list, respaldo_clp: int | None, radio_km: float = 3.0,
                             max_dias: int = 14, ahora: datetime | None = None) -> dict:
    """Precio en vivo de la CNE o, si no se pudo, el de respaldo (DIESEL_PRECIO_RESPALDO_CLP).

    Devuelve {"precio_clp_litro", "origen" ("en_vivo" | "estimado"), "fuente", "aviso" (str | None)}.
    Sin precio en vivo ni respaldo, lanza SinPrecioDiesel: nadie inventa el número.
    """
    try:
        r = precio_diesel(cliente.estaciones(), linea, radio_km, max_dias, ahora)
        return {"precio_clp_litro": r["precio_clp_litro"], "origen": "en_vivo", "fuente": r["fuente"], "aviso": None}
    except (SinPrecioDiesel, ErrorNegocio) as e:
        if respaldo_clp is None:
            raise SinPrecioDiesel("No tengo el precio del diésel de hoy.") from e
        return {
            "precio_clp_litro": respaldo_clp,
            "origen": "estimado",
            "fuente": "Precio de respaldo del sistema (DIESEL_PRECIO_RESPALDO_CLP)",
            "aviso": f"No encontré el precio del diésel de hoy en tu ruta, usé ${respaldo_clp:,} por litro.".replace(",", "."),
        }



# --------------------------------------------------------------------------- precio para la cotización

AVISO_ESTACION_NO_ENCONTRADA = "No encontré esa estación en la ruta; usé el precio de la zona."
_PALABRAS_SUELTAS = {"de", "la", "el", "los", "las", "del", "en", "y", "ruta", "km", "calle", "av", "avenida", "camino"}


def _sin_tildes(texto: str) -> str:
    import unicodedata
    base = "".join(c for c in unicodedata.normalize("NFD", str(texto or "").lower()) if unicodedata.category(c) != "Mn")
    return " ".join(base.replace(".", " ").replace(",", " ").split())


def buscar_estacion(texto: str, estaciones: list[dict]) -> dict | None:
    """La estación de la ruta que el camionero nombró («la Copec de Los Vilos»), o None si no es clara.

    Mira marca, comuna y dirección. Si el texto nombra una marca, solo valen las de esa marca. Si
    queda más de una estación con precios distintos, no hay coincidencia clara.
    """
    t = f" {_sin_tildes(texto)} "
    marcas = {_sin_tildes(e["marca"]) for e in estaciones if e.get("marca")}
    marcas_dichas = {m for m in marcas if m and f" {m} " in t}

    def lugar_ok(e: dict) -> bool:
        comuna = _sin_tildes(e.get("comuna"))
        if comuna and f" {comuna} " in t:
            return True
        direccion = _sin_tildes(e.get("direccion"))
        if not direccion:
            return False
        if f" {direccion} " in t:
            return True
        fichas = {w for w in direccion.split() if w not in _PALABRAS_SUELTAS and len(w) > 2}
        return len(fichas & set(t.split())) >= 2

    candidatas = [e for e in estaciones if lugar_ok(e)]
    if marcas_dichas:
        candidatas = [e for e in candidatas if _sin_tildes(e.get("marca")) in marcas_dichas]
    if not candidatas:
        return None
    if len({e["precio"] for e in candidatas}) == 1:
        return candidatas[0]
    return None


def _describir_estacion(e: dict) -> str:
    lugar = ", ".join(x for x in (e.get("direccion"), e.get("comuna")) if x)
    fecha = f", actualizado {e['actualizado']:%Y-%m-%d}" if e.get("actualizado") else ""
    return f"CNE, {e.get('marca') or 'estación'} {lugar}{fecha}".replace("  ", " ").strip()


def resolver_precio_diesel(cliente: ClienteCNE, linea: list, respaldo_clp: int | None,
                           estacion_carga: str | None = None, radio_km: float = 3.0, max_dias: int = 14,
                           ahora: datetime | None = None) -> dict:
    """Precio del diésel para cotizar: estación dictada, mediana de la ruta o respaldo.

    Devuelve {"precio_clp_litro", "origen" ("dictado" | "en_vivo" | "estimado"), "fuente", "avisos"}.
    Sin precio en vivo ni respaldo lanza SinPrecioDiesel: nadie inventa el número.
    """
    try:
        r = precio_diesel(cliente.estaciones(), linea, radio_km, max_dias, ahora)
    except (SinPrecioDiesel, ErrorNegocio) as e:
        if respaldo_clp is None:
            raise SinPrecioDiesel("No tengo el precio del diésel de hoy.") from e
        avisos = [f"No encontré el precio del diésel de hoy en tu ruta, usé ${respaldo_clp:,} por litro.".replace(",", ".")]
        if estacion_carga:
            avisos.append(AVISO_ESTACION_NO_ENCONTRADA)
        return {"precio_clp_litro": respaldo_clp, "origen": "estimado",
                "fuente": "Precio de respaldo del sistema (DIESEL_PRECIO_RESPALDO_CLP)", "avisos": avisos}

    avisos: list[str] = []
    if estacion_carga:
        e = buscar_estacion(estacion_carga, r["estaciones"])
        if e is not None:
            return {"precio_clp_litro": round(e["precio"]), "origen": "dictado", "fuente": _describir_estacion(e),
                    "avisos": []}
        avisos.append(AVISO_ESTACION_NO_ENCONTRADA)
    return {"precio_clp_litro": r["precio_clp_litro"], "origen": "en_vivo",
            "fuente": f"CNE, mediana de {r['n']} estaciones a ≤{radio_km:g} km de la ruta", "avisos": avisos}
