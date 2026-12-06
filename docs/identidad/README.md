# Identidad de flétalo

Estado: v1, definida en conversación el 2026-12-05. Es dirección visual, no un manual cerrado.
Lo marcado como "por decidir" sigue abierto.

> **El nombre está en debate y no es definitivo.** "flétalo" es la propuesta de trabajo, no una decisión del equipo. Se eligió después de descartar Tramo, Fletero, Vuelta, Jornada, Cuánto, Flete Claro, Fletia y otros, y puede cambiar. Si cambia, el logo (el símbolo), los colores y la tipografía siguen valiendo: solo cambia la palabra.

## Nombre

**flétalo** (de "fletar": cotizar y mandar el flete), nombre **provisional**. Se escribe con tilde y la **é en naranja** en el logo.

Alternativas que se discutieron y siguen sobre la mesa si el equipo prefiere otra: Vuelta, Jornada, Fletero, Flete Claro, Fletia, Pórtico, Copiloto.

- Se dice como imperativo con objeto: "¿Lo flétalo?" funciona bien como botón de confirmar cotización.
- Por decidir: **registrar también la forma sin tilde** (`fletalo`) en dominio y redes, porque el tilde se pierde en audio, correos y URL.
- Por decidir: **validar con 2 o 3 personas de acá** (idealmente camioneros) cómo suena. En jerga chilena "fletear" y "fletera" pueden leerse con doble sentido, y no está verificado que "flétalo" esté libre de eso.
- Por decidir: **disponibilidad de marca** (INAPI) y dominio. No se revisó.

## Logo

Una ruta punteada que une tres paradas: las dos primeras son círculos claros con centro oscuro, la última es el destino en naranja.

- Archivos: `logo-oscuro.svg` (para fondo Grafito), `logo-claro.svg` (para fondo Papel) e `icono-app.svg`.
- Los SVG son solo el símbolo, sin texto, para no depender de la tipografía. La palabra se compone en Overpass.
- **Logotipo principal:** `flétalo` en minúsculas, Overpass 800, espaciado `-0.01em`, con la é en naranja.
- **Variante en mayúsculas** (`FLÉTALO`, Overpass 800, espaciado `0.06em`): para letreros y sellos dentro de la app, no como logo principal. Por decidir si se usa.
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
| "Cotización generada exitosamente." | "Santiago, Quintero y Papudo: $ —. Los peajes van aparte, como pediste. ¿Lo flétalo?" |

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
