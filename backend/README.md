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
```

## Cotizador (prompt 03)

El modelo de lenguaje extrae; el código calcula. Ningún monto sale de Mistral. Todo vive en `app/modulos/cotizador/`.

| Endpoint | Qué hace |
|---|---|
| `POST /borradores` `{texto}` | Extrae el viaje, geocodifica, pide ruta (ida y retorno), peajes y diésel, calcula y guarda. 201 con el `Borrador`. 409 sin perfil; 422 sin origen o destino (no crea el viaje) o con un lugar que no encuentra (el viaje queda guardado y la respuesta trae su `id`). |
| `POST /borradores/{id}/corregir` `{texto}` | Operaciones de un conjunto cerrado (`Correccion`), recalcula y responde `borrador`, `cambios`, `efecto_total` y `aclaracion`. Solo reconsulta ORS si cambió origen, paradas, destino o retorno. 409 si el viaje ya no es borrador. |
| `POST /borradores/{id}/aceptar` | Freemium (402 desde la cotización 4 sin suscripción), mensaje para el cliente armado con plantilla y link de navegación. |
| `POST /viajes/{id}/respuesta-cliente` `{acepto}` | `aceptado` → `cliente_acepto` o `cliente_rechazo`. |
| `POST /viajes/{id}/post-viaje` `{texto}` | Imprevistos; el flete no cambia, se descuentan de la ganancia. 422 si falta un monto (no guarda nada). |
| `GET /viajes?estado=a,b` · `GET /viajes/{id}` | Historial y vista guardada (`borrador` o `dashboard`); no llaman a ORS, la CNE ni Mistral. |

Servicios externos: ORS y Pelias en `api.heigit.org` (`ORS_API_KEY`), CNE (`CNE_EMAIL`, `CNE_PASSWORD`, o `DIESEL_PRECIO_RESPALDO_CLP`), peajes desde el volcado `data/overpass_chile.json` (se regenera con `scripts/bajar_overpass_chile.py`) y Mistral. Cada etapa de una cotización se mide y queda en el log `fletexible.cotizador`.

Validación con viajes reales: ver `tests/casos_reales/README.md` y `scripts/validar_casos.py`.
