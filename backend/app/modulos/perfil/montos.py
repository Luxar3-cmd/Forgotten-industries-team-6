"""Montos que realmente aparecen en lo que dijo el camionero.

El modelo solo extrae; nunca decide un monto. Antes de aceptar uno, `monto_esta_en_texto` revisa
que salga del texto, entendiendo la jerga: «50 lucas» = 50000, «sesenta mil» = 60000,
«medio palo» = 500000, «un 5» (porcentaje) = 0.05.
"""
from __future__ import annotations

import re
import unicodedata

_UNIDADES = {
    "cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14,
    "quince": 15, "dieciseis": 16, "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20,
    "veintiun": 21, "veintiuno": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24,
    "veinticinco": 25, "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29,
}
_DECENAS = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90}
_CENTENAS = {
    "cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300, "trescientas": 300,
    "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500, "quinientas": 500, "seiscientos": 600,
    "seiscientas": 600, "setecientos": 700, "setecientas": 700, "ochocientos": 800, "ochocientas": 800,
    "novecientos": 900, "novecientas": 900,
}
_MILES = {"mil", "luca", "lucas"}
_MILLONES = {"palo", "palos", "millon", "millones"}


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def _numeros_con_cifras(texto: str) -> set[float]:
    """«50.000», «50 lucas», «1,5 palos», «60 mil», «5 %»."""
    t = re.sub(r"(?<=\d)\.(?=\d{3}(?!\d))", "", texto)  # separador de miles
    t = re.sub(r"(?<=\d),(?=\d)", ".", t)  # coma decimal
    valores: set[float] = set()
    for numero, medida in re.findall(r"(\d+(?:\.\d+)?)\s*(lucas?|mil|palos?|millon(?:es)?|k)?\b", t):
        n = float(numero)
        valores.add(n)
        if medida in ("luca", "lucas", "mil", "k"):
            valores.add(n * 1_000)
        elif medida:
            valores.add(n * 1_000_000)
    return valores


def _numeros_con_palabras(texto: str) -> set[float]:
    """«sesenta mil», «doscientas cincuenta lucas», «medio palo»."""
    valores: set[float] = set()
    total = actual = 0
    hay = False
    medio = False

    def cerrar() -> None:
        nonlocal total, actual, hay, medio
        if hay:
            valores.add(float(total + actual))
        total = actual = 0
        hay = medio = False

    for palabra in re.findall(r"[a-zñ]+", texto):
        if palabra in ("medio", "media"):
            medio = hay = True
        elif palabra in _UNIDADES:
            actual += _UNIDADES[palabra]
            hay = True
        elif palabra in _DECENAS:
            actual += _DECENAS[palabra]
            hay = True
        elif palabra in _CENTENAS:
            actual += _CENTENAS[palabra]
            hay = True
        elif palabra in _MILES or palabra in _MILLONES:
            base = 1_000 if palabra in _MILES else 1_000_000
            if medio and not actual:
                total += base // 2
            else:
                total += (actual or 1) * base
            actual = 0
            hay = True
            if palabra in _MILLONES:
                cerrar()
        elif palabra == "y" and hay:
            continue  # «treinta y cinco»
        else:
            cerrar()
    cerrar()
    return valores


def montos_en_texto(texto: str) -> set[float]:
    t = _sin_tildes(texto)
    return _numeros_con_cifras(t) | _numeros_con_palabras(t)


def monto_esta_en_texto(monto: float, texto: str) -> bool:
    """True si `monto` sale del texto, tal cual o como porcentaje («un 5» -> 0.05)."""
    candidatos = montos_en_texto(texto)
    return any(abs(monto - c) < 1e-9 or abs(monto - c / 100) < 1e-9 for c in candidatos)
