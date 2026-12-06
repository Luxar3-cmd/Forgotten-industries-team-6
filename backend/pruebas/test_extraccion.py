"""Pruebas sin red de la normalización (lo que se hace con la respuesta de Mistral).

Correr desde backend/:  python3 -m unittest pruebas.test_extraccion
"""
import unittest

from servicios.extraccion import (
    monto_clp, normalizar_viaje, normalizar_correccion, normalizar_imprevistos,
)


class Montos(unittest.TestCase):
    def test_formatos(self):
        casos = {
            900000: 900000, "900.000": 900000, "$900.000": 900000, "900 lucas": 900000,
            "50 mil": 50000, "1 luca": 1000, "1,2 millones": 1200000, "2 palos": 2000000,
            45000.4: 45000, None: None, "nada": None, True: None, -5: None,
        }
        for entrada, esperado in casos.items():
            self.assertEqual(monto_clp(entrada), esperado, entrada)


class Viaje(unittest.TestCase):
    def test_completo(self):
        d = normalizar_viaje({"origen": "Santiago", "paradas": ["Quintero", ""], "destino": "Papudo",
                              "carga": "10 t", "cliente": "Rosa", "incluye_retorno": "true",
                              "fecha": "2026-12-11", "requisitos": ["frágil"]})
        self.assertEqual(d["paradas"], ["Quintero"])
        self.assertIs(d["incluye_retorno"], True)
        self.assertEqual(d["faltan"], [])

    def test_faltan_y_valores_malos(self):
        d = normalizar_viaje({"origen": " ", "destino": "Talca", "fecha": "el viernes", "paradas": "x"})
        self.assertEqual(d["faltan"], ["origen"])
        self.assertIsNone(d["fecha"])
        self.assertEqual(d["paradas"], [])
        self.assertIs(d["incluye_retorno"], True)  # por defecto cobra la vuelta


class Correccion(unittest.TestCase):
    def test_montos_y_dias(self):
        c = normalizar_correccion({"cambios": {"dias_viaje": "3", "precio_cliente": "900 lucas",
                                               "inventado": 1, "comida_dia": None}})
        self.assertEqual(c["cambios"], {"dias_viaje": 3, "precio_cliente": 900000})
        self.assertFalse(c["no_entendi"])

    def test_ambiguo_vacia_cambios(self):
        c = normalizar_correccion({"cambios": {"precio_cliente": 30000},
                                   "ambiguo": ["precio_cliente", "alojamiento_dia"]})
        self.assertEqual(c["cambios"], {})
        self.assertEqual(c["ambiguo"], ["precio_cliente", "alojamiento_dia"])
        self.assertFalse(c["no_entendi"])

    def test_sin_cambios_es_no_entendi(self):
        self.assertTrue(normalizar_correccion({"cambios": {}})["no_entendi"])
        self.assertTrue(normalizar_correccion({})["no_entendi"])


class Imprevistos(unittest.TestCase):
    def test_normaliza(self):
        r = normalizar_imprevistos({
            "imprevistos": [{"tipo": "pinchazo", "descripcion": "rueda trasera", "monto_clp": "45 lucas"},
                            {"tipo": "choque raro", "monto_clp": None}, "basura"],
            "ajustes_reales": {"diesel": 200000, "otra_cosa": 5, "peajes": "nada"},
        })
        self.assertEqual(r["imprevistos"][0], {"tipo": "pinchazo", "descripcion": "rueda trasera", "monto_clp": 45000})
        self.assertEqual(r["imprevistos"][1]["tipo"], "otro")
        self.assertEqual(len(r["imprevistos"]), 2)
        self.assertEqual(r["ajustes_reales"], {"diesel": 200000})


if __name__ == "__main__":
    unittest.main()
