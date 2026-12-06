# Casos reales

Validación con viajes de verdad: el equipo decidió probar la cotización con 5 a 10 casos.
Un archivo JSON por caso:

```json
{
  "id": "arica",
  "confirmado": false,
  "texto": "Lo que el camionero dictó, tal cual.",
  "ruta": "Santiago → Arica",
  "precio_camionero_clp": 0,
  "nota": "De dónde sale el dato y qué falta confirmar."
}
```

- `confirmado: false` deja el caso fuera de la corrida (el script lo lista como pendiente).
  Solo se pasa a `true` cuando el camionero confirmó el texto y el precio.
- `precio_camionero_clp` es lo que él dijo que cobraría por ese viaje, en pesos.
- `ruta` es solo para que la tabla se lea bien; la ruta real sale de `texto`.

Correr contra las APIs reales (ORS, CNE y Mistral; gasta créditos de Mistral) desde `backend/`:

```bash
.venv/bin/python scripts/validar_casos.py
.venv/bin/python scripts/validar_casos.py --caso arica
```

Usa el perfil que ya está guardado en la base del backend, pero no guarda nada ahí: cada corrida
trabaja sobre una base temporal. Muestra el precio de la app, el del camionero y la diferencia.
