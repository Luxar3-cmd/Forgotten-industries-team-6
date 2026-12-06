# Crear el backend de Fletexible: API en FastAPI con SQLite y el esquema de datos compartido

- **Estado:** aprobado
- **Propone:** mixedpaipo
- **Fecha:** 2026-12-06 02:37

## Pitch (para decir en voz alta, 80-120 palabras)

Propongo crear el backend de Fletexible como una API en Python con FastAPI y una base SQLite, en una carpeta nueva llamada backend. Lo hago porque el prototipo de audio a cotización necesita un lugar donde vivan el perfil del camionero, los viajes y los cálculos, y hoy solo tenemos spikes sueltos. Cambia la arquitectura: queda fijado un esquema de datos compartido y un formato único de error en la voz de la marca. El modelo de lenguaje solo transcribe y extrae lo dicho; todos los montos los calcula código determinista. Cuesta unas horas de una persona, y afecta a quien haga el frontend. Se descarta ofrecer rutas alternativas. ¿Sí, no o ajustar?

## Detalle

- **Qué cambia:** arquitectura y contratos compartidos. No cambia la UI.
  - **Stack:** Python 3.11+, FastAPI, Pydantic v2, SQLModel sobre un archivo `backend/data/fletexible.db`, `httpx` con timeouts, Mistral (Voxtral para transcribir y un modelo de chat con salida JSON para extraer) y pytest con todas las APIs externas simuladas.
  - **Carpeta nueva `backend/`:** `app/` (main, config, db, modelos, esquemas, errores, llm), `app/modulos/` (voz, perfil y cotizador, con ruta, peajes, diésel y cálculo) y `data/` (tarifas de peajes y valores típicos con fuente).
  - **Esquema de datos:** Camionero, Camion, ReglaCosto, Viaje, Cotizacion e Imprevisto. Cada valor guarda su origen (`dictado`, `tipico`, `en_vivo`, `tabla`, `estimado`, `historial`, `calculado`).
  - **Reglas de costo dinámicas:** el perfil guarda reglas base («cobro viático»). En cada flete se pueden activar, desactivar o cambiar de monto, o agregar una solo para ese viaje. Combustible y peajes no son reglas: se calculan siempre.
  - **Estados del viaje:** `borrador` → `aceptado` → `cliente_acepto` | `cliente_rechazo` → `terminado`.
  - **Un solo camionero y sin autenticación** (`id = 1`) y una sola ruta por cotización.
  - **Formato de error:** `{detalle, pregunta, codigo}` en la voz de la marca (tú, «plata» y «viaje», sin «error» ni «por favor»).
  - **Reutilización:** la lógica de `spikes/` (ruta con ORS, peajes, diésel de la CNE) se mueve a módulos del backend sin cambiar su comportamiento.
- **Costo:** unas horas de una persona. Toca solo `backend/`, y es una carpeta nueva. Afecta a quien haga el frontend (contrato de la API) y a quien integra ORS, peajes y CNE (sus spikes pasan a módulos). Esta base no implementa los endpoints de negocio, que vienen en los prompts 01 a 03.
- **Se descarta:** autenticación y varios camioneros, rutas alternativas por cotización, y que el modelo de lenguaje calcule o invente montos.
- **Por confirmar antes de implementar:** los valores típicos sin respaldo en las notas del equipo (SOAP, neumáticos, alojamiento, seguro y revisión técnica) quedan con `monto: null` y «por investigar»; nadie les pone número por su cuenta.
- **Contradice decisiones previas:**
  - **Reglas guardadas en el perfil:** `docs/identidad/README.md` (rama `identidad`, principio 6) dice que las condiciones de cobro son de cada viaje y que no hay sección de reglas guardadas. Ese mismo archivo avisa que eso cambia el pitch aprobado y que conviene pasarlo por el equipo. Este pitch mantiene las reglas base del perfil (como el pitch aprobado `2026-12-05-2103`) y permite ajustarlas por viaje. **Decisión del equipo:** ¿perfil más ajuste por viaje, solo por viaje, o un esquema que admita las dos?
  - **Estados del cliente:** el principio 7 de `identidad` descarta estados como «esperando al cliente» y deja sin definir cómo responde el cliente a la propuesta. Este esquema trae `cliente_acepto` y `cliente_rechazo`. **Decisión del equipo:** ¿se dejan o se quitan?
  - **Respaldo del diésel:** `identidad` deja por decidir qué hacer cuando falta el precio de la CNE. El esquema usa `DIESEL_PRECIO_RESPALDO_CLP`, rotulado como `estimado`, con aviso.
  - **Reparto del equipo:** el backend se había repartido a otra persona (módulos de costos, perfil de camión y margen). Confirmar quién lo implementa.

## Decisión

Aprobado el 2026-12-06 por mixedpaipo («sipi, créalo en otra rama»); se implementa en la rama `backend-base`. Decisiones sobre las contradicciones: reglas de costo en el perfil con ajuste por viaje, y se mantienen los estados `cliente_acepto` y `cliente_rechazo` del prompt. El reparto del backend con otra persona queda por confirmar con el equipo.
