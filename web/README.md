# App conversacional de Fletazo (`web/`)

La app para cotizar un flete hablando: una sola tarjeta viva que se llena, se corrige y se guarda con la voz. Es la implementación real del diseño de `docs/ux/demo-cotizador-paleta.html` (la entrega está en `docs/ux/entrega-ui-conversacional.md`), conectada al backend de `backend/`.

`frontend/` es la versión anterior, sin build. Queda como respaldo y no depende de esta carpeta.

## Cómo correrla

Necesita Node 20 o superior y el backend andando.

```bash
# 1. Backend (en otra terminal), desde backend/
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001

# 2. App, desde web/
npm install
npm run dev        # http://localhost:5173
```

La app llama al backend por `/api`, y Vite lo reenvía a `http://127.0.0.1:8001` (se cambia con la variable `FLETEXIBLE_API`). Así todo queda en un mismo origen.

El micrófono solo funciona en `localhost` o por HTTPS: es una regla del navegador. Para probar en un teléfono hay que servir la app por HTTPS.

## Stack

- **React + Vite**, en JavaScript (JSX).
- **CSS del diseño**, copiado tal cual en `src/estilos/conversacion.css`. No se reescribió como utilidades: no cambia nada visible.
- **Tailwind 4** sin su reset (`preflight`), para no alterar el diseño. Los colores por rol están como tema en `src/estilos/app.css` (`bg-lienzo`, `text-tinta-2`, `text-ganancia`…) y siguen a la paleta activa.
- **Motion**, solo en el subtítulo (la frase que sale y la que entra).
- **Pensando:** mientras la app espera al backend, el micrófono gira un arco naranja y el subtítulo dice «Pensando», que pasa a «Sigo en eso» a los 4 s y a «Está tardando más de lo normal» a los 12 s, para que no parezca pegada.
- **Leaflet + OpenStreetMap** para el mapa de la ruta (`src/componentes/MapaRuta.jsx`), llevado desde `frontend/js/mapa.js`. Dibuja el GeoJSON que entrega el backend; las teselas vienen del servidor público de OpenStreetMap, que es para uso moderado.
- **shadcn/ui no está instalado.** Su instalador exige el reset de Tailwind, que cambia títulos, botones e íconos del diseño.

## Cómo está armada

| Archivo | Qué hace |
|---|---|
| `src/App.jsx` | El estado de la pantalla y la conversación: qué pasa con cada frase |
| `src/lib/intencion.js` | Órdenes cerradas por palabras clave («listo», «mándasela», «el cliente aceptó»…) |
| `src/lib/conductor.js` | El conductor: arma lo que hay en pantalla y los últimos turnos, y pregunta a `POST /conversacion/turno` qué hacer |
| `src/lib/api.js` | Cliente del backend, con la forma nativa de sus respuestas |
| `src/lib/relato.js` | Lo que dice la IA: qué entendió, qué cambió, qué le falta y la explicación de cada línea |
| `src/lib/voz.js` | Micrófono: graba y corta sola cuando el camionero deja de hablar |
| `src/lib/fotoCamion.js` | Foto de referencia del camión, buscada en Wikimedia Commons; solo si el título nombra la marca y el modelo |
| `src/lib/habla.js` | Voz de la IA: `POST /voz/hablar` (ElevenLabs) y, si falla, la voz del navegador |
| `src/componentes/` | La patente FLETAZO (`Patente.jsx`, en la pantalla inicial de Pía y arriba a la izquierda del encabezado), la tarjeta de cotización, la de después del viaje, el micrófono, el subtítulo y «Tus viajes» |

### A qué ruta va cada frase

Lo decide `despachar` en `App.jsx`, en dos pasos:

1. **Lo claro, sin esperar a nadie:** un flete nuevo sin nada pendiente, una orden cerrada en una frase corta (8 palabras o menos, `src/lib/intencion.js`), un sí o un no a lo que la IA preguntó, una pregunta corta sobre la cotización o una frase sobre el camión. Va por la tabla de abajo.
2. **Lo demás, al conductor** (`src/lib/conductor.js`, `POST /conversacion/turno`): recibe lo que hay en pantalla y los últimos 6 turnos, y elige la acción o la respuesta. Entiende dudas («¿cuánto cuesta la app?»), comentarios, insultos y frases que no son datos, y vuelve a lo pendiente. Si falla o tarda más de 3,5 s, la frase sigue por la tabla de abajo, como antes del conductor.

Cuando el conductor elige mandar al cliente o anotar su respuesta, la IA pregunta primero («¿Se la mando al cliente por WhatsApp?») y el «sí» siguiente lo hace: las dos acciones cierran la cotización. Un «mándasela» dicho directo manda al tiro, como siempre.

| En pantalla | Frase | Ruta |
|---|---|---|
| Nada | un flete | `POST /borradores` |
| Falta el perfil (409) | respuestas | `POST /perfil/extraer`, y al completarse `PUT /perfil` |
| Cotización abierta | cualquiera | `POST /borradores/{id}/corregir` |
| Con perfil | «mi camión es un Volvo FH» | `POST /perfil/extraer`; la IA muestra «¿Es este?» con foto y, con el «sí, es ese», `PUT /perfil` |
| Con perfil | «el camión tiene dos ejes» | `POST /perfil/extraer`; la IA pregunta «¿Lo anoto?», sin foto, y con el «sí» `PUT /perfil` |
| Cotización abierta | «listo», o silencio | se guarda en pantalla; el borrador ya existe |
| Cotización | «mándasela» | `POST /borradores/{id}/aceptar` y WhatsApp |
| Cotización | «el cliente aceptó / no aceptó» | `aceptar` si falta, y `POST /viajes/{id}/respuesta-cliente` |
| Después del viaje | cualquiera | `POST /viajes/{id}/post-viaje` |
| Cualquiera | «mis viajes», «cuánto he ganado» | `GET /viajes` |

`aceptar` se llama lo más tarde posible: el backend solo deja corregir un borrador.

## Despliegue

- **App:** Vercel, con `web/` como carpeta raíz del proyecto. `vercel.json` reenvía `/api/*` al backend en Render, así que la app no cambia.
- **Backend:** Render, con `render.yaml` en la raíz del repo. Si el servicio de Render queda con otro nombre, cambia la URL de `vercel.json`.
- El plan gratis de Render se duerme a los 15 minutos sin uso: la primera llamada tarda de 30 a 60 segundos.

## Bitácora de pruebas

En desarrollo (`npm run dev`), la app anota cada interacción en `web/.bitacora/AAAA-MM-DD.jsonl`, una línea JSON por evento: lo que se dijo o escribió, cómo se interpretó y qué había en pantalla, qué decidió el conductor (acción, milisegundos y si cayó al respaldo), cada llamada al backend (con su tiempo y un resumen de la respuesta), lo que dijo la IA, los toques y los errores. Sirve para revisar después qué se rompió y por qué. No guarda el audio. La carpeta está fuera de git y en el build de producción no se anota nada (`src/lib/bitacora.js`).

## Lo que está simulado o falta

- **Cambio de camión con una cotización abierta:** marca y modelo no mueven el precio. Si cambian los ejes o el rendimiento, la cotización abierta queda con los datos de antes (el backend no recalcula un borrador sin una corrección del viaje) y la IA lo dice.
- **Respuestas de una palabra por voz:** `/voz/transcribir` rechaza frases de menos de dos palabras, salvo un «sí», «no» o «dale» justo después de una pregunta de la IA (`espera_respuesta`).
- **Aviso de fin de viaje:** no hay notificaciones push. Se simula desde el botón de ayuda.
- **Deshacer:** no hay ruta. Se manda la corrección inversa con los valores anteriores, así que depende de que el modelo la entienda.
- **Interrupción hablada:** el micrófono no escucha mientras la IA habla. Se interrumpe tocando el micrófono: ese toque solo la calla, y el siguiente abre la escucha.
- **Sin datos de ejemplo:** siempre usa el backend real.
