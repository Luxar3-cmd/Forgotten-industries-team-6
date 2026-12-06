# Frontend de fletexible

Web móvil para cotizar un flete hablando. Son tres pantallas, basadas en las maquetas de `docs/identidad/` (Pía):

1. **Inicio:** botón de micrófono, opción de escribir e historial de cotizadas.
2. **Cotización:** el borrador con el total, la ganancia, lo que se entendió, el espacio para el mapa y el desglose con el origen de cada valor. Se puede corregir hablando: muestra el antes y el después con su efecto en el total.
3. **Resultado:** el mensaje para el cliente, el botón de WhatsApp, Google Maps y la respuesta del cliente.

No usa build ni dependencias: es HTML, CSS y JavaScript con módulos. Overpass y los íconos (Tabler) se cargan desde CDN.

## Cómo abrirlo

Desde la **raíz del repo** (no desde `frontend/`, porque usa los logos de `docs/identidad/`):

```bash
python3 -m http.server 8000
```

Después abre `http://localhost:8000/frontend/`. Para probar el micrófono en el celular hace falta HTTPS o `localhost`.

## Datos de ejemplo y backend real

- Por defecto usa **mocks** (`js/mocks.js`). Los montos son de ejemplo.
- Con el backend real (`backend/`, puerto 8001): `http://localhost:8000/frontend/?mock=0&api=http://localhost:8001`.
- El backend responde con otra forma que el contrato propuesto en `docs/pivotes/2026-12-06-0220-luxar3-cmd-contrato-api-borradores.md`. `js/api.js` la adapta a la que usan las pantallas (`aBorrador` y los manejadores de cada llamada); las pantallas y `js/mocks.js` siguen con la forma del contrato.
- El backend necesita un perfil guardado para cotizar (si no, responde 409). Este frontend todavía no tiene pantalla de perfil: se crea desde `http://localhost:8001/dev`.

## Archivos

| Archivo | Qué tiene |
| --- | --- |
| `css/tokens.css` | Colores, tipografía y forma de la identidad. **Si la identidad cambia, se ajusta solo este archivo** |
| `css/app.css` | Estilos de las pantallas, usando solo los tokens |
| `js/app.js` | Pantallas y flujo |
| `js/api.js` | Llamadas al backend según el contrato |
| `js/mocks.js` | Backend de ejemplo |
| `js/voz.js` | Grabación con MediaRecorder. La transcripción la hace el backend, para no exponer la clave de Mistral |
| `js/formato.js` | Montos, etiquetas de origen y textos |

## Pendiente

- **Mapa:** `#mapa` en la cotización es el espacio para el componente de Pía (Leaflet con `ruta.trazado`).
- **Post viaje, perfil y alternativas de ruta:** no están en esta primera versión.
- **Skill `impeccable`:** el `CLAUDE.md` la pide para la UI, pero no estaba instalada. Conviene pasar las pantallas por ella.
- **Pedido del cliente y condiciones por viaje:** las maquetas de identidad las proponen, pero falta que el equipo lo decida. Por ahora el camionero dicta lo que pidió el cliente.
