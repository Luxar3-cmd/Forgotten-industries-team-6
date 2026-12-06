# Backend de fletazo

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
| Una sola palabra de respuesta («sí», «no», «dale», «ya», «listo»…) con `espera_respuesta=true` | 200: la app hizo una pregunta y eso es la respuesta. Sin ese campo, sigue siendo ruido |
| Mistral caído o sin responder en 30 s | 503 «Me quedé sin conexión.», pregunta «¿Lo intentamos de nuevo?» |

El audio no se guarda y los logs registran solo el largo del texto y la duración. Safari en iPhone graba `audio/mp4`, y se acepta.

Prueba con Voxtral de verdad y un audio del iPhone (gasta créditos):

```bash
.venv/bin/python scripts/probar_voz.py nota.m4a --palabras lucas,Quintero,Actros
```

## Voz: `POST /voz/hablar`

El camino inverso: recibe `{"texto": str}` y responde un MP3 (`audio/mpeg`) con la voz de la app. Usa `servicios/habla.py` (ElevenLabs, con caché en disco en `cache_voz/`), que lee `ELEVENLABS_API_KEY` y `ELEVENLABS_VOICE_ID` del entorno, del `.env` de la raíz o de `backend/.env`. Los montos se dicen en palabras («$ 900.000» se lee «900 mil pesos»).

Si la voz falla (sin clave, sin conexión) responde 502 con el código `voz_sin_audio`; la app de `web/` usa entonces la voz del navegador.

## Vista de desarrollo del pipeline: `/dev`

Solo para validar las funcionalidades de punta a punta. No es la UI ni parte del contrato; se borra cuando exista `/borradores`.

```bash
.venv/bin/uvicorn app.main:app --port 8001   # desde backend/
```

Abre `http://localhost:8001/dev`: dictas o escribes siguiendo el guion y ves cada respuesta del backend en crudo.

| Etapa | Llamada | Qué usa |
| --- | --- | --- |
| Perfil | `GET /perfil`, `POST /perfil/extraer`, `PUT /perfil` | Mistral y valores típicos |
| Audio → texto | `POST /voz/transcribir` | Voxtral |
| Texto → JSON | `POST /dev/extraer` | Las dos extracciones del repo, lado a lado: `app/modulos/cotizador/extraccion.py` (la que usa `/borradores`) y `servicios/extraccion.py` |
| Investigación y cálculo | `POST /borradores` | Ruta (ORS), peajes, diésel (CNE) y cálculo |
| Corrección | `POST /borradores/{id}/corregir` | Mistral y recálculo |
| Texto → voz | `POST /dev/hablar` | `servicios/habla.py` (ElevenLabs); responde el MP3 |

Lo propio de la vista es `/dev/extraer` y `/dev/hablar`; el resto son las rutas reales. Para la voz hacen falta `ELEVENLABS_API_KEY` y `ELEVENLABS_VOICE_ID`. Sin perfil, `/borradores` responde 409; sin `ORS_API_KEY`, 502 (`mapa_sin_clave`). Claves en `backend/.env`: `MISTRAL_API_KEY`, `ORS_API_KEY`, `CNE_EMAIL` y `CNE_PASSWORD` (o `DIESEL_PRECIO_RESPALDO_CLP`). Al agregar una clave hay que reiniciar el servidor: se leen al arrancar.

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

Servicios externos: ORS y Pelias en `api.heigit.org` (`ORS_API_KEY`), CNE (`CNE_EMAIL`, `CNE_PASSWORD`, o `DIESEL_PRECIO_RESPALDO_CLP`), peajes desde el volcado `data/overpass_chile.json` (se regenera con `scripts/bajar_overpass_chile.py`) y Mistral. Cada etapa de una cotización se mide y queda en el log `fletazo.cotizador`.

Validación con viajes reales: ver `tests/casos_reales/README.md` y `scripts/validar_casos.py`.

## Conductor de la conversación: `POST /conversacion/turno`

Decide qué hace la app con una frase que no es una orden clara, o qué le responde. No cambia nada: la app ejecuta la acción con los endpoints de siempre.

- **Entrada:** `{texto, estado, historial}`. `estado` es lo que hay en pantalla: qué respuesta espera la app (`espera`), la acción propuesta que espera un «sí» (`propuesta`), un resumen de la cotización y del perfil. `historial` son los últimos turnos; el servidor se queda con 6.
- **Salida:** `{accion, texto, respuesta, ajuste}`. `accion` es una de `cotizar`, `corregir`, `deshacer`, `guardar`, `explicar`, `otro_precio`, `proponer_mandar`, `proponer_cliente_acepto`, `proponer_cliente_rechazo`, `confirmar_si`, `confirmar_no`, `perfil`, `camion`, `camion_si`, `camion_no`, `post_viaje`, `ver_viajes`, `nuevo` o `responder`. `respuesta` (hasta 3 frases) solo va con `responder` y las `proponer_*`. `texto` es la frase tal cual.
- **Base de conocimiento:** `data/conocimiento.md`, con lo que el conductor sabe para responder dudas de uso (cómo calcula, de dónde salen los datos, el plan, qué no hace). Es un borrador para que el equipo lo revise: una línea que empieza con `> por confirmar:` no llega al modelo. Tope de 24.000 caracteres.
- **Revisión del servidor** (`app/modulos/conversacion/servicio.py`):
  - una acción imposible en ese estado pasa a `responder` con la guía de lo pendiente;
  - `otro_precio` fuera de la pregunta «¿En cuánto quedaron?» pasa a `corregir`, porque anotarlo cierra la cotización como aceptada;
  - una respuesta con un monto que no está en la base de conocimiento se descarta: con cotización pasa a `explicar`, que la app responde con sus datos.
- **Interruptor:** `CONDUCTOR_ACTIVO=0` lo apaga (503 `conductor_apagado`) y la app decide sola, como antes.
- **Evaluación con Mistral real** (gasta créditos): `PYTHONPATH=. .venv/bin/python pruebas/conductor_casos.py`. Pasa frases reales de la bitácora y otras de dudas, insultos y confirmaciones; el criterio es 90 % de acciones esperadas y una mediana bajo 1,5 s. El 6 de diciembre dio 28 de 29, con una mediana de 877 ms.

## Despliegue en Render

`render.yaml` (en la raíz del repo) levanta este backend en el plan gratis. Las claves (`MISTRAL_API_KEY`, `ORS_API_KEY`, `CNE_EMAIL`, `CNE_PASSWORD`, `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`) se cargan en el panel de Render. La base SQLite se borra en cada reinicio; al partir, `python -m scripts.sembrar_demo` carga el perfil de `data/perfil_demo.json` si la base no tiene uno. Sin la variable `COTIZACIONES_GRATIS`, se pueden aceptar 3 cotizaciones antes de pedir la suscripción.

## Migración de la base (flota de camiones)

La flota de camiones agregó `Camion.alias` y `ReglaCosto.camion_id`. `crear_tablas` usa
`SQLModel.metadata.create_all`, que **no altera** tablas existentes, así que la base de desarrollo
(`data/fletexible.db`) se **borró y se recrea** al arrancar (vía corta acordada en el contrato
`docs/prompts/CONTRATO-flota.md`). Si alguna vez hay datos reales que conservar, hay que migrar con un
script one-off (`ALTER TABLE reglacosto ADD COLUMN camion_id`), no con `create_all`.
