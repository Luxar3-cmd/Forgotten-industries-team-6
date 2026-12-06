"""Evalúa el conductor de la conversación con Mistral de verdad (gasta créditos; no es un test).

Casos: frases reales de la bitácora de pruebas (web/.bitacora/2026-12-06.jsonl) y otras de dudas,
insultos, suscripción y confirmaciones. Para cada una imprime la acción, lo que respondería y los
milisegundos, y al final el porcentaje de acciones esperadas y la mediana de tiempo.

    cd backend && PYTHONPATH=. .venv/bin/python pruebas/conductor_casos.py

Criterio de aceptación: 90 % o más de acciones esperadas y mediana bajo 1,5 s.
"""
from __future__ import annotations

import statistics
import sys
import time

from app import llm
from app.config import Config
from app.modulos.conversacion import servicio
from app.modulos.conversacion.esquemas import SolicitudTurno

COT = {"origen": "Santiago", "destino": "Rancagua", "precio_cliente": 124000, "ganancia": 29183,
       "no_sumados": ["revisión técnica", "SOAP", "seguro del camión", "neumáticos"], "estado": "abierta"}
PERFIL = {"marca": "Mercedes-Benz", "modelo": "Actros", "ejes": 3, "margen_pct": 0.3}
CON_COT = {"cotizacion": COT, "perfil": PERFIL}
IA_COT = [{"quien": "camionero", "texto": "Un flete de Santiago a Rancagua mañana con fierro"},
          {"quien": "ia", "texto": "Son $124.000 para el cliente. Te quedan $29.183. Dime si quieres ajustar algo."}]

# (frase, estado, historial, acciones aceptadas)
CASOS = [
    # bitácora
    ("Y la cotización sale 100% o no.", CON_COT, IA_COT, {"responder", "explicar"}),  # explicar también lo responde (tema «exacto»)
    ("Bro, shut up.", CON_COT, IA_COT, {"responder"}),
    ("Eso sí, la parte... Es necesario que ya...", CON_COT, IA_COT, {"responder"}),
    ("La parte del cliente no sé qué tanto me convence. No, la parte de cuando tiráis la cotización, sale el "
     "cliente aceptado o no. Que más que nada era para que después tuvieras un seguimiento. En tus viajes a "
     "meter esa parte.", CON_COT, IA_COT, {"responder"}),
    ("Sí, el camión tiene dos ejes.", CON_COT, IA_COT, {"camion"}),
    ("si quiero seguir", {"espera": "suscripcion", "ultima_pregunta_ia": "¿Quieres suscribirte para seguir cotizando?"},
     [], {"responder"}),
    ("¿Cómo estás?", {}, [], {"responder"}),
    ("Me quedo a dormir allá, son dos días", CON_COT, IA_COT, {"corregir"}),
    ("no, a Rancagua", CON_COT, IA_COT, {"corregir"}),
    ("le cobro 200 lucas", CON_COT, IA_COT, {"corregir"}),
    ("Tengo que ir de Santiago a Puerto Varas.", {"perfil": PERFIL}, [], {"cotizar"}),
    # dudas de uso
    ("¿de dónde sacas el precio del diésel?", CON_COT, IA_COT, {"explicar", "responder"}),
    ("¿cuánto cuesta la app?", {}, [], {"responder"}),
    ("¿qué significa que no sumaste el SOAP?", CON_COT, IA_COT, {"explicar", "responder"}),
    ("¿por qué está tan caro?", CON_COT, IA_COT, {"explicar"}),
    ("¿me guardas el audio?", {}, [], {"responder"}),
    ("¿le puedo cotizar un viaje a Mendoza?", {}, [], {"responder"}),
    ("¿y tú me consigues clientes?", CON_COT, IA_COT, {"responder"}),
    # mandar y respuesta del cliente: se propone, no se ejecuta
    ("ya, mándasela al cliente no más", CON_COT, IA_COT, {"proponer_mandar"}),
    ("el cliente me dijo que sí, que le parece bien", CON_COT, IA_COT, {"proponer_cliente_acepto"}),
    ("sí, mándala", {**CON_COT, "espera": "confirmar", "propuesta": "mandar",
                     "ultima_pregunta_ia": "¿Se la mando al cliente por WhatsApp?"}, IA_COT, {"confirmar_si"}),
    ("no, espera, todavía no", {**CON_COT, "espera": "confirmar", "propuesta": "mandar",
                                "ultima_pregunta_ia": "¿Se la mando al cliente por WhatsApp?"}, IA_COT, {"confirmar_no"}),
    # otros estados
    ("tengo un Volvo de tres ejes y le saco un 25 por ciento", {"espera": "perfil"}, [], {"perfil"}),
    ("mi camión es un Scania de 3 ejes", {"espera": "perfil"}, [], {"perfil"}),
    ("tuve que esperar 4 horas en la descarga y pagué 20 lucas de estacionamiento", {"espera": "post_viaje"}, [],
     {"post_viaje"}),
    ("quedamos en 110 lucas", {**CON_COT, "espera": "precio_cliente", "ultima_pregunta_ia": "¿En cuánto quedaron?"},
     IA_COT, {"otro_precio"}),
    ("pago 250 lucas al año de SOAP", CON_COT, IA_COT, {"corregir"}),
    ("cuánto llevo ganado este mes", {}, [], {"ver_viajes"}),
    # vistos en la prueba de punta a punta
    ("¿cuánto cuesta la app?", CON_COT, IA_COT, {"responder"}),
    ("no, espera, todavía no", {"cotizacion": {**COT, "estado": "enviada"}, "perfil": PERFIL},
     IA_COT + [{"quien": "camionero", "texto": "ya, mándasela al cliente no más"},
               {"quien": "ia", "texto": "El mensaje está listo. Toca «Mandar por WhatsApp»."}], {"responder"}),
]


def main() -> int:
    config = Config.cargar()
    if not config.mistral_api_key:
        print("Falta MISTRAL_API_KEY en el .env")
        return 1
    cliente = llm.ClienteMistral(config)
    aciertos, tiempos = 0, []
    for frase, estado, historial, esperadas in CASOS:
        s = SolicitudTurno(texto=frase, estado=estado, historial=historial)
        t0 = time.perf_counter()
        try:
            r = servicio.decidir(s, cliente)
        except Exception as e:  # noqa: BLE001 - es un script de evaluación
            print(f"ERROR  {frase[:60]!r}: {e}")
            continue
        ms = (time.perf_counter() - t0) * 1000
        tiempos.append(ms)
        ok = r.accion in esperadas
        aciertos += ok
        print(f"{'ok ' if ok else 'MAL'} {ms:5.0f} ms  {r.accion:24} ← {frase[:70]!r}")
        for f in r.respuesta:
            print(f"{'':16}dice: {f}")
        if r.ajuste:
            print(f"{'':16}ajuste: {r.ajuste}")
        if not ok:
            print(f"{'':16}esperaba: {', '.join(sorted(esperadas))}")
    pct = aciertos / len(CASOS) * 100
    mediana = statistics.median(tiempos) if tiempos else float("nan")
    print(f"\n{aciertos}/{len(CASOS)} acciones esperadas ({pct:.0f} %), mediana {mediana:.0f} ms")
    return 0 if pct >= 90 and mediana < 1500 else 2


if __name__ == "__main__":
    sys.exit(main())
