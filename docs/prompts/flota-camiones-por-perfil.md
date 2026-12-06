# Prompt de implementación — Flota de camiones por perfil

> **Estado: PROPUESTO. No implementar hasta que el equipo apruebe el pivote.**
> Este cambio toca el esquema de datos y el flujo principal de la demo, así que es un pivote de
> relevancia media/alta (CLAUDE.md). Antes de que cualquier agente ejecute este prompt: `/pitch`,
> presentación al equipo, y recién con `dale` se arranca. Además **contradice** la maqueta
> `docs/identidad/maqueta-condiciones-y-perfil.html` (ver §1). La decisión queda en `docs/pivotes/`.

## 0. Objetivo

Hoy el perfil guarda **un** camión y sus reglas de costo cuelgan del camionero (globales). Queremos que
un camionero tenga **varios camiones**, cada uno con sus propias características y costos (nombre/alias,
rendimiento, ejes, seguro, desgaste de ruedas, permiso, etc.), y que esa lógica de costos pueda **diferir
entre camiones del mismo camionero y entre camioneros**. Al cotizar, el camionero solo dicta **el viaje**
y **con qué camión**; el resto (rendimiento + reglas de ese camión) sale del perfil.

## 1. Lo que YA existe (no reconstruir)

Leído del código en `integracion`:

- **Multi-camión ya está en la base.** `app/modelos.py::Camion` tiene `camionero_id` (FK) y `es_principal`.
  Hoy el perfil solo lee/escribe el principal (`perfil/servicio.py::_camion_principal`).
- **El motor de lógica dinámica ya existe.** `ReglaCosto` + `esquemas.py::TipoCalculo`
  (`por_km`, `por_dia`, `por_noche`, `por_viaje`, `pct_subtotal`, `fijo_mes_prorrateado`,
  `fijo_anual_prorrateado`). `cotizador/calculo.py::reglas_efectivas` + `calcular` las aplican. El LLM de
  `perfil/extraccion.py` **ya crea claves nuevas** en snake_case con su `tipo_calculo` cuando el costo no
  está en `CLAVES_CONOCIDAS`. → La "lógica de negocio dinámica por camión" **es este motor**; no se inventa
  uno nuevo, solo se le ata el `camion_id`.
- **Características del camión ya viven en `Camion`**: `ejes`, `rendimiento_cargado_km_l`,
  `rendimiento_vacio_km_l`, `peso_bruto_t`, `altura_m`, `origenes`.
- **El viaje ya apunta a un camión**: `Viaje.camion_id` existe; hoy siempre se llena con el principal.
- **Ejemplos de costos → tipo de cálculo** (para extracción y typicos):
  seguro del camión → `fijo_mes_prorrateado`; permiso de circulación / revisión técnica / SOAP →
  `fijo_anual_prorrateado`; neumáticos / desgaste de ruedas / mantención → `por_km`; viático → `por_dia`;
  alojamiento → `por_noche`.

**Conflicto de diseño a resolver en el pitch (§0):** `docs/identidad/maqueta-condiciones-y-perfil.html`
propone que las condiciones se digan **por viaje** y que el perfil guarde solo persona + vehículo. Este
prompt hace lo opuesto (costos por camión en el perfil). No se arranca sin que el equipo elija un camino.

## 2. Enfoque (ponytail: extender, no reescribir)

Tres cambios reales; todo lo demás es consecuencia:

1. **`ReglaCosto.camion_id`** (FK nullable nueva). Una regla pasa a tener tres alcances:
   `camionero_id` (global del camionero), `camion_id` (de un camión), o `viaje_id` (solo ese viaje).
2. **Perfil multi-camión**: `Perfil.camion` (único) → `Perfil.camiones: list[CamionPerfil]`, y cada
   `CamionPerfil` lleva **sus** reglas. Las reglas globales del camionero (p. ej. viático, horas de manejo)
   siguen a nivel camionero.
3. **Elegir camión al cotizar**: la extracción del viaje detecta "con el Volvo" / alias; `cargar_perfil`
   resuelve el camión elegido (si hay uno solo, ese; si no se dijo, el principal o se pregunta) y las
   **reglas efectivas** pasan a ser `globales_camionero + reglas_del_camión + reglas_del_viaje`.

### 2.1 Decisión de UI: hay un apartado "Perfil" (no todo es conversacional)

La flota y su lógica de costos viven en un **apartado de Perfil** con su propia vista: ahí se ven, se
agregan y se editan los camiones y **toda la lógica de costos** de cada uno (seguro, neumáticos, permiso,
etc.). Es un cambio deliberado respecto del "una sola tarjeta viva, nada de pantallas" de `web/`, y calza
con la maqueta de identidad que **ya tiene una pantalla Perfil** (`docs/identidad/maqueta-condiciones-y-perfil.html`,
"3 · Perfil"). **La cotización NO cambia de forma**: sigue conversacional y solo elige con qué camión; no
se edita ni un costo del camión dentro del flujo de cotizar. Entrar al Perfil: un acceso desde la barra
superior (junto a "Tus viajes" y "Ayuda"), abriéndolo como hoja/pantalla.

**Migración (hackathon):** `db.py::crear_tablas` usa `SQLModel.metadata.create_all`, que **no altera**
tablas existentes. Como `data/fletexible.db` es data de desarrollo, la vía corta es borrar y recrear la
base. Si hay que conservar datos, un script one-off con `ALTER TABLE reglacosto ADD COLUMN camion_id`.
Dejar una línea en el README del backend diciendo cuál se usó. `ponytail: recrear la db de dev; alembic si
en algún momento hay datos reales que migrar.`

## 3. Trabajar en una rama aparte

```bash
git checkout integracion && git pull
git checkout -b flota-camiones            # rama de esta feature
```

- Toda la feature vive en `flota-camiones`. No se mezcla a `integracion` hasta que pase los tests y el
  equipo lo vea.
- Commits **sin** co-autoría de Claude (regla de oro del CLAUDE.md).
- Apenas cierre el pitch, commitear y pushear el archivo de `docs/pivotes/` para que los agentes de los
  demás lo vean.

## 4. División en agentes

El **Agente A congela el contrato primero** (schemas + `docs/prompts/CONTRATO-flota.md`), lo commitea y
pushea. Recién ahí B, C, D y E trabajan **en paralelo** contra ese contrato. Cada agente es dueño de sus
archivos para no pisarse.

### Agente A — Esquema y contrato (bloqueante, va primero)
**Archivos:** `app/modelos.py`, `app/esquemas.py`, `app/modulos/perfil/esquemas.py`, migración, y un
`docs/prompts/CONTRATO-flota.md` corto con la forma final de `Perfil`, `CamionPerfil` y las rutas.
**Hace:**
- `ReglaCosto`: agregar `camion_id: Optional[int] = Field(default=None, foreign_key="camion.id", index=True)`.
- `Camion`: agregar `alias: Optional[str]` (nombre corto que dice el camionero: "el 3/4", "la rampla")
  para poder elegirlo por voz.
- `CamionPerfil`: agregar `id`, `alias`, `es_principal`, y `reglas: list[ReglaPerfil]` (reglas propias
  del camión).
- `Perfil`: `camion: CamionPerfil` → `camiones: list[CamionPerfil]`. Dejar claras las reglas **globales**
  del camionero (las que no son de un camión) en `reglas`, y las de cada camión dentro de cada `CamionPerfil`.
- Resolver y documentar la migración (§2).
**Entrega:** schemas que compilan + `CONTRATO-flota.md`. Commit + push. Avisa a B/C/D/E que está el contrato.

### Agente B — Backend del perfil
**Archivos:** `app/modulos/perfil/servicio.py`, `app/modulos/perfil/rutas.py`,
`app/modulos/perfil/extraccion.py`, `app/data/tipicos.json` (si aplica).
**Hace:**
- `obtener_perfil`/`guardar_perfil`: leer/escribir **varios** camiones y las reglas por camión. El upsert
  por `clave` debe respetar el alcance (`camionero_id` vs `camion_id`).
- CRUD de camiones: agregar un camión, marcarlo principal, borrarlo (reglas del camión se borran con él).
  Reusar el estilo `PUT /perfil` que reemplaza todo, o endpoints finos si queda más simple; decidirlo en
  el CONTRATO con A.
- `extraccion.py`: que al dictar un camión nuevo + sus costos, las reglas de ese dictado queden asociadas
  al camión (no al camionero global). Mapear los costos típicos a su `tipo_calculo` (§1).
**Depende de:** A (schemas). **No toca** el cotizador ni el web.

### Agente C — Backend del cotizador
**Archivos:** `app/modulos/cotizador/servicio.py`, `app/modulos/cotizador/extraccion.py`,
`app/modulos/cotizador/calculo.py` (solo si hay que tocar `reglas_efectivas`).
**Hace:**
- `extraer_viaje`: detectar con qué camión es el viaje (alias/marca/modelo) → nuevo campo en la extracción.
- `cargar_perfil` / `crear_borrador`: resolver el camión elegido. Reglas: un solo camión → ese; se dijo el
  alias → ese; no se dijo → principal; ambiguo → preguntar (usar el patrón de `aclaracion`).
- `reglas_efectivas`: pasar a `globales_camionero + reglas_del_camión_elegido + reglas_del_viaje`.
- Guardar `Viaje.camion_id` con el camión elegido (ya existe el campo).
- Corrección "cámbialo al otro camión": que `corregir_borrador` pueda cambiar el camión y recalcular
  (rendimiento + reglas distintas). Reusar el flujo de `_aplicar`.
**Depende de:** A. Coordina con B el helper que lista "camiones del camionero con sus reglas".

### Agente D — Apartado de Perfil (vista) + enganche con cotización (usar skill `impeccable`)
**Archivos:** `web/src/` (`App.jsx`, `lib/api.js`, `lib/intencion.js`, `componentes/TarjetaCamion.jsx`,
y **componentes nuevos** para el apartado Perfil y la flota), CSS por tokens.
**Hace:**
- **Apartado Perfil** (vista propia, abierta como hoja/pantalla desde la barra superior, al estilo de
  `HojaViajes.jsx`): lista de camiones del camionero y, por cada camión, sus datos (alias, marca/modelo,
  ejes, rendimiento) y **toda su lógica de costos** (las reglas: nombre, tipo de cálculo y monto). Permite
  **agregar/editar/borrar** camión y agregar/editar/quitar sus reglas, y marcar el principal. También
  muestra/edita las reglas globales del camionero (viático, horas de manejo, margen). Fiel a
  `docs/identidad/maqueta-condiciones-y-perfil.html` ("3 · Perfil") y pasado por `impeccable`.
- **Cotización SIN cambios de forma**: sigue conversacional, una sola tarjeta viva. Lo único nuevo es
  **elegir el camión**: si hay más de uno y no se dijo, la IA pregunta con cuál (patrón `aclaracion`); si
  hay uno solo, no molesta. No se editan costos del camión dentro del flujo de cotizar: para eso, el Perfil.
- `lib/api.js`: reflejar el contrato nuevo (perfil con `camiones`, CRUD de camión y de reglas por camión).
- Intenciones de voz mínimas para el enganche ("cotiza con el 3/4"); el alta/edición de costos vive en el
  apartado Perfil (formularios), no se exige hacerlo por voz.
**Depende de:** el CONTRATO de A y las rutas de B/C. Puede empezar con mocks del contrato apenas A congele.

### Agente E — Pruebas y vista /dev
**Archivos:** `backend/tests/`, `backend/app/modulos/dev/`, `backend/tests/casos_reales/`.
**Hace:**
- Tests de perfil multi-camión (guardar/leer, reglas por camión vs globales).
- Tests del cotizador eligiendo camión (dos camiones del mismo camionero con reglas distintas dan precios
  distintos para el mismo viaje).
- Actualizar `/dev` para crear varios camiones y cotizar eligiendo uno.
- Ojo: `peajes-troncales-ruta5` ya tiene "tres perfiles de camión (chico, mediano, grande)" en tests;
  revisar para no duplicar y para no chocar en `tests/test_cotizador_api.py` y `tests/test_peajes.py`.
**Depende de:** B y C.

## 5. Criterios de aceptación

- Un camionero puede tener ≥2 camiones, cada uno con su alias, características y reglas de costo propias.
- Dos camiones del mismo camionero con reglas distintas producen **precios distintos** para el mismo viaje.
- Existe un **apartado de Perfil** donde se ven/agregan/editan los camiones y toda su lógica de costos;
  la gestión de costos vive ahí, no en el flujo de cotización.
- Cotizar = dictar viaje + camión; si hay un solo camión, no se pregunta. La cotización no cambia de forma.
- Las reglas globales del camionero (p. ej. viático) siguen aplicando a todos los camiones.
- Todo lo de `calculo.py` sigue igual (los montos los calcula el código, nunca el LLM).
- Tests verdes (`cd backend && python3 -m pytest`), incluidos los casos reales.
- UI pasada por `impeccable`, fiel a la identidad.

## 6. Coordinación

- Orden: **A (contrato) → B, C, D, E en paralelo**. A pushea el contrato antes de que los demás arranquen.
- Conflictos probables con `peajes-troncales-ruta5` en `tests/` y `data/tarifas_peajes_2026.json`:
  integrar esa rama antes o coordinar con quien la lleva (lo decide el usuario, no el agente).
- Dudas de alcance de regla (global vs por camión) se resuelven en `CONTRATO-flota.md`, no en cada archivo.
