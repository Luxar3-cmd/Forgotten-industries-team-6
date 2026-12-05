# Croma (datos de gobierno)

Croma expone registros públicos oficiales (Chile, Colombia, Perú, México, EE. UU. y otros) como API REST y como servidor MCP. Este repo ya trae el servidor MCP configurado en `.mcp.json`.

> **Advertencia: cuota compartida.** Todas las keys pertenecen a la misma organización de Croma, así que los cuatro gastamos **la misma bolsa de créditos**. Tener más keys no da más cuota. Cada consulta a un dataset cuesta al menos 1 crédito, y las consultas en vivo o de investigación cuestan más. Las respuestas en caché (`X-Cache: HIT`) no consumen. Evita los bucles y las pruebas repetidas, y revisa `X-RateLimit-Remaining` en las respuestas.

## Conectarse (cada integrante)

1. **Pide tu key.** Se genera en [platform.usecroma.com](https://platform.usecroma.com) → organización → API keys. Tiene que ser una key **de organización**; una key personal da `401 personal_api_key_not_allowed`. Empieza con `croma_live_`.

2. **Guárdala en tu entorno**, nunca en el repo. Este comando te la pide sin mostrarla ni dejarla en el historial (zsh):

   ```bash
   read -s "k?Pega la key: " && echo "export CROMA_API_KEY=$k" >> ~/.zshrc && unset k && source ~/.zshrc
   ```

   En bash, cambia la primera parte por `read -s -p "Pega la key: " k` y usa `~/.bashrc`.

3. **Comprueba que la variable existe** en esa terminal. Debe mostrar `croma_live_`:

   ```bash
   echo ${CROMA_API_KEY:0:11}
   ```

4. **Abre Claude Code dentro del repo**, desde esa misma terminal:

   ```bash
   cd plopOps && claude
   ```

   La primera vez pregunta si apruebas los servidores de `.mcp.json`: responde que sí.

5. **Verifica la conexión:**

   ```bash
   claude mcp list   # croma: ... ✔ Connected
   ```

### Cómo funciona

`.mcp.json` contiene `Authorization: Bearer ${CROMA_API_KEY}`, una referencia a la variable y no la key. Claude Code reemplaza la referencia al arrancar, usando el entorno de la terminal desde donde lo abriste.

- Si agregas el servidor a mano con `claude mcp add`, pon el header entre **comillas simples**. Con comillas dobles, la shell reemplaza la variable antes de ejecutar el comando y la key queda escrita en `.mcp.json`.
- Dentro de `${...}` va el **nombre** de la variable (`CROMA_API_KEY`), nunca la key.

### Problemas comunes

| Síntoma | Causa |
|---|---|
| `401 invalid_token ... No authorization provided` en `claude mcp list` | La variable está vacía en esa terminal (falta `source ~/.zshrc`) o la key es inválida. |
| `401 invalid_api_key` en la API REST | Key revocada, expirada o mal copiada. Genera una nueva. |
| Advertencia `Missing environment variables` | `.mcp.json` hace referencia a una variable que no existe en tu entorno. |
| Herramientas de Croma duplicadas | Además tienes el conector de Croma en claude.ai. Funciona igual; usa cualquiera de los dos. |

## API REST

Base: `https://api.croma.run`. Todos los endpoints son `POST`, tienen versión en la ruta y reciben JSON. Ejemplo: buscar la Ley 19.628 en LeyChile (1 crédito):

```bash
curl -i https://api.croma.run/cl/leychile/norms-search/v1 \
  -H "Authorization: Bearer $CROMA_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"type":"ley","number":"19628","per_page":1}'
```

`-i` muestra las cabeceras. Las de cuota son:

| Cabecera | Qué indica |
|---|---|
| `X-RateLimit-Limit` | Tamaño de la ventana (créditos del plan) |
| `X-RateLimit-Remaining` | Créditos que quedan |
| `X-RateLimit-Reset` | Cuándo se reinicia la ventana |
| `X-Cache` | `HIT` = respuesta en caché, no consumió créditos |
| `X-Request-Id` | Id de la petición, para reportes a soporte |

Documentación completa: [docs.usecroma.com](https://docs.usecroma.com). En [docs.usecroma.com/llms.txt](https://docs.usecroma.com/llms.txt) están todos los endpoints con su costo.
