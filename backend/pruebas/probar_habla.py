#!/usr/bin/env python3
"""Prueba de texto a voz con ElevenLabs.

Desde backend/, con ELEVENLABS_API_KEY en el entorno o en .env (raíz del repo):
    python3 pruebas/probar_habla.py voces    # lista las voces de la cuenta (primero las en español)
    python3 pruebas/probar_habla.py          # genera las frases de la demo en pruebas/salida_voz/

Para generar hace falta ELEVENLABS_VOICE_ID en el .env (sale de la lista de voces).
Los MP3 quedan en pruebas/salida_voz/ (ignorado por git) para escucharlos.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from servicios.habla import ErrorHabla, listar_voces, preparar_texto, sintetizar  # noqa: E402

# Frases que dice la app en la demo (voz de la marca: directo, de tú, sin "por favor").
FRASES = {
    "01-cotizacion": "Santiago a La Serena, ida y vuelta, 2 días: $ 727.000. Te quedan $ 188.700 de ganancia. ¿Lo fletamos?",
    "02-falta-dato": "Entendí el viaje, pero me falta de dónde sale. ¿Desde dónde partes?",
    "03-cambio": "Listo, son 3 días y le cobras $ 900.000. Tu ganancia sube a $ 276.700.",
    "04-ambiguo": "No sé a cuál te refieres. ¿El precio o el alojamiento?",
    "05-enviado": "Listo. Te dejé el mensaje para el cliente, mándalo por WhatsApp.",
}


def voces():
    try:
        lista = listar_voces()
    except ErrorHabla as e:
        print(f"✗ {e}")
        if "voices_read" in str(e):
            print("\nLa key no tiene permiso para listar voces. Dos opciones:")
            print("  1. En elevenlabs.io/app/settings/api-keys edita la key y activa Voices: Read.")
            print("  2. Elige la voz en la web (Voices / Voice Library), copia su Voice ID y ponlo")
            print("     en ELEVENLABS_VOICE_ID del .env. Para generar audio basta el permiso de Text to Speech.")
        return
    def es_espanol(v):
        texto = " ".join(str(x or "") for x in (v["acento"], v["idioma"], v["nombre"])).lower()
        return any(p in texto for p in ("spanish", "español", "latin", "chile", "mexic", "argent"))
    lista.sort(key=lambda v: not es_espanol(v))
    for v in lista:
        print(f"{v['voice_id']}  {v['nombre']:<22} {v['genero'] or '':<8} {v['acento'] or '':<16} {v['idioma'] or ''} {v['uso'] or ''}")
    print(f"\n{len(lista)} voces. Copia un voice_id en ELEVENLABS_VOICE_ID del .env.")
    print("Las voces multilingües hablan español aunque digan otro acento: pruébalas.")


def generar():
    salida = Path(__file__).resolve().parent / "salida_voz"
    salida.mkdir(exist_ok=True)
    for nombre, frase in FRASES.items():
        try:
            audio = sintetizar(frase)
        except ErrorHabla as e:
            print(f"✗ {nombre}: {e}")
            return
        (salida / f"{nombre}.mp3").write_bytes(audio)
        print(f"✓ {nombre}.mp3  «{preparar_texto(frase)}»")
    print(f"\nEscúchalos en {salida}")


if __name__ == "__main__":
    voces() if len(sys.argv) > 1 and sys.argv[1] == "voces" else generar()
