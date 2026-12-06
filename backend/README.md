# Backend de fletexible

## Requisitos

- Python 3.11 o más nuevo.
- Paquetes: `pip install -r requirements-dev.txt` (incluye `python-multipart`, que FastAPI necesita para recibir el audio).
- **ffmpeg** (trae `ffprobe`). Lo usa `/voz/transcribir` para medir cuánto dura el audio y rechazar los de menos de 0,5 s. Es opcional: sin él, `duracion_s` sale `null` y no se aplica ese mínimo; todo lo demás funciona.
  - Ubuntu/Debian/WSL: `sudo apt install ffmpeg`
  - macOS: `brew install ffmpeg`
  - Windows: `winget install Gyan.FFmpeg` y reabrir la terminal
  - Comprobar: `ffprobe -version`

## Voz: `POST /voz/transcribir`

`multipart/form-data` con el campo `audio`. Responde `{"texto": str, "duracion_s": float | null}`.

| Caso | Respuesta |
|---|---|
| Tipo fuera de webm, ogg, mp4, m4a, mpeg, wav | 415 «Ese formato de audio no lo puedo leer.» |
| Más de 10 MB (no se llama a Mistral) | 413 |
| Vacío o de menos de 0,5 s | 422, pregunta «No te escuché. ¿Me lo repites?» |
| Menos de 2 palabras con letras | 422 «Había mucho ruido.», pregunta «¿Me lo repites más cerca del teléfono?» |
| Mistral caído o sin responder en 30 s | 503 «Me quedé sin conexión.», pregunta «¿Lo intentamos de nuevo?» |

El audio no se guarda y los logs registran solo el largo del texto y la duración. Safari en iPhone graba `audio/mp4`, y se acepta.

Prueba con Voxtral de verdad y un audio del iPhone (gasta créditos):

```bash
.venv/bin/python scripts/probar_voz.py nota.m4a --palabras lucas,Quintero,Actros

## Vista de desarrollo del pipeline: `/dev`

Solo para validar las funcionalidades de punta a punta. No es la UI ni parte del contrato; se borra cuando exista `/borradores`.

```bash
.venv/bin/uvicorn app.main:app --port 8001   # desde backend/
```

Abre `http://localhost:8001/dev`: grabas un audio del guion y ves cada etapa en crudo.

| Etapa | Llamada | Qué usa |
| --- | --- | --- |
| Audio → texto | `POST /voz/transcribir` | Voxtral |
| Texto → JSON | `POST /dev/extraer` | `servicios/extraccion.py` (Mistral) |
| Investigación | `POST /dev/investigar` | Ruta (ORS), peajes (OSM + tabla), diésel (CNE) y valores típicos |
| Texto → voz | — | Pendiente; muestra el texto que diría |

Una etapa sin su clave responde `falta_clave` y las que dependen de ella, `depende`; nada se inventa. Claves en `backend/.env`: `MISTRAL_API_KEY`, `ORS_API_KEY`, `CNE_EMAIL` y `CNE_PASSWORD` (o `DIESEL_PRECIO_RESPALDO_CLP`). Al agregar una clave hay que reiniciar el servidor: se leen al arrancar.

## Extracción con LLM (`servicios/extraccion.py`)

Convierte lo que dictó el camionero en datos para calcular. Usa Mistral (chat con salida JSON) y solo la biblioteca estándar de Python.

| Función | Entrada | Salida |
| --- | --- | --- |
| `extraer_viaje(texto)` | Pedido dictado | `origen`, `paradas`, `destino`, `carga`, `cliente`, `incluye_retorno`, `fecha`, `requisitos`, `faltan` |
| `interpretar_correccion(texto, borrador)` | Corrección dictada y borrador actual | `cambios` (solo lo que cambia), `ambiguo`, `no_entendi` |
| `extraer_imprevistos(texto, cotizado)` | Relato del post viaje | `imprevistos` y `ajustes_reales` |

Los montos salen como enteros en CLP ("900 lucas" = 900000). Si Mistral falla, lanza `ErrorExtraccion` y el endpoint debe responder 502.

Cómo la usa el backend:
- `POST /borradores`: si `faltan` no está vacío, responde 422 con `campos`.
- `POST /borradores/{id}/corregir`: si `ambiguo` trae campos, se pregunta "¿a cuál?". Si `no_entendi` es true, responde 422 con `no_entendi`.

### Configuración

En el `.env` de la raíz del repo, que git ignora:

```
MISTRAL_API_KEY=...
MISTRAL_MODEL=mistral-small-latest   # opcional
```

### Pruebas

Desde `backend/`:

```bash
python3 -m unittest pruebas.test_extraccion   # sin red: normalización de respuestas
python3 pruebas/probar_extraccion.py          # contra Mistral, con frases de camionero
