# Reglas  de oro

No utilizar co-autoría de claude (ni `Co-Authored-By` en commits ni atribución en PRs)

Para ui utilizar la skill impeccable

Para specs utilizar la skill grilling (`/grill-me` es su alias para invocarla a mano)

Las skills del equipo están versionadas en `.claude/skills/` (grilling, grill-me, pitch); impeccable se instala aparte.

# Puntos de control de pivote

Antes de implementar un pivote o una idea de relevancia media o alta, usa la skill `pitch`: genera un texto breve que el integrante presenta en persona al equipo. Cualquiera puede invocarla a mano con `/pitch`.

**Es relevancia media o alta si cumple al menos uno** de estos criterios:
- Cambia la propuesta de valor o el usuario objetivo.
- Agrega, quita o cambia una funcionalidad visible en la demo.
- Cambia el flujo principal o la pantalla principal de la UI.
- Cambia el stack, la arquitectura o un contrato compartido (API, esquema de datos, estructura de carpetas).
- Implica un gasto relevante de créditos de Croma (ver `CROMA.md`).

**No lo activa:** bugs, ajustes de estilo, refactors internos, cambios que no tocan archivos en los que trabajan otros, ni funcionalidades pequeñas dentro de una pantalla existente (un botón, un filtro, un campo) que no cambian el flujo de la demo.

**Ante la duda, no generes el pitch:** pregunta en una línea si quiere pitchearlo y sigue según la respuesta.

**Para no frenar al equipo:**
- Pausa solo la parte del pedido que es pivote, y lo que dependa de ella; lo demás sigue.
- Pregunta una sola vez por idea en la conversación. Si el usuario responde `sin pitch`, sigue sin punto de control.
- `dale` aprueba (el usuario lo escribe después de que el equipo dijo que sí en persona); `no` descarta; `ajustar: …` reescribe el pitch.
- Un pitch que sigue en `propuesto` no está aprobado: ningún agente lo implementa.
- Las decisiones quedan en `docs/pivotes/`. Revísalas antes de proponer algo que las contradiga, y sugiere commitear y pushear el archivo apenas se cierre para que los agentes de los demás lo vean.

# Sincronización con el remoto

El hook `.claude/hooks/git-sync.sh` (registrado en `.claude/settings.json`) hace `git fetch` al abrir la sesión (acotado a ~8 s) y, como máximo, cada 3 minutos en segundo plano. Avisa con un mensaje `[git-sync]` si tu rama o `origin/main` tienen commits que no tienes, si otra rama remota modifica archivos que tú cambiaste (incluidos los nuevos sin trackear), o si el fetch falló. En modo prompt el aviso refleja el fetch anterior, así que puede ir un mensaje atrasado.

Ante un aviso `[git-sync]`: infórmalo al usuario en una o dos líneas y sugiere cómo integrar. Integrar (pull, rebase, merge), hacer push o resolver conflictos lo decide siempre el usuario.
