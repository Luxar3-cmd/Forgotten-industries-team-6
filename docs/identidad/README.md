# Identidad de fletexible

> **Nombre decidido: Fletazo** (6 dic 2026, 06:33). Reemplaza a "fletexible" en la app, el backend y las maquetas. Lo que sigue abajo sobre el nombre es el historial de la exploración y menciona "fletexible" a propósito. Los `wordmark-*.svg` ya están redibujados y dicen fletazo.

Estado: v2, definida en conversación el 2026-12-05 y 2026-12-06. Es dirección visual, no un manual cerrado.
Lo marcado como "por decidir" sigue abierto.

> **El nombre está en debate y no es definitivo.** "fletexible" es el nombre de trabajo, no una decisión del equipo, y puede cambiar. Antes se había propuesto "flétalo", que se descartó porque ya existe [Fletalo](https://www.fletalo.com.ar/), una plataforma argentina que cotiza fletes online. Si el nombre cambia, el logo (el símbolo), los colores y la tipografía siguen valiendo: solo cambia la palabra.

## Nombre

**fletexible** = *flete* + *flexible*: un flete que se adapta a las condiciones de cada transportista y de cada viaje. Se escribe sin tilde, en minúsculas, con la **x en naranja** en el logo (la X que marca el destino y el "flex" del nombre).

**Revisión de disponibilidad (2026-12-06).** Fue superficial: búsqueda web por nombre y consulta DNS de `.cl`, `.com` y `.app`.
- Para "fletexible" y "flete flexible" no se encontró ninguna marca, y los tres dominios no resuelven.
- **No se consultó INAPI.** Que un dominio no resuelva no prueba que esté libre; solo que no tiene sitio.
- **Cercanía a vigilar:** [Flexpress / FleteXpress](https://flexpress.cl/para-transportistas) es una plataforma chilena de fletes para transportistas. No es el mismo nombre, pero comparte la forma "flete" + "x" y la idea de flex. Ver si puede confundirse.
- Otros nombres con "flete" que ya están ocupados en el rubro: Fletex (varios, incluso en Santiago), Fletalo, Fletia, Fletu, Fleti, Fletar, Fletio, La Fletería, Fletere, Fleteflex.

Por decidir:
- **Validar con 2 o 3 personas de acá** (idealmente camioneros) cómo suena y se lee. Es largo (10 letras, 4 sílabas) y puede leerse como una errata de "flexible".
- **Consultar INAPI** y registrar dominios `.cl` y `.app`.
- En jerga chilena "fletear" y "fletera" pueden leerse con doble sentido; "fletexible" no usa esas formas, pero conviene preguntar igual.

**Otros nombres que salieron limpios en la misma revisión** y quedan como reserva: Fletier, Santiamén, Dictaflete, Fletevoz, Fletiflex, Flexete, Fletevivo, Fletepiola, Fletecuenta. Se descartaron por estar tomados o muy cerca de algo existente: Flétalo, Fletaya (choca con FleteYa), Fletuyo, Fletaltiro, Altiro, Vuelta, Fletia, Fletero, Fletex.

## Logo

Una ruta punteada que une tres paradas: las dos primeras son círculos claros con centro oscuro, la última es el destino en naranja.

- Archivos: `logo-oscuro.svg` (para fondo Grafito), `logo-claro.svg` (para fondo Papel) e `icono-app.svg`.
- `logo-oscuro.svg`, `logo-claro.svg` e `icono-app.svg` son solo el símbolo, sin texto.
- **Logotipo de la palabra:** `wordmark-oscuro.svg` (letras Papel, para fondo Grafito) y `wordmark-claro.svg` (letras Grafito, para fondo Papel). `fletazo` en minúsculas, Overpass 800, con **«azo» en naranja** (decisión del 6 dic 2026; antes decía `fletexible` con la x naranja). La letra está convertida en trazos, así que no depende de tener Overpass instalada.
- El símbolo de la ruta puede ir encima de la palabra, como en las pruebas de logo.
- **Patente FLETAZO (propuesta, 2026-12-06):** la palabra en mayúsculas dentro de una patente chilena, con **FLET** en negro (Papel sobre fondo negro) y **AZO** en naranja Cono. Archivos: `patente-fletazo-claro.svg` (placa blanca) y `patente-fletazo-oscuro.svg` (sobre negro), con Overpass 800 convertida a trazos. Es una variante del nombre "fletazo", que **no está en la lista de nombres revisados**: falta INAPI y dominios. Sobre blanco el naranja da unos 2,2:1, así que solo sirve en letra grande, nunca como texto chico.
- Ícono de app: dos paradas (inicio y destino) para que se lea a 40 px.

## Color

El naranja, el papel y los colores de dinero vienen del deck `Cotizador de Rutas.pdf` (muestreados, no de un archivo fuente). El fondo oscuro **reemplaza al azul marino del deck** (`#14213D`): se descartó para que el naranja sea el único color de marca. Alternativas que se probaron y quedaron fuera: verde señal `#0E3B2C`, verde muy oscuro `#0A2A1F` (choca con el verde de ganancia), petróleo `#0F3A3F` y tierra `#33261F`.

| Nombre | Hex | Uso |
|---|---|---|
| Grafito | `#1F2326` | Fondo oscuro y texto principal |
| Cono | `#F28C28` | Solo relleno, marca y énfasis. **No usar como texto**: sobre Papel da unos 2,2:1 |
| Papel | `#F7F6F1` | Fondo claro |
| Óxido | `#B4451B` | Etiquetas y textos pequeños sobre Papel (unos 5:1) |
| Verde | `#2D9D5A` | **Solo ganancia** |
| Rojo | `#D54444` | **Solo pérdida** |

Reglas:
- Texto sobre Grafito: Papel (unos 14:1). Texto sobre Cono: Grafito (unos 6,4:1).
- Verde y rojo están reservados para dinero (ganó / perdió). Las fases del deck (amarillo, verde, rojo) **no** se reutilizan con ese color en la app: se distinguen por número y etiqueta, para que "rojo" siempre signifique pérdida.
- Por decidir: contraste de verde y rojo como texto sobre Papel (no medido).

## Tipografía

**Overpass**, una sola familia, libre (OFL), en Google Fonts. Viene de la Highway Gothic, que es el linaje del Alfabeto MOP de las carreteras chilenas.

| Uso | Peso |
|---|---|
| Logo, cifras grandes, total | 800 |
| Títulos | 600 o 700 |
| Cuerpo y tablas | 400 |
| Etiquetas | 700, mayúsculas, espaciado `0.12em`, color Óxido |

```html
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Overpass:wght@400;600;700;800&display=swap">
```

Descartadas, por si se retoman:
- **Barlow Condensed:** gustó mucho, más compacta y de letrero. Ventaja: cifras más chicas en pantalla de celular. Quedó fuera para mantener una sola familia.
- **Ruta CL** (tipografía oficial de señalización de Chile, descargable en conaset.cl): se descartó. Un solo peso y, sobre todo, declara `All rights reserved` (Frescotype), sin licencia para uso en marca o app. Si se reconsidera, hay que pedir permiso por escrito.

## Voz

Habla como un colega de confianza: directo, sin jerga de formulario, ni solemne ni chacotero.

- Dice qué pasó y qué falta, sin "error", sin "por favor", sin signos de exclamación.
- Trata de tú. Usa "plata" y "viaje", no "tarifa dinámica" ni "parámetros".
- Botones: verbo primero, 1 a 3 palabras ("Fletar", "Corregir tarifa").

| En vez de | Decir |
|---|---|
| "Complete los campos obligatorios para generar la cotización." | "Dime origen, paradas y fecha." |
| "Error: parámetro de peaje inválido." | "No entendí el recargo. ¿Sobre cuántos kilómetros?" |
| "Cotización generada exitosamente." | "Santiago, Quintero y Papudo: $ —. Los peajes van incluidos. ¿Lo fletamos?" |

Los montos de ejemplo se escriben `$ —` y no `$[__]` como en el deck: el copy se lee y se dicta, y los corchetes y guiones bajos estorban.

## Principios de interacción

Reglas que atraviesan todas las pantallas. Salen de las decisiones tomadas hablando con el equipo.

1. **El botón de audio no se mueve ni tapa el contenido.** Va fijo abajo al centro, en todas las pantallas, aunque el contenido se deslice. Va en una **barra delgada** al pie de la pantalla, con el micrófono **elevado al centro**. El contenido termina arriba de la barra, así que nada queda tapado ni cortado. Se descartaron un círculo flotante sin barra y una barra alta que tapaba el contenido. Siempre se sabe dónde está el micrófono. Qué hace depende de la pantalla (corregir, dictar una cotización, terminar de grabar). Ver `maqueta-boton-audio-fijo.html`. Está aplicado en todas las maquetas, y se puede probar deslizando dentro de cada teléfono. La vista del cliente no lo lleva: es del camionero. Cuando hay una acción de voz principal (grabar, terminar), el mismo botón la asume en su lugar, sin un segundo micrófono dentro del contenido.
2. **El cliente da todos sus requisitos en la primera pasada**, incluido lo que quiere que se considere. Por eso casi siempre solo se confirma ("¿La información está correcta?") y solo se pregunta cuando falta un dato.
3. **Todo se confirma o se corrige hablando**, con el mismo patrón: se muestra lo que se entendió, se pregunta si está correcto y se ofrece *Corregir hablando*.
4. **El combustible, los peajes y el tiempo se calculan con la ruta que se da.** Si la ruta cambia, se recalculan solos. El camionero no los digita.
5. **Los peajes los paga el camionero y van incluidos en la cotización** (a lo que cuesten, o con un porcentaje extra). Que los pague el cliente es la excepción.
6. **Las condiciones de cobro son de cada viaje**, no hay una sección de reglas guardadas. Cada cotización las pide de nuevo.
7. **El camionero cotiza cuando quiere.** No hay bandeja de pedidos, ni estados como "esperando al cliente" o "en curso". El inicio muestra solo las cotizadas, y la sección de post viaje aparece únicamente cuando hay uno registrado.
8. **El post viaje solo recoge lo que salió distinto** (imprevistos: esperas, desvíos, peajes extra, otro chofer). El combustible y los peajes quedan como los calculó la ruta, y se pueden corregir hablando si el camionero quiere. Cuando se manda a otro chofer, el costo es lo que se le pagó, y el sistema pregunta si ese pago incluye bencina y peajes para no contarlos dos veces.
9. **Los colores tienen un significado.** El naranja es la marca, el verde es solo ganancia y el rojo solo pérdida. Los avisos y errores van en naranja.

## Maquetas

- [`maqueta-dashboard.html`](maqueta-dashboard.html): dashboard de ganancia real (cotizado contra real) para el mismo viaje de la cotización, Santiago a La Serena. Solo los imprevistos mueven la ganancia real; el combustible y los peajes quedan como los calculó la ruta. Los montos de los imprevistos son de ejemplo.
- [`maqueta-pedido-cotizacion.html`](maqueta-pedido-cotizacion.html): Fase 2 (pedido y cotización), interactiva. **La idea es que el cliente entregue todos sus requisitos en la primera pasada**, incluido lo que quiere que se considere (carga frágil, factura, medidas del portón, hora de entrega y otros detalles). Por eso el pedido es una **confirmación simple** ("¿La información está correcta?", con *Sí, cotizar* y *Corregir hablando*): el sistema muestra lo que entendió y lo que el cliente pidió considerar. Solo en el caso raro en que falta un dato aparece una pregunta. Se puede alternar entre dos transportistas con condiciones distintas y sumar una condición de ejemplo. La cotización incluye un **apartado de mapa** con la ruta real y los 15 puntos de cobro (8 con tarifa y 7 sin tarifa, que se ven con anillo naranja); tocar un punto muestra su tarifa. La ruta y los peajes (Santiago a La Serena) vienen de los spikes del repo; el precio del diésel, las condiciones y los montos son de ejemplo.
- [`maqueta-condiciones-y-perfil.html`](maqueta-condiciones-y-perfil.html): el paso **"Cómo cobrar este viaje"** (el transportista dice sus condiciones por voz y las confirma, con atajo "Igual que mi último viaje"), la cotización armada con esas condiciones y el **Perfil** (datos de la persona y de su vehículo). **Decisión: las condiciones de cobro son de cada viaje; no hay una sección de reglas.** Esto cambia lo planteado en el pitch aprobado (Fase 1 como toma de reglas que se guardan y se aplican a cotizaciones futuras): conviene pasarlo por el equipo antes de implementarlo. El atajo del último viaje es una idea por validar.
- [`maqueta-inicio-cliente-escucha.html`](maqueta-inicio-cliente-escucha.html): el **inicio** (no hay bandeja de pedidos: el camionero cotiza cuando quiere; muestra solo las cotizadas y la sección de post viaje aparece únicamente cuando hay uno registrado; no hay estado "en curso"), la **vista del cliente** (la propuesta sin datos internos, sin botones) y la **escucha** con sus errores (mucho ruido y sin conexión). Quedan sin definir cómo llega el audio del cliente al camionero y cómo responde el cliente a la propuesta.
- [`maqueta-corregir-hablando.html`](maqueta-corregir-hablando.html): el flujo de **corregir hablando**, igual para el pedido, las condiciones de cobro y la cotización. Tres momentos: escuchar la corrección (con lo que hay ahora a la vista), mostrar **qué cambió, antes y después, con su efecto en el total**, y preguntar "¿a cuál?" cuando la corrección es ambigua. Mostrar el efecto en el total y el "Deshacer el cambio" son ideas por validar. Los avisos van en naranja; el rojo queda para pérdidas.
- [`maqueta-post-viaje.html`](maqueta-post-viaje.html): cómo se llega al post viaje desde el inicio (se toca la cotizada y se abre su detalle), el registro por voz de los imprevistos y el inicio con la sección de post viaje. Incluye el caso "mandé a otro chofer", con la pregunta de si el pago incluye bencina y peajes. **Falta saber si, en la práctica, ese pago suele incluirlos.**
- [`maqueta-boton-audio-fijo.html`](maqueta-boton-audio-fijo.html): muestra, en una maqueta aparte, que el botón de audio queda fijo abajo mientras se desliza la cotización, y la cotización con combustible, peajes y tiempo calculados con la ruta. El mismo botón fijo ya está en las demás maquetas.
- [`maqueta-pantalla-inicial.html`](maqueta-pantalla-inicial.html): la **pantalla inicial** con la patente FLETAZO (AZO en naranja) y "Presiona aquí para avanzar". Al tocar, todo se desvanece en 0,7 s y entra el inicio (suposición: el inicio ya diseñado). Se descartó una versión donde las letras caían una a una. Usa el nombre "fletazo", que aún no se revisa en INAPI. Ya está en la app: `web/src/componentes/PantallaInicial.jsx`, y la misma patente (`Patente.jsx`) va arriba a la izquierda del encabezado, en lugar del símbolo de la ruta con la palabra.
- [`maqueta-estados-vacios.html`](maqueta-estados-vacios.html): los estados vacíos y de datos faltantes: el **primer uso** (sin datos del camión no se puede calcular), el **perfil que se completa hablando**, la cotización **sin precio reciente del diésel** y una **ruta sin peajes**. Nunca queda una pantalla en blanco ni una fila vacía sin explicación. **Qué debe hacer el sistema cuando falta el precio del diésel (usar el último conocido, pedirlo o no cotizar) es una decisión por tomar** con quien integra la CNE.
- Pendientes de diseñar: el ícono en un celular real y un caso de lugar que el audio menciona y el sistema no encuentra o confunde con otro.

## Referencias visuales

Exploraciones hechas durante la definición, en [`referencias/`](referencias/). **Son pruebas, no decisiones**: lo vigente es lo descrito arriba (x naranja, grafito, Overpass).

| Imagen | Qué muestra | Lo que se concluyó |
|---|---|---|
| [`01`](referencias/01-fletier-logo-con-simbolo.png) | Logo con el símbolo de la ruta, de otro nombre candidato (fletier), sobre grafito y papel | El punto naranja de la "i" hace eco del destino del símbolo. El símbolo de la ruta funciona encima de la palabra |
| [`02`](referencias/02-fletier-punto-de-la-i-vs-l-naranja.png) | Punto de la "i" naranja contra la "l" completa naranja | La "l" completa pesa más en tamaño chico; el punto conecta con la ruta |
| [`03`](referencias/03-fletexible-santiamen-dictaflete.png) | Tres nombres candidatos: fletexible, santiamén y dictaflete | La x naranja de fletexible es el recurso más fuerte; el tilde de santiamén es fino; el punto de dictaflete pasa casi inadvertido |
| [`04`](referencias/04-fletexible-sobre-negro-variantes.png) | fletexible sobre negro: x naranja, sin color, "xible" naranja y x hecha con puntos | La opción sin color es la más sobria y deja el color al símbolo. La x de puntos desaparece en tamaño chico |
| [`05`](referencias/05-fletexible-colores-de-la-x.png) | La x en seis colores: naranja, amarillo señal, lima, turquesa, azul y magenta | Naranja y amarillo señal son los que mejor calzan con el rubro vial y con el verde y rojo reservados a dinero |
| [`06`](referencias/06-fletexible-azules-en-patente-minusculas.png) | Seis azules sobre una patente blanca y sobre negro, en minúsculas | Ningún azul funciona en ambos fondos; el azul real `#2563EB` es el más parejo |
| [`07`](referencias/07-fletexible-azules-en-patente-mayusculas.png) | Lo mismo en mayúsculas | Sobre la patente las mayúsculas se ven mejor y se parecen más a una placa; en el resto de la marca se mantienen minúsculas |

Contrastes medidos de los azules (sobre negro / sobre blanco): eléctrico `#4C8DFF` 6,6 / 3,2; **real `#2563EB` 4,1 / 5,2**; cobalto `#0047AB` 2,5 / 8,4; celeste `#38BDF8` 9,8 / 2,1; señal `#0057B8` 3,1 / 6,9; índigo `#5B4FE0` 3,6 / 5,8.

Las imágenes con fondo negro puro (`#000`) son pruebas; el fondo oscuro de la marca es grafito `#1F2326`. La patente es un montaje de marca, no una placa real: las patentes chilenas son blancas con caracteres y marco negros, miden 36 × 13 cm y solo usan 18 letras, sin vocales.

No se incluyen las pruebas hechas con la tipografía Ruta CL, porque declara `All rights reserved`.

## Fuentes consultadas

- Tipografía vial de Chile: [Manual de Señalización de Tránsito (Conaset)](https://www.conaset.cl/manualsenalizacion/construye.html) y [Resolución Exenta 1161](https://www.conaset.cl/manualsenalizacion/document/ResEx1161.pdf), que oficializa Ruta CL.
- Patentes chilenas: [Wikipedia, matrículas de Chile](https://es.wikipedia.org/wiki/Matr%C3%ADculas_automovil%C3%ADsticas_de_Chile) y [patenteschile.cl](https://patenteschile.cl/tipos-de-patentes/).
- Overpass: [Google Fonts](https://fonts.google.com/specimen/Overpass), licencia SIL OFL 1.1.
- Competencia y marcas cercanas vistas en la revisión de nombres (2026-12-06): [Flexpress / FleteXpress](https://flexpress.cl/para-transportistas), [Fletalo](https://www.fletalo.com.ar/), [FEX](https://www.fex.cl/), [Trineo](https://www.trineoapp.com/), [Camión y Vuelta](https://www.camionyvuelta.com/login), [TagRuta](https://www.tagruta.cl/). No es un estudio de mercado.

## Ideas guardadas

- **Cotización como letrero de destinos:** la pantalla de cotización se arma como un letrero de ruta con cada parada y el precio de su tramo, peajes y TAG incluidos. No se probó en la UI real.
- Un letrero verde al estilo de las señales informativas chilenas. El verde solo se usaría en ese componente. El color de las señales no se verificó contra el Manual de Señalización.

## Pendiente

- Skill `impeccable` (pedida en `CLAUDE.md` para la UI): no estaba instalada en la sesión donde se definió esto. Pasar las pantallas por ella al construirlas.
- Confirmar los hex contra el archivo fuente del deck.
