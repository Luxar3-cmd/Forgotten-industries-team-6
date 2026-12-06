# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

Web móvil, pensada para el celular del camionero (el equipo asume iPhone). La app nativa queda como trabajo futuro (reunión del equipo, 5 dic 2026).

## Users

**Principal: camionero independiente** que cotiza sus propios fletes. Quedan fuera los camioneros con contrato fijo con una empresa y el arriendo de camiones sin operador.

- Hoy cotiza a mano o con planillas y se demora horas. Por eso pierde viajes.
- Le da al cliente un solo valor total por flete; la factura no lleva desglose.
- Su trabajo en la app:
  1. Dictar un pedido.
  2. Obtener un precio con su margen.
  3. Mandárselo al cliente.
  4. Después del viaje, saber cuánto ganó de verdad.

**Secundario: el cliente del camionero.** Recibe la propuesta con el total, sin datos internos. Todavía no está definido cómo responde a la propuesta.

## Product Purpose

Cotizar un flete hablando. El camionero dice de dónde sale, las paradas, a dónde va, cuándo y qué lleva. La app calcula:

- la ruta;
- los peajes según sus ejes;
- el diésel del día;
- la mantención por kilómetro;
- los costos fijos que le tocan a ese viaje;
- la comida y el alojamiento;
- su margen.

Con eso entrega un total para el cliente y un desglose que ve solo el camionero. Después del viaje, el camionero registra los imprevistos y compara la ganancia cotizada con la real.

**Éxito:** cotizar en unos tres minutos en vez de horas. Es la condición que puso el camionero entrevistado para pagar.

## Positioning

- **Personal:** cotiza con los costos y el margen de cada camionero, no con una tarifa genérica.
- **Por voz:** el pedido y las correcciones se hacen hablando.
- **Cierra el ciclo:** compara lo cotizado con lo que realmente ganó.
- **Frente a Fretebras:** es complementario. Fretebras es un marketplace de cargas que cobra a la empresa; este producto es la herramienta de una «empresa de una persona».
- **Visión, no alcance actual:** administrar todo el negocio del camionero.

## Operating Context

- **Flujo:**
  1. Perfil del camión, precargado con valores típicos y corregible hablando.
  2. Dictado del pedido.
  3. Confirmación de lo entendido.
  4. Borrador con total, ganancia y desglose.
  5. Corrección hablada, si hace falta.
  6. Mensaje al cliente por WhatsApp, más la ruta en Google Maps.
  7. Registro de la respuesta del cliente.
  8. Post viaje: imprevistos y ganancia real.
- **Entorno:** la cabina del camión. Puede haber ruido y mala conexión.
- **Uso manejando (decidido el 6 dic 2026):** si el camionero va manejando, todo se hace por voz; la pantalla queda como apoyo para mirar con el camión detenido. El camionero entrevistado contó que sus colegas reciben llamadas manejando y no pueden detenerse a escribir.
- **Contexto de entrega:** hackatón Hack Infra Futuro 2026, con cierre el domingo 6 dic 2026 a las 13:00. La rúbrica pondera impacto 35 %, creatividad 25 %, funcionalidad 25 % y complejidad técnica 15 %.

## Capabilities and Constraints

- **Stack:** según el pivote aprobado `docs/pivotes/2026-12-06-0237-mixedpaipo-base-backend-fletexible.md`.
  - Backend: FastAPI, SQLite y Mistral (Voxtral transcribe; un modelo de chat extrae a JSON).
  - Frontend: HTML, CSS y JS sin build (`frontend/`).
- **El modelo de lenguaje solo transcribe y extrae.** Todos los montos los calcula código determinista.
- **Origen de cada valor:** se guarda siempre (`dictado`, `tipico`, `en_vivo`, `tabla`, `estimado`, `historial`, `calculado`) y se le muestra al camionero.
- **Combustible, peajes y tiempo:** salen de la ruta y se recalculan solos si la ruta cambia; no son reglas. Los peajes los paga el camionero y van incluidos en la cotización.
- **Fuentes de datos:** ruta con OpenRouteService, tarifas de peajes del MOP y precio del diésel de la CNE. Los spikes están en `spikes/`.
- **Reglas de costo:** viven en el perfil y se pueden ajustar por viaje (decisión del equipo en el pivote anterior).
- **Estados del viaje:** `borrador` → `aceptado` → `cliente_acepto` | `cliente_rechazo` → `terminado`.
- **Alcance del MVP:**
  - Un solo camionero, sin autenticación.
  - Una sola ruta por cotización; no se ofrecen rutas alternativas.
- **Errores:** formato `{detalle, pregunta, codigo}`, escrito en la voz de la marca.
- **Por decidir:**
  - El nombre: «fletexible» es nombre de trabajo.
  - Qué hacer si falta el precio del diésel. Hoy el backend usa un respaldo rotulado `estimado`.
  - Cómo responde el cliente a la propuesta.
  - Si el pago a otro chofer suele incluir bencina y peajes.
- **Hipótesis para el pitch, no decidido:** freemium con 3 cotizaciones aceptadas gratis y después $35.000 al mes con IVA incluido.

## Brand Commitments

- **Identidad:** la autoridad es `docs/identidad/README.md`. Ahí están nombre, logo, color, tipografía, voz y principios de interacción, con sus partes por decidir. Logos y wordmarks en `docs/identidad/*.svg`.
- **Voz:** habla como un colega de confianza.
  - Trata de tú y dice «plata» y «viaje».
  - Sin «error», sin «por favor» y sin signos de exclamación.
  - Dice qué pasó y qué falta.
  - Botones con el verbo primero, de 1 a 3 palabras.
- **Significado fijo de los colores de dinero:** un color solo para ganancia y otro solo para pérdida. Los avisos no usan el color de pérdida.

## Evidence on Hand

- `knowledge/resumen-llamada-camionero.md`: una llamada con un camionero independiente (5 dic 2026).
  - Factores de costo y peajes por ejes (unos $4.000 con dos ejes contra unos $9.000 con más de dos, en el mismo peaje).
  - Rendimiento de 1,5 a 6 km/l y viático de unos $50.000 por día.
  - Mantención de $400.000 a $800.000, hasta $1,5 millones.
  - Margen de 30 a 40 % y disposición a pagar de $30.000 a $40.000 al mes.
  - **El monto del viaje a Arica quedó mal transcrito y no está verificado.**
- `knowledge/resumen-reunion-equipo.md`: definición del MVP (5 dic 2026).
- `docs/identidad/maqueta-*.html`: maquetas de las pantallas, hechas por Pía.
- `spikes/`: ruta, peajes y diésel reales para Santiago → La Serena.
- **No existen:** testimonios, clientes, usuarios activos ni benchmarks. Hay una sola entrevista. No inventar ninguno.
- **Valores típicos sin respaldo** (SOAP, neumáticos, alojamiento, seguro): quedan como «por investigar» y nadie les pone número por su cuenta.

## Product Principles

1. **Tres minutos, no horas.** Cada paso se mide contra la meta de cotizar mientras el cliente espera.
2. **La plata la calcula el código, no el modelo.** Cada monto se puede rastrear hasta su origen, y lo que no tiene respaldo se muestra como tal en vez de rellenarse.
3. **El desglose es del camionero; el cliente ve un total.**
4. **Se confirma lo entendido antes de actuar.** Todo se puede corregir hablando, mostrando el antes, el después y su efecto en el total.
5. **Es su negocio, con sus números.** Los valores típicos solo sirven de punto de partida y el camionero siempre tiene la última palabra.
