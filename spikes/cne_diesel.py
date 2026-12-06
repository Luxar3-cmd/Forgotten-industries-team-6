#!/usr/bin/env python3
"""Precio del diésel por estación desde la API de la CNE (Bencina en Línea), cruzado con la ruta.

Uso:
    python3 spikes/cne_diesel.py                          # mediana de diésel por región
    python3 spikes/cne_diesel.py --ruta spikes/out/ruta_ors.geojson [--radio-km 3] [--max-dias 14]
    python3 spikes/cne_diesel.py --refrescar              # ignora el caché y vuelve a bajar todo
    python3 spikes/cne_diesel.py --crudo                  # solo baja y muestra la forma de la respuesta

Credenciales: CNE_EMAIL y CNE_PASSWORD (entorno o .env en la raíz, que está ignorado por git).
Se obtienen registrándose gratis en https://api.cne.cl/register. Nunca las pegues en el código.

Qué hace:
  1. POST /api/login con correo y contraseña -> token temporal (dura ~1 hora).
  2. GET /api/v4/estaciones -> todas las estaciones del país en una sola respuesta. Se guarda en
     spikes/out/cne_estaciones.json (ignorado por git) y se reutiliza 6 horas, para no pegarle a la API
     en cada prueba (el límite es de 60 consultas por minuto).
  3. Se queda con el diésel y descarta lo que no sirve para cotizar: estaciones en mantención, precios
     fuera de rango (hay errores de tipeo, p. ej. $142/L) y precios sin actualizar hace más de --max-dias.
  4. Con --ruta, deja solo las estaciones a --radio-km de la polilínea y entrega un precio de referencia
     (mediana) para multiplicar por los litros del viaje. Sin --ruta, resume por región.

OJO: el esquema crudo de /api/v4/estaciones no está documentado públicamente en texto y este spike se
escribió sin poder consultarlo (hacen falta credenciales). La normalización de `normalizar()` es tolerante
a varios nombres de campo, pero corre primero con --crudo y revisa que las estaciones salgan con
coordenadas y precio; si no, ajusta ahí.
"""
import argparse
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

BASE = "https://api.cne.cl/api"
RAIZ = Path(__file__).resolve().parent.parent
CACHE = RAIZ / "spikes" / "out" / "cne_estaciones.json"
CACHE_HORAS = 6
# Rango razonable del diésel en Chile (pesos por litro). Fuera de esto es un error de tipeo de la estación.
PRECIO_MIN, PRECIO_MAX = 800, 3000


def leer_env(nombre: str) -> str | None:
    valor = os.environ.get(nombre)
    env = RAIZ / ".env"
    if not valor and env.exists():
        for linea in env.read_text().splitlines():
            if linea.startswith(f"{nombre}="):
                valor = linea.split("=", 1)[1].strip().strip('"').strip("'")
    return valor


def llamar(url: str, cuerpo: dict | None = None, token: str | None = None) -> dict:
    headers = {"Accept": "application/json", "Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(url, data=datos, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        # No se imprime el cuerpo enviado: lleva la contraseña.
        sys.exit(f"HTTP {e.code} en {url}: {e.read().decode()[:300]}")


def obtener_token() -> str:
    correo, clave = leer_env("CNE_EMAIL"), leer_env("CNE_PASSWORD")
    if not correo or not clave:
        sys.exit("Faltan CNE_EMAIL y CNE_PASSWORD (entorno o .env). Regístrate en https://api.cne.cl/register.")
    res = llamar(f"{BASE}/login", {"email": correo, "password": clave})
    # No sé cómo se llama la clave del token: pruebo las comunes, a primer y segundo nivel.
    for contenedor in (res, res.get("data") if isinstance(res.get("data"), dict) else {}):
        for k in ("token", "access_token", "accessToken"):
            if contenedor.get(k):
                return contenedor[k]
    sys.exit(f"El login respondió, pero no encontré el token. Claves: {list(res.keys())}")


def bajar_estaciones(refrescar: bool) -> list:
    if not refrescar and CACHE.exists() and time.time() - CACHE.stat().st_mtime < CACHE_HORAS * 3600:
        return extraer_lista(json.loads(CACHE.read_text()))
    res = llamar(f"{BASE}/v4/estaciones", token=obtener_token())
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(res, ensure_ascii=False))
    return extraer_lista(res)


def extraer_lista(res) -> list:
    if isinstance(res, list):
        return res
    for k in ("data", "estaciones", "results"):
        if isinstance(res.get(k), list):
            return res[k]
    sys.exit(f"No encontré la lista de estaciones. Claves de la respuesta: {list(res.keys())}")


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
    lat = numero(primero(ub, "latitud", "latitude", "lat"))
    lon = numero(primero(ub, "longitud", "longitude", "lon", "lng"))
    base = {
        "codigo": primero(est, "codigo", "id", "stationCode"),
        "marca": primero(dist, "marca", "nombre") or primero(est, "marca", "distribuidor", "brand"),
        "region": primero(ub, "nombre_region", "region"),
        "comuna": primero(ub, "nombre_comuna", "comuna"),
        "direccion": primero(ub, "direccion", "address"),
        "lat": lat,
        "lon": lon,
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


def aceptable(f: dict, max_dias: int) -> bool:
    if f["en_mantencion"] or f["lat"] is None or f["lon"] is None:
        return False
    if not PRECIO_MIN <= f["precio"] <= PRECIO_MAX:
        return False
    if f["actualizado"] is None or datetime.now() - f["actualizado"] > timedelta(days=max_dias):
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


def cargar_linea(ruta: Path) -> list:
    g = json.loads(ruta.read_text())
    g = g["features"][0] if "features" in g else g
    return g["geometry"]["coordinates"]


def precio_diesel(linea: list | None = None, radio_km: float = 3.0, max_dias: int = 14,
                  refrescar: bool = False, estaciones: list | None = None) -> dict:
    """Contrato para el módulo de costos del backend (no depende de la CLI de abajo).

    linea: polilínea de la ruta como lista de [lon, lat] (lo que entrega ORS); None = todo el país.
    Devuelve {"precio_clp_litro": mediana, "min", "max", "n", "estaciones": [...], "fuente", "max_dias"}.
    Esto NO calcula el costo del viaje; eso es del módulo de costos del backend. Según el modelo de datos,
    Cotizacion.combustible (int, pesos) = round(Cotizacion.distancia_km / Camion.rendimiento_km_l
    * precio_clp_litro). Cada alternativa de ruta de la cotización (hasta 2) trae su propia polilínea, así que
    se llama una vez por alternativa. Al llevarlo al backend, lo que
    cambia es dónde vive el caché (aquí un archivo; allá, base de datos o memoria con TTL) y de dónde salen
    las credenciales; la lógica de normalizar/filtrar/cruzar con la ruta se puede mover tal cual.
    """
    # `estaciones`: la lista cruda de /api/v4/estaciones, si el backend ya la tiene en su propio caché.
    crudas = estaciones if estaciones is not None else bajar_estaciones(refrescar)
    buenas = [f for e in crudas for f in normalizar(e) if aceptable(f, max_dias)]
    if linea:
        buenas = sobre_la_ruta(buenas, linea, radio_km * 1000)
    if not buenas:
        raise LookupError("Sin precios de diésel utilizables para esa ruta y antigüedad.")
    precios = [f["precio"] for f in buenas]
    return {"precio_clp_litro": round(statistics.median(precios)), "min": min(precios), "max": max(precios),
            "n": len(precios), "estaciones": buenas, "max_dias": max_dias,
            "fuente": "Comisión Nacional de Energía, Bencina en Línea (api.cne.cl)"}


def resumen(precios: list[float], etiqueta: str) -> None:
    print(f"{etiqueta}: mediana ${statistics.median(precios):,.0f}/L, "
          f"mín ${min(precios):,.0f}, máx ${max(precios):,.0f} ({len(precios)} precios)")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ruta", type=Path, help="GeoJSON de la ruta (p. ej. spikes/out/ruta_ors.geojson)")
    ap.add_argument("--radio-km", type=float, default=3.0, help="distancia máxima a la ruta (por defecto 3)")
    ap.add_argument("--max-dias", type=int, default=14, help="antigüedad máxima del precio (por defecto 14)")
    ap.add_argument("--refrescar", action="store_true", help="ignora el caché")
    ap.add_argument("--crudo", action="store_true", help="solo muestra la forma de la respuesta")
    a = ap.parse_args()

    estaciones = bajar_estaciones(a.refrescar)
    print(f"{len(estaciones)} estaciones en la respuesta de la CNE.")
    if a.crudo:
        print("Primera estación, tal como llega:")
        print(json.dumps(estaciones[0], ensure_ascii=False, indent=2)[:3000])
        return

    todas = [f for e in estaciones for f in normalizar(e)]
    buenas = [f for f in todas if aceptable(f, a.max_dias)]
    print(f"{len(todas)} precios de diésel; {len(buenas)} utilizables "
          f"(sin mantención, ${PRECIO_MIN}-{PRECIO_MAX}/L, actualizados en los últimos {a.max_dias} días).")
    if not buenas:
        sys.exit("Ninguno utilizable: corre con --crudo y revisa los nombres de campo en normalizar().")

    if not a.ruta:
        por_region: dict[str, list[float]] = {}
        for f in buenas:
            por_region.setdefault(f["region"] or "?", []).append(f["precio"])
        for region, precios in sorted(por_region.items()):
            resumen(precios, f"  {region}")
        return

    cerca = sobre_la_ruta(buenas, cargar_linea(a.ruta), a.radio_km * 1000)
    if not cerca:
        sys.exit(f"Ninguna estación a menos de {a.radio_km} km de {a.ruta}.")
    print(f"\n  {'km':>6}  {'desvío':>6}  {'$/L':>6}  {'atención':10}  estación")
    for f in cerca:
        print(f"  {f['km_ruta']:6.1f}  {f['desvio_km']:5.1f}k  {f['precio']:6,.0f}  "
              f"{str(f['atencion'] or '-')[:10]:10}  {f['marca'] or '?'}, {f['direccion'] or '?'}, {f['comuna'] or '?'}")
    print()
    resumen([f["precio"] for f in cerca], f"Diésel a menos de {a.radio_km:g} km de la ruta")
    print("Precio de referencia para la cotización: la mediana. Es el precio reportado por las estaciones, "
          "no un promedio oficial.")


if __name__ == "__main__":
    main()
