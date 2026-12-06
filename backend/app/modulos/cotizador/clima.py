"""Clima en la ruta: avisos con el pronóstico de Open-Meteo para el día del viaje.

Solo avisa ("Se pronostica lluvia fuerte cerca de Los Vilos"); nunca cambia montos ni días,
porque no hay datos validados de cuánto encarece el mal tiempo. El camionero decide si lo
corrige hablando ("súmale un día").

Toma 4 puntos repartidos en la polilínea de ida y pide el pronóstico diario de todos en una
sola llamada. Open-Meteo no pide clave; el plan gratis es para uso no comercial y pide citar
la fuente (CC BY 4.0). Si la consulta falla, tarda o la fecha está fuera de los 16 días de
pronóstico, no hay aviso y la cotización sigue igual.
"""
from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any, Callable

import httpx

log = logging.getLogger("fletazo.clima")

URL = "https://api.open-meteo.com/v1/forecast"
TIMEOUT = httpx.Timeout(4.0, connect=2.0)  # el clima no puede demorar la cotización
DIAS_PRONOSTICO = 16
PUNTOS = 4

# Umbrales diarios. Conservadores: avisan solo lo que de verdad cambia el viaje.
LLUVIA_FUERTE_MM = 15.0
VIENTO_FUERTE_KMH = 70.0
CODIGOS_TORMENTA = {95, 96, 99}
CODIGOS_NIEVE = {71, 73, 75, 77, 85, 86}
CODIGOS_NIEBLA = {45, 48}

ConsultaHTTP = Callable[[str, dict[str, Any]], Any]


def _consulta_real(url: str, params: dict[str, Any]) -> Any:
    r = httpx.get(url, params=params, timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def puntos_muestra(polilinea: list, n: int = PUNTOS) -> list[tuple[float, float]]:
    """n puntos (lat, lon) repartidos en la polilínea GeoJSON ([lon, lat]), incluidos los extremos."""
    coords = [c for c in polilinea if isinstance(c, (list, tuple)) and len(c) >= 2]
    if not coords:
        return []
    if len(coords) <= n:
        elegidos = coords
    else:
        paso = (len(coords) - 1) / (n - 1)
        elegidos = [coords[round(i * paso)] for i in range(n)]
    return [(round(float(c[1]), 3), round(float(c[0]), 3)) for c in elegidos]


def _lugar(i: int, total: int, origen: str | None, destino: str | None) -> str:
    if i == 0:
        return f"saliendo de {origen}" if origen else "al salir"
    if i == total - 1:
        return f"llegando a {destino}" if destino else "al llegar"
    return "a mitad de camino" if total <= 3 else ("en el primer tramo" if i == 1 else "en el último tramo")


def _fenomeno(dia: dict[str, Any]) -> str | None:
    """Lo más grave del día en un punto, o None si no hay nada que avisar."""
    codigo = dia.get("weather_code")
    lluvia = dia.get("precipitation_sum") or 0.0
    nieve = dia.get("snowfall_sum") or 0.0
    viento = dia.get("wind_gusts_10m_max") or 0.0
    if codigo in CODIGOS_TORMENTA:
        return "tormenta eléctrica"
    if nieve > 0 or codigo in CODIGOS_NIEVE:
        return "nieve"
    if lluvia >= LLUVIA_FUERTE_MM:
        return f"lluvia fuerte (unos {round(lluvia)} mm)"
    if viento >= VIENTO_FUERTE_KMH:
        return f"viento fuerte (ráfagas de {round(viento)} km/h)"
    if codigo in CODIGOS_NIEBLA:
        return "niebla"
    return None


def interpretar(respuesta: Any) -> list[dict[str, Any]]:
    """Normaliza la respuesta de Open-Meteo (un objeto por punto) a un día por punto."""
    lista = respuesta if isinstance(respuesta, list) else [respuesta]
    dias = []
    for r in lista:
        d = (r or {}).get("daily") or {}
        dia = {k: (v[0] if isinstance(v, list) and v else None) for k, v in d.items() if k != "time"}
        dias.append(dia)
    return dias


def avisos_clima(polilinea: list, fecha: date | None, origen: str | None = None, destino: str | None = None,
                 hoy: date | None = None, consultar: ConsultaHTTP | None = None) -> list[str]:
    """Avisos de clima para la ruta el día del viaje (hoy si no se dijo). Nunca lanza excepciones."""
    hoy = hoy or date.today()
    dia = fecha or hoy
    if dia < hoy or dia > hoy + timedelta(days=DIAS_PRONOSTICO - 1):
        return []
    puntos = puntos_muestra(polilinea)
    if not puntos:
        return []
    params = {
        "latitude": ",".join(str(p[0]) for p in puntos),
        "longitude": ",".join(str(p[1]) for p in puntos),
        "daily": "weather_code,precipitation_sum,snowfall_sum,wind_gusts_10m_max",
        "timezone": "America/Santiago",
        "start_date": dia.isoformat(),
        "end_date": dia.isoformat(),
    }
    try:
        dias = interpretar((consultar or _consulta_real)(URL, params))
    except Exception as e:  # red, timeout, JSON raro: sin clima, la cotización sigue
        log.info("sin pronóstico del clima: %s", e)
        return []

    cuando = "hoy" if dia == hoy else "mañana" if dia == hoy + timedelta(days=1) else f"el {dia.day}/{dia.month}"
    avisos: list[str] = []
    vistos: set[str] = set()
    for i, d in enumerate(dias[: len(puntos)]):
        fen = _fenomeno(d)
        if not fen or fen.split(" (")[0] in vistos:
            continue
        vistos.add(fen.split(" (")[0])
        avisos.append(f"Ojo: según Open-Meteo, se pronostica {fen} {_lugar(i, len(puntos), origen, destino)} "
                      f"{cuando}. Si te atrasa, corrige los días.")
    return avisos
