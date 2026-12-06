# Contrato — Flota de camiones por perfil

Congela la forma final del perfil multi-camión y las rutas. Todos los agentes (B, C, D, E) trabajan
contra este contrato. Si algo cambia aquí, se cambia el contrato primero.

## `Perfil` (salida de GET /perfil y PUT /perfil)

```json
{
  "nombre": "Juan",
  "margen_pct": 0.35,
  "horas_manejo_dia": 9,
  "camiones": [
    {
      "id": 1,
      "alias": "el 3/4",
      "marca": "Mercedes-Benz",
      "modelo": "Actros",
      "anio": 2018,
      "ejes": 2,
      "rendimiento_cargado_km_l": 8.0,
      "rendimiento_vacio_km_l": null,
      "peso_bruto_t": null,
      "altura_m": null,
      "es_principal": true,
      "origenes": {"rendimiento_cargado_km_l": {"origen": "tipico", "fuente": "..."}},
      "reglas": [
        {"id": 1, "clave": "seguro_camion", "nombre": "Seguro del camión",
         "tipo_calculo": "fijo_mes_prorrateado", "monto": 300000, "min_dias": null,
         "activa_por_defecto": true, "origen": "tipico", "fuente": "..."}
      ]
    }
  ],
  "reglas": [ /* reglas globales del camionero: viático, alojamiento, chofer_extra */ ],
  "cotizaciones_gratis_restantes": 2,
  "suscrito": false
}
```

- `camiones`: uno o más camiones. Exactamente uno con `es_principal: true` (si ninguno viene
  marcado, el primero se marca al guardar).
- `reglas`: **globales** del camionero. Las claves globales son `viatico`, `alojamiento` y
  `chofer_extra`; todo lo demás es de un camión.
- `CamionPerfil.reglas`: las reglas del camión (seguro, neumáticos, permiso, mantención, etc.).
- Las reglas de un viaje (`ReglaCosto.viaje_id`) no viajan en el perfil; las crea el cotizador.
- `ReglaPerfil.monto` va en pesos (int si es entero) o fracción (`pct_subtotal`: 0.05 = 5 %).

## `ReglaCosto` (base)

Tres alcances, nunca más de uno por regla:

| Alcance | Columnas | Dónde vive |
|---|---|---|
| Global del camionero | `camionero_id` | `Perfil.reglas` |
| De un camión | `camion_id` | `CamionPerfil.reglas` |
| Solo un viaje | `viaje_id` | creada por el cotizador al cotizar |

`ReglaCosto.camion_id` (FK nullable, índice). `Camion.alias` (nullable): nombre corto para elegirlo por voz.

## Ruta de escritura: `PUT /perfil` (reemplaza todo)

- Reemplaza el camionero, todos sus camiones y todas sus reglas (globales y por camión).
- Camiones se emparejan por `id`: los que no vienen se borran (y sus reglas); los nuevos se crean;
  los existentes se actualizan.
- Las reglas (globales y por camión) se emparejan por `clave` dentro de su alcance: las que no vienen
  se borran; las nuevas se crean; las existentes se actualizan.
- Valida: al menos un camión, cada camión con `ejes >= 2`, `margen_pct` en 0..3, `horas_manejo_dia`
  en 1..24, reglas sin clave duplicada dentro de su alcance, montos no negativos, `pct_subtotal` en 0..1.
- Respuesta: el perfil guardado, igual que GET /perfil.

## Cotizador: elegir el camión

- La extracción del viaje detecta `camion_alias` (alias, marca o modelo dicho por voz).
- `cargar_perfil` resuelve: un solo camión → ese; alias dicho → ese (por alias, luego por marca/modelo);
  no se dijo → principal; ambiguo o sin match → pregunta (`camion_ambiguo`).
- Reglas efectivas: `globales_camionero + reglas_del_camión_elegido + reglas_del_viaje`.
  Dentro del merge, una regla del camión con la misma clave que una global la reemplaza (la del camión manda).
- `Viaje.camion_id` se guarda con el camión elegido.
- Corrección «cámbialo al otro camión»: op `set_camion` (alias); cambia `viaje.camion_id` y recalcula
  (rendimiento, reglas y, si aplica, ruta/peajes).

## Migración (hackathon)

`crear_tablas` usa `SQLModel.metadata.create_all`, que no altera tablas existentes. Como
`data/fletexible.db` es data de desarrollo, la vía corta es **borrar y recrear la base**.
Si hay que conservar datos, un script one-off con `ALTER TABLE reglacosto ADD COLUMN camion_id`.
Ver el README del backend.
