# Backend

## Extracción con LLM (`servicios/extraccion.py`)

Convierte lo que dictó el camionero en datos para calcular. Usa Mistral (chat con salida JSON) y solo la biblioteca estándar de Python.

| Función | Entrada | Salida |
| --- | --- | --- |
| `extraer_viaje(texto)` | Pedido dictado | `origen`, `paradas`, `destino`, `carga`, `cliente`, `incluye_retorno`, `fecha`, `requisitos`, `faltan` |
| `interpretar_correccion(texto, borrador)` | Corrección dictada y borrador actual | `cambios` (solo lo que cambia), `ambiguo`, `no_entendi` |
| `extraer_imprevistos(texto, cotizado)` | Relato del post viaje | `imprevistos` y `ajustes_reales` |

Los montos salen como enteros en CLP ("900 lucas" = 900000). Si Mistral falla, lanza `ErrorExtraccion` y el endpoint debe responder 502.

Cómo la usa el backend:
- `POST /borradores`: si `faltan` no está vacío, responde 422 con `campos`.
- `POST /borradores/{id}/corregir`: si `ambiguo` trae campos, se pregunta "¿a cuál?". Si `no_entendi` es true, responde 422 con `no_entendi`.

### Configuración

En el `.env` de la raíz del repo, que git ignora:

```
MISTRAL_API_KEY=...
MISTRAL_MODEL=mistral-small-latest   # opcional
```

### Pruebas

Desde `backend/`:

```bash
python3 -m unittest pruebas.test_extraccion   # sin red: normalización de respuestas
python3 pruebas/probar_extraccion.py          # contra Mistral, con frases de camionero
```
