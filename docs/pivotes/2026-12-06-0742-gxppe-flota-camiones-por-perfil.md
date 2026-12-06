# Flota de camiones por perfil: varios camiones con reglas propias

- **Estado:** aprobado
- **Propone:** gxppe
- **Fecha:** 2026-12-06 07:42

## Pitch (para decir en voz alta, 80-120 palabras)

Propongo que un camionero tenga varios camiones, cada uno con su alias, sus características y sus reglas de costo propias, y que al cotizar solo dicte el viaje y con qué camión: rendimiento y reglas salen del perfil. Hoy hay un solo camión y las reglas son globales, así que dos camiones no pueden dar precios distintos para el mismo viaje. Cambia el esquema, el flujo de cotización (elegir el camión) y la UI: un apartado Perfil con la flota; la cotización conversacional no cambia de forma. Toca backend y web, unas horas de una persona. Se descarta editar costos dentro de la cotización. Ojo: contradice la maqueta de identidad (condiciones por viaje, perfil solo persona y vehículo). ¿Sí, no o ajustar?

## Detalle

- **Qué cambia:** funcionalidad y arquitectura.
  - **Esquema:** `ReglaCosto` gana `camion_id` (FK nullable). Una regla queda con tres alcances: `camionero_id` (global), `camion_id` (de un camión) o `viaje_id` (solo ese viaje). `Camion` gana `alias` (nombre corto para elegirlo por voz: «el 3/4», «la rampla»). `Perfil` pasa de un solo camión a `camiones: list[CamionPerfil]`, cada uno con sus reglas; las globales del camionero (viático, horas de manejo, margen) siguen en `reglas`.
  - **Flujo de cotización:** la extracción detecta con qué camión es el viaje; `cargar_perfil`/`crear_borrador` resuelven el camión elegido (uno solo → ese; alias → ese; no se dijo → principal; ambiguo → pregunta). Las reglas efectivas pasan a ser `globales_camionero + reglas_del_camión + reglas_del_viaje`. `Viaje.camion_id` ya existe.
  - **UI:** aparece un **apartado Perfil** (hoja/pantalla desde la barra superior, al estilo `HojaViajes.jsx`): lista de camiones con sus datos (alias, marca/modelo, ejes, rendimiento) y toda su lógica de costos (nombre, tipo de cálculo, monto), con agregar/editar/borrar camión y reglas, y marcar principal. Muestra/edita también las reglas globales del camionero. La cotización **no cambia de forma**: sigue conversacional y solo elige el camión.
  - **Migración:** `crear_tablas` usa `create_all`, que no altera tablas; vía corta: borrar y recrear la base de dev (`data/fletexible.db`). Si hay que conservar datos, un script one-off con `ALTER TABLE reglacosto ADD COLUMN camion_id`.
- **Costo:** unas 1–2 personas-día en total (esquema + backend perfil/cotizador + UI + tests). Toca `backend/` (modelos, esquemas, perfil, cotizador) y `web/` (App, api.js, intencion.js, TarjetaCamion y componentes nuevos del apartado Perfil). Afecta a quien hace el frontend y el cotizador; los tests y `/dev` van aparte.
- **Se descarta:** editar costos dentro del flujo de cotización (eso vive en el apartado Perfil); reescribir el motor de cálculo (`calculo.py` sigue igual, los montos los calcula el código); rutas alternativas.
- **Contradice decisiones previas:**
  - **Maqueta de identidad** (`docs/identidad/maqueta-condiciones-y-perfil.html`, principio 6): propone que las condiciones de cobro se digan **por viaje** y que el perfil guarde solo persona + vehículo. Este pitch hace lo opuesto (costos por camión en el perfil). El pivote aprobado `2026-12-06-0237` ya aceptó reglas en el perfil con ajuste por viaje, así que este amplía eso a por camión. **Decisión del equipo:** ¿se mantiene el modelo de reglas en el perfil (ahora por camión), o se vuelve a condiciones por viaje?
  - **Maqueta `maqueta-condiciones-y-perfil.html` §3 (Perfil)**: la maqueta muestra un Perfil de solo persona + vehículo; este pitch le da la flota y la lógica de costos. Requiere que la maqueta se actualice o que la decisión sea otra.
  - **`peajes-troncales-ruta5`**: esa rama ya tiene «tres perfiles de camión (chico, mediano, grande)» en tests; conviene integrar esa rama antes o coordinar con quien la lleva (lo decide el usuario, no el agente).
- **Boceto del apartado Perfil:**

```
┌──────────────────────────────┐
│  Perfil            [cerrar]  │
├──────────────────────────────┤
│  Camiones                    │
│  ● 3/4 · BK·JS·42   [principal]│
│    2 ejes · 8 km/l · 3,5 t    │
│    Seguro $… · Neumáticos $… │
│    Permiso $… · Mantención…  │
│  ○ Rampla · CD·HG·18         │
│    3 ejes · 2,6 km/l · 28 t  │
│    …                         │
│  [+ Agregar camión]          │
├──────────────────────────────┤
│  Globales del camionero      │
│  Viatico $… · Horas/día …    │
└──────────────────────────────┘
```

## Decisión

Aprobado el 2026-12-06 por gxppe («dale»). Se implementa en la rama `flota-camiones`. Se mantiene el modelo de reglas en el perfil, ahora por camión (amplía el pivote aprobado `2026-12-06-0237`). La maqueta de identidad se actualiza o se reemplaza según lo decida el equipo.
