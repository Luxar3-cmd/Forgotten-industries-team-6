# Identidad de fletexible

Estado: v2, definida en conversación el 2026-12-05 y 2026-12-06. Es dirección visual, no un manual cerrado.
Lo marcado como "por decidir" sigue abierto.

> **El nombre está en debate y no es definitivo.** "fletexible" es el nombre de trabajo, no una decisión del equipo, y puede cambiar. Antes se había propuesto "flétalo", que se descartó porque ya existe [Fletalo](https://www.fletalo.com.ar/), una plataforma argentina que cotiza fletes online. Si el nombre cambia, el logo (el símbolo), los colores y la tipografía siguen valiendo: solo cambia la palabra.

## Nombre

**fletexible** = *flete* + *flexible*: un flete que se adapta a las reglas de cada transportista. Se escribe sin tilde, en minúsculas, con la **x en naranja** en el logo (la X que marca el destino y el "flex" del nombre).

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
- **Logotipo de la palabra:** `wordmark-oscuro.svg` (letras Papel, para fondo Grafito) y `wordmark-claro.svg` (letras Grafito, para fondo Papel). `fletexible` en minúsculas, Overpass 800, con la **x en naranja**. La letra está convertida en trazos, así que no depende de tener Overpass instalada.
- El símbolo de la ruta puede ir encima de la palabra, como en las pruebas de logo.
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
| "Cotización generada exitosamente." | "Santiago, Quintero y Papudo: $ —. Los peajes van aparte, como pediste. ¿Lo fletamos?" |

Los montos de ejemplo se escriben `$ —` y no `$[__]` como en el deck: el copy se lee y se dicta, y los corchetes y guiones bajos estorban.

## Maquetas

- [`maqueta-dashboard.html`](maqueta-dashboard.html): Fase 3 (registro de imprevistos por voz y dashboard de ganancia real). Se abre directo en el navegador. **Todos los montos son de ejemplo**, no salen de cálculos ni de entrevistas, y las filas son fijas: falta que nazcan de las reglas de cada transportista.
- Pendientes de diseñar: pantallas de cotización y pedido con reglas dinámicas, estados vacíos, errores, ícono en un celular real y el flujo de definir reglas por voz (Fase 1).

## Ideas guardadas

- **Cotización como letrero de destinos:** la pantalla de cotización se arma como un letrero de ruta con cada parada y el precio de su tramo, peajes y TAG incluidos. No se probó en la UI real.
- Un letrero verde al estilo de las señales informativas chilenas. El verde solo se usaría en ese componente. El color de las señales no se verificó contra el Manual de Señalización.

## Pendiente

- Skill `impeccable` (pedida en `CLAUDE.md` para la UI): no estaba instalada en la sesión donde se definió esto. Pasar las pantallas por ella al construirlas.
- Confirmar los hex contra el archivo fuente del deck.
