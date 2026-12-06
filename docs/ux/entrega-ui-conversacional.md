# Entrega: UI conversacional del cotizador

Para quien la integre al frontend y al backend. La fuente es `docs/ux/demo-cotizador-paleta.html`, un HTML autocontenido. Se abre en el navegador; el guion de la izquierda recorre 11 pasos. Versión publicada: https://claude.ai/artifact/926p3NbKXxMmQAaTennBCv

La visión y las decisiones están en `brainstorming/cotizador/ux-conversacional/decisiones-ux.md`, fuera del repo, en `~/Desktop/HackInfra/brainstorming/`. Lo esencial:
- Una sola tarjeta viva que se transforma. No hay historial de chat ni cambios de pantalla; solo «Tus viajes» entra como hoja.
- El subtítulo es una sola línea con la frase actual de la IA. No se muestra la transcripción del camionero.
- Un único punto de control: «Aquí está el resumen».
- El micrófono va fijo abajo y cambia de forma según su estado.

## 1. Estados (como props)

### Pantalla
`modo`:
- `reposo`: saludo «¿Qué flete cotizamos?» y el micrófono.
- `conversacion`: la tarjeta y el subtítulo.

`subtitulo: string | null`: una línea que se reemplaza y no se acumula.

### Tarjeta de cotización (`<TarjetaCotizacion>`)
Las filas aparecen solas, cada una con su propia transición de entrada. Props:

| Prop | Fila | Cuándo se ve | Dato del backend |
|---|---|---|---|
| `paradas: string[]` | ruta | al entender el origen y las paradas | `viaje.origen`, `viaje.paradas`, `viaje.destino` |
| `fecha` | fecha | mientras se llena | `viaje.fecha` |
| `carga` | carga | mientras se llena | `viaje.carga_descripcion` |
| `camion {nombre, nota, supuesto}` | camion | primer uso | perfil (`camion.marca`, `modelo`, `ejes`); `supuesto` si `origenes[campo].origen` es `tipico` |
| `margen` | margen | primer uso | `margen_pct` |
| `meta: string` | meta | al calcular (reemplaza las 4 filas anteriores) | «Sáb 6 dic · Volvo FH, 3 ejes · margen 35 %» |
| `ruta {km, dias}` | map | al calcular; el trazo se dibuja | `ruta.distancia_km`, `dias_viaje`; la forma sale de `ruta.geojson` |
| `total, ganancia` | total | al calcular, con conteo animado | `precio_cliente`, `ganancia_cotizada` (o costo y precio) |
| `ajuste {texto, diferencia}` | delta, dentro de total | después de una corrección; se oculta a los 14 s o al asentar | `efecto_total.diferencia` y `cambios` |
| `lineas[] {nombre, formula, monto, supuesto}` | det («Ver detalle») | solo si se pide | `lineas` |
| `respuestaCliente: 'acepto' \| 'otro_precio' \| 'rechazo' \| null` | cli | siempre en el resumen | `POST /viajes/{id}/respuesta-cliente` |
| `asentada: boolean` | saved («Guardada») | al cerrar con silencio | estado del viaje |

Al asentarse, la tarjeta baja la sombra, se encoge a 0,985, oculta el mapa y el meta, muestra «Guardada» y deja el total a la vista.

### Tarjeta post viaje (`<TarjetaPostViaje>`)
- **saved:** «Viaje cerrado».
- **head:** ruta y «cotizado en $X».
- **imp:** lista de `{descripcion, monto}`, que sale de `imprevistos`.
- **real:** `ganancia_real` en grande, más la diferencia en rojo con signo (`ganancia_real - ganancia_cotizada`).

### Micrófono (`estado`)

| Estado | Qué hace | aria-label |
|---|---|---|
| `rest` | Disco Cono con el ícono | «Hablar» |
| `listen` | Halo que sigue la amplitud de la voz (`--amp` 0–1) | «Te estoy escuchando» |
| `open` | Halo que respira cada 2,6 s | «Conversación abierta» |
| `think` | Halo que respira cada 1,1 s | «Calculando» |
| `ai` | Ondas y dos anillos que se expanden | «La IA está hablando. Toca para interrumpir» |
| `noise` | Anillo punteado que gira; las ondas quedan en pausa | «Verificando un ruido» |
| `off` | Disco blanco con borde | «Micrófono apagado. Toca para hablar» |

Clase `cue`: un pulso que invita a tocar el micrófono.

### Otros componentes
- **Hoja «Tus viajes»:** `{resumenMes, viajes[] {ruta, fecha, estado, monto, detalle}}`. El monto de un viaje cerrado lleva «+» y va en verde; el de uno cotizado, sin signo. Se arma con `GET /viajes`, y el detalle al expandir con `GET /viajes/{id}`.
- **Notificación:** `{titulo, texto}`. Es simulada.
- **Teclado:** campo de texto que entra en la misma conversación.
- **Ayuda:** frases de ejemplo para decir. Se cierra con Esc.

## 2. Tokens de color por rol (para el tema de Tailwind)
**Decisión de Ignacio: la paleta es automática.** Papel de día y Grafito de noche, siguiendo el modo claro u oscuro del teléfono (`prefers-color-scheme`) y cambiando en vivo si el teléfono cambia. En Tailwind, la estrategia `darkMode: 'media'`, con Papel como tema claro y Grafito como oscuro. Contrastes medidos sobre la tarjeta: texto 15,8:1; secundario 5,9:1; ganancia 5,3:1; pérdida 5,9:1; ícono del micrófono 6,5:1; borde del micrófono 5,5:1; supuesto 5,5:1.

| Rol | Papel | Grafito |
|---|---|---|
| bg (lienzo) | `#F7F6F1` | `#1F2326` |
| card | `#FFFFFF` | `#2A2F33` |
| card-settled | `#FBFAF7` | `#262B2E` |
| ink | `#1F2326` | `#F7F6F1` |
| ink-2 (secundario) | `#5B6478` | `#B9BEC2` |
| ink-3 (decorativo: tirador, trazo) | `#A8ABA8` | `#6E767C` |
| line | `#ECEAE3` | `#363C41` |
| line-2 | `#D6D3CA` | `#4A5157` |
| fill (píldoras, Deshacer) | `#EFEDE6` | `#363C41` |
| hot (línea resaltada del detalle) | `#F6EEE3` | `#3A342C` |
| btn / on-btn (acción presionada) | `#1F2326` / `#F7F6F1` | `#F7F6F1` / `#1F2326` |
| mic / on-mic | `#F28C28` / `#1F2326` | `#F28C28` / `#1F2326` |
| mic-edge (borde, 3:1 contra la barra) | `#B4451B` | ninguno |
| halo / ring del micrófono | `#FAD9B8` / `#F2B27A` | `#5E4327` / `#B26A2A` |
| supuesto (texto / borde punteado) | `#B4451B` / `#F28C28` | `#F28C28` / `#F28C28` |
| gain (ganancia, todo tamaño) | `#1F7A45` | `#6FD39A` |
| loss (pérdida) | `#B83232` | `#FF8A80` |
| route / stop / dest (mapa y logo) | `#A8ABA8` / `#1F2326` / `#F28C28` | `#6E767C` / `#F7F6F1` / `#F28C28` |
| scrim | `rgba(31,35,38,.32)` | `rgba(0,0,0,.45)` |
| focus | `#1F2326` | `#F7F6F1` |

Reglas de la identidad:
- El naranja va solo como relleno, en el micrófono, el destino y la marca de supuesto. Nunca como texto sobre Papel: da 2,3:1.
- El verde es solo ganancia y el rojo solo pérdida. Todo monto lleva signo (+/−) además del color: con deuteranopía el verde y el rojo se ven iguales.
- Los verdes y rojos de la identidad (`#2D9D5A`, `#D54444`) no pasan como texto sobre Papel. Por eso las variantes oscuras.
- En el frontend actual, el chip `.g` de `frontend/css/app.css` tiene texto blanco sobre `#2D9D5A`: 3,45:1, no pasa.

Tipografía: Overpass 400, 600, 700 y 800, con 800 en el total y la ganancia real. Una sola familia.

## 3. Qué está simulado y a qué ruta corresponde

| En la demo | Real |
|---|---|
| La voz del camionero (`hear()`, amplitud aleatoria) | Grabar en el navegador y enviar a `POST /voz/transcribir`. La amplitud real sale de un `AnalyserNode` |
| Dictar el viaje | `POST /borradores` con el texto. Devuelve `Borrador` (viaje, ruta, lineas, precio_cliente, ganancia_cotizada) |
| Primer uso: camión y margen | `POST /perfil/extraer` con `{texto, perfil_actual}`. Devuelve `{perfil, faltantes, pregunta}`; la `pregunta` es lo que dice la IA. Al tener lo mínimo, `PUT /perfil` |
| La frase de la IA y el resumen («Aquí está: $X para el cliente. Te quedan $Y») | Se arma en el cliente con los datos del borrador. El modelo no calcula montos |
| Ajuste («me quedo a dormir en Papudo») | `POST /borradores/{id}/corregir`. Usar `efecto_total.diferencia` para «+1 noche · +$97.200» y `aclaracion` para preguntar «¿a cuál?» |
| «Deshacer» | No hay ruta. Opciones: guardar la corrección inversa, o mandar otra corrección con el valor anterior |
| «Guardada» (silencio) | El borrador ya existe desde `POST /borradores`. Si «guardar» debe significar fletar, `POST /borradores/{id}/aceptar` (devuelve `mensaje_cliente` y `link_navegacion`) |
| Píldoras Aceptó / Otro precio / No aceptó | `POST /viajes/{id}/respuesta-cliente` (`acepto: bool`). «Otro precio» no tiene ruta: hoy sería `corregir` con `set_precio` |
| «Mandar por WhatsApp» | Enlace `wa.me` con `mensaje_cliente` de `aceptar` |
| Tus viajes | `GET /viajes`; el detalle, `GET /viajes/{id}` |
| Notificación «¿Cómo te fue?» | Simulada; no hay push. En iPhone, una web solo recibe notificaciones si está agregada a la pantalla de inicio (iOS 16.4 o superior) |
| Imprevisto y ganancia real | `POST /viajes/{id}/post-viaje`. Devuelve `imprevistos`, `ganancia_cotizada`, `ganancia_real` |
| Voz de la IA | La demo usa `speechSynthesis` del navegador, frase por frase, con `pause`, `resume` y `cancel`. Alternativa: `POST /dev/hablar` (ElevenLabs, MP3), sin ruta definitiva |
| Ruido y barge-in | Simulados. En lo real: `getUserMedia` con `echoCancellation` y `noiseSuppression`, más un detector de voz; si el camionero habla, se cancela la voz de la IA |

## 4. Animaciones
La curva base es `cubic-bezier(.2,.9,.25,1)`: un resorte sin rebote. Con «reducir movimiento», todo pasa a fundidos de 0,15 s.

| Qué | Cómo | Duración |
|---|---|---|
| Aparición de una fila | `grid-template-rows` de 0fr a 1fr, más opacidad | 0,5 s (resorte) y 0,35 s |
| Entrada de la tarjeta | opacidad, y `translateY(18px) scale(.98)` a 0 | 0,4 s y 0,6 s (resorte) |
| Subtítulo | sale hacia arriba y entra desde abajo (±10 px), con opacidad | 0,35 s y 0,5 s (resorte) |
| Parada de la ruta | `pop`: translateY(6px) y scale(.96) a 0 | 0,5 s (resorte) |
| Trazo del mapa | `stroke-dashoffset` de 1 a 0 (pathLength 1); las paradas aparecen a los 0, 0,45 y 0,9 s | 1,1 s (resorte) |
| Total y ganancia | conteo con `1 - 2^(-10p)` (expo-out) | 0,95 s |
| Fila de ajuste | `grid-template-rows` y opacidad | 0,45 s |
| Línea resaltada del detalle | fondo `hot` que se desvanece | 0,8 s |
| Asentarse | sombra más baja, `scale(.985)` y fondo `card-settled`; el check se dibuja con `stroke-dashoffset` | 0,6 s; el check, 0,6 s con 0,2 s de retraso |
| Micrófono que escucha | halo con `scale(.78 + amp*.5)`, siguiendo la amplitud | por fotograma |
| Respirar | `scale(.92)` a la mitad | 2,6 s (abierto) y 1,1 s (pensando), infinito |
| La IA habla | barras `scaleY(.3)` a 1, desfasadas 0,15 s; anillos `scale(1)` a 1,75 con opacidad de .55 a 0, desfasados 1 s | 1 s y 2 s, infinito |
| Ruido | anillo punteado que gira | 1,6 s, lineal |
| Invitación (`cue`) | anillo `scale(.95)` a 1,35 que se desvanece | 1,6 s, ease-out |
| Hoja «Tus viajes» | translateY(104%) a 0, más el scrim | 0,55 s (resorte) y 0,4 s |
| Notificación | baja desde arriba | 0,6 s (resorte) |
| Ayuda y teclado | opacidad, más translateY y scale | 0,25–0,3 s y 0,4–0,45 s |
| Chevron de «Ver detalle» | rotate(180deg) | 0,45 s |
| Barra de progreso del guion | `scaleX` | 0,5 s |

Scroll: no usar `scrollIntoView`, que desplaza todo el contenedor. Hay que mover el contenedor del contenido a mano (`stage.scrollTo`), dejando 84 px arriba por el subtítulo y 64 px abajo por el micrófono. Después de calcular, el desplazamiento deja el total a la vista: muestra la tarjeta desde arriba si cabe, sin que el total quede bajo el subtítulo ni bajo el micrófono.

Accesibilidad que ya resuelve la demo:
- El subtítulo y la nota son `aria-live`.
- Lo que está oculto (hoja, teclado, ayuda, ajuste) queda `inert`.
- Esc cierra la ayuda, el teclado y la hoja.
- El `aria-label` del micrófono cambia con su estado.
- Los objetivos táctiles miden 44 px o más.
