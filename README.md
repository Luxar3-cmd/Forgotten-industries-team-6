# Fletazo

**El camionero independiente cotiza su flete hablando.**

Hackathon, track **04 · Industrias Olvidadas**. Equipo 6.

Un camionero recibe un pedido mientras maneja. No puede parar a escribir, y cuando por fin saca la calculadora y suma peajes, diésel y viáticos, el viaje ya lo tomó otro. Fletazo le da la cotización en segundos, por voz:

> «Flete de Santiago a La Serena, tres toneladas, para el cliente Juan.»

La app arma la ruta, calcula los peajes según los ejes de su camión, el diésel a precio actualizado, los días de viaje, el alojamiento y la comida, y propone el precio para el cliente con su margen. Si algo no calza, se corrige hablando («son tres días y le cobro 900 lucas»). Con una frase le manda el precio al cliente por WhatsApp. Después del viaje cuenta los imprevistos (un pinchazo, un chofer de reemplazo) y ve su ganancia real.

## Qué hace

- **Cotiza por voz, de punta a punta:** voz → texto → datos del viaje → ruta → costos → precio. Ningún paso exige tocar la pantalla.
- **Corrige conversando:** días, precio, retorno, carga o destino. Muestra qué cambió y cómo mueve la ganancia.
- **Cada valor dice de dónde sale:** dictado por el camionero, en vivo (CNE), tabla (tarifas MOP), típico o calculado. El modelo de lenguaje solo entiende lo dicho; **todos los montos los calcula código determinista**.
- **Perfil por camionero:** su camión, rendimiento, ejes, margen y costos propios. Se dicta la primera vez.
- **Después del viaje:** imprevistos y ganancia real comparada con la cotizada.
- **Responde hablando:** la app dice en voz alta el total, la ganancia y lo que le falta.
- **Conversa:** entiende dudas, comentarios y frases que no son datos, responde con lo que sabe de la app (`backend/data/conocimiento.md`) y vuelve a lo pendiente. Antes de mandar al cliente o anotar su respuesta, pregunta.
- **Avisa el clima en la ruta:** si para el día del viaje se pronostica lluvia fuerte, nieve, tormenta, viento fuerte o niebla en algún tramo, lo avisa. No cambia los montos: el camionero decide si corrige los días.

## Cómo correrlo

Se necesitan dos terminales: el backend (Python) y la app (Node).

### 1. Claves

Crea un archivo `.env` en la raíz del repo. Git lo ignora: **nunca subas las claves**.

```
MISTRAL_API_KEY=...            # Voxtral (voz a texto) y extracción con LLM
ORS_API_KEY=...                # rutas y geocodificación (OpenRouteService)
CNE_EMAIL=...                  # precio del diésel (API de la CNE)
CNE_PASSWORD=...
DIESEL_PRECIO_RESPALDO_CLP=1150   # se usa si la CNE no responde
ELEVENLABS_API_KEY=...         # texto a voz
ELEVENLABS_VOICE_ID=...        # voz elegida (backend/pruebas/probar_habla.py voces)
```

### 2. Backend (Python 3.11 o superior)

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001
```

- Documentación de la API: http://localhost:8001/docs
- Vista de desarrollo del pipeline (audio, texto, JSON y cotización en crudo): http://localhost:8001/dev
- Opcional: `ffmpeg`, para rechazar audios de menos de medio segundo.

### 3. App (Node 20 o superior)

```bash
cd web
npm install
npm run dev        # http://localhost:5173
```

La app llama al backend por `/api` y Vite lo reenvía al puerto 8001.

### En el celular

El micrófono solo funciona en `localhost` o por HTTPS. Para probar en un teléfono, expón la app con un túnel de Cloudflare:

```bash
cloudflared tunnel --url http://localhost:5173
```

Abre en el celular la URL `*.trycloudflare.com` que entrega el comando.

## Arquitectura

```
Celular (web/, React)
   │  audio · texto · JSON
   ▼
Backend (backend/, FastAPI + SQLite)
   ├─ Voz ──────── Mistral Voxtral (voz → texto) · ElevenLabs (texto → voz)
   ├─ Extracción ─ Mistral (texto → JSON con lo dicho, nunca montos)
   ├─ Conductor ── Mistral (qué hacer con cada frase y qué responder, con la base de conocimiento)
   ├─ Ruta ─────── OpenRouteService (geocodificación y ruta para camión)
   ├─ Peajes ───── tarifas MOP 2026 por ejes, cruzadas con la ruta
   ├─ Diésel ───── API de la CNE (precio en estaciones de la ruta)
   ├─ Clima ────── Open-Meteo (pronóstico en 4 puntos de la ruta, solo avisos)
   └─ Cálculo ──── costos, margen y precio, en código determinista
```

| Endpoint | Qué hace |
| --- | --- |
| `POST /voz/transcribir` | Audio → texto |
| `POST /voz/hablar` | Texto → audio MP3 |
| `GET` · `PUT /perfil`, `POST /perfil/extraer` | Perfil del camionero y su camión, dictado |
| `POST /borradores` | Pedido dictado → cotización propuesta |
| `POST /borradores/{id}/corregir` | Corrección dictada → cotización recalculada |
| `POST /borradores/{id}/aceptar` | Cierra la cotización y arma el mensaje para el cliente |
| `POST /viajes/{id}/respuesta-cliente` | El cliente aceptó o rechazó |
| `POST /viajes/{id}/post-viaje` | Imprevistos → ganancia real |
| `GET /viajes`, `GET /viajes/{id}` | Historial y detalle |
| `POST /conversacion/turno` | Decide qué hace la app con una frase que no es una orden clara, o qué responde (dudas, comentarios) |

Estados del viaje: `borrador → aceptado → cliente_acepto | cliente_rechazo → terminado`.

Datos del clima: [Open-Meteo](https://open-meteo.com/), licencia CC BY 4.0. Su plan gratis es para uso no comercial; se apaga con `CLIMA=0` en el `.env`.

## Estructura del repo

| Carpeta | Qué tiene |
| --- | --- |
| `web/` | **La app**: interfaz conversacional en React + Vite, conectada al backend |
| `backend/` | API en FastAPI: voz, perfil, cotizador, datos de peajes y valores típicos, tests |
| `frontend/` | Versión anterior de la app, sin build. Queda como respaldo |
| `docs/identidad/` | Marca: nombre, colores, tipografía, logos y maquetas |
| `docs/ux/` | Wireframes, prototipo conversacional y matriz de pruebas |
| `docs/pivotes/` | Decisiones del equipo |
| `knowledge/` | Notas de la reunión del equipo y de la entrevista con un camionero |
| `spikes/` | Pruebas iniciales de ORS, peajes y CNE |

## Modelo de negocio

Suscripción freemium: **3 cotizaciones gratis** y después **$35.000 al mes con IVA**, menos que cuatro peajes de un camión de más de dos ejes. El camionero entrevistado dijo que pagaría entre 30 y 40 mil pesos al mes si pudiera cotizar en unos tres minutos.

## Limitaciones conocidas

- Un solo camionero, sin autenticación, y una ruta por cotización (sin rutas alternativas).
- Algunos valores típicos (revisión técnica, SOAP, seguro, neumáticos y alojamiento) todavía no tienen monto de referencia.
- La IA todavía no entiende algunas formas de expresar el margen, como «le saco 100 lucas por viaje». Ver `docs/ux/matriz-pruebas-conversacional.md`.
- Más detalles de la app en [`web/README.md`](web/README.md) y del backend en [`backend/README.md`](backend/README.md).

## Equipo y contribuciones

| Integrante | Aportes |
| --- | --- |
| **Agustín Venegas Fellenberg (Agus)** | Arquitectura general, modelo de dominio y contrato de la API (flujo de borradores que se corrigen por voz). Primera versión del frontend (`frontend/`). Extracción con LLM: prompts en español de Chile y script de prueba con frases de camionero. Texto a voz con ElevenLabs (`backend/servicios/habla.py`). Avisos de clima en la ruta con Open-Meteo. Cambio de nombre a Fletazo, README y pitch |
| **Pía Correa (Pía)** | Identidad de marca en `docs/identidad/`: nombre, logo y patente FLETAZO, colores, tipografía Overpass, voz y maquetas HTML de las pantallas (pedido, cotización, corregir hablando, post viaje, dashboard de ganancia real, estados vacíos), con los principios de interacción. Spikes de integración: ruta con ORS, precio del diésel de la CNE cruzado con la ruta y tarifas MOP de peajes (Autopista Central y Ruta 5 Norte hasta Antofagasta). Implementación de la base del backend que diseñó Giuseppe (FastAPI, SQLite y esquema de datos), y sobre ella voz a texto, perfil, cotizador (borradores, correcciones, aceptar, post viaje e historial), geocodificación que entiende la jerga de lugares («puerto de X», valpo, stgo, viña) y tests con tres perfiles de camión. Mapa de la ruta con Leaflet y OpenStreetMap en la cotización (`frontend/`). Post en LinkedIn sobre el proyecto: https://lnkd.in/p/dUEEemmb |
| **Nacho** | Entorno de trabajo del equipo con agentes: MCP de Croma, guía del repo (`CLAUDE.md`), puntos de control de pivote con la skill `pitch` y registro en `docs/pivotes/`, skills de specs versionadas y hook `git-sync` que avisa de commits remotos y posibles conflictos. Resúmenes de la reunión del equipo y de la llamada con el camionero (`knowledge/`). Vocabulario de Voxtral con lugares y jerga del camionero. Integración de las ramas de extracción, backend e identidad, y vista de desarrollo del pipeline en `/dev`. Wireframes de UX por pantalla. App conversacional en React + Vite (`web/`): la IA se presenta, dice qué entendió, qué cambió y qué falta, y explica cada línea con sus datos; confirmación del camión con foto de referencia de Wikimedia Commons; bitácora de pruebas; pantalla inicial y patente en el encabezado con la identidad de Pía; mapa llevado desde `frontend/`; indicador de que la app está pensando. Conductor de la conversación (`POST /conversacion/turno`) con base de conocimiento para responder dudas, comentarios y frases que no son datos, con su evaluación sobre Mistral. Ajustes al cotizador y al perfil (día de la semana, paradas repetidas, margen en porcentaje), peajes de la Ruta 68 y Costanera Norte y cobro de laterales solo si la ruta pasa por ellos. Despliegue del backend en Render y de la app en Vercel. Integración de la flota de camiones de Pepe con el conductor |
| **Pepe** | _Por completar_ |
