# Reglas  de oro

No utilizar co-autoría de claude (ni `Co-Authored-By` en commits ni atribución en PRs)

Para ui utilizar la skill impeccable

Para specs utilizar la skill grilling (`/grill-me` es su alias para invocarla a mano)

Las skills del equipo están versionadas en `.claude/skills/` (grilling, grill-me, pitch); impeccable se instala aparte.

# Puntos de control de pivote

Antes de implementar un pivote o una idea de relevancia media o alta, usa la skill `pitch`: genera un texto breve que el integrante presenta en persona al equipo. Cualquiera puede invocarla a mano con `/pitch`.

**Activa el punto de control** (basta uno):
- Cambia la propuesta de valor o el usuario objetivo.
- Agrega, quita o cambia una funcionalidad visible en la demo.
- Cambia el flujo principal o la pantalla principal de la UI.
- Cambia el stack, la arquitectura o un contrato compartido (API, esquema de datos, estructura de carpetas).
- Implica un gasto relevante de créditos de Croma (ver `CROMA.md`).

**No lo activa:** bugs, ajustes de estilo, refactors internos ni cambios dentro del área propia que no afectan a otros.

**Para no frenar al equipo:**
- Pausa solo la parte del pedido que es pivote; lo demás sigue.
- Pregunta una sola vez por idea. Si el usuario responde `sin pitch`, sigue sin punto de control.
- `dale` aprueba; `no` descarta; `ajustar: …` reescribe el pitch.
- Las decisiones quedan en `docs/pivotes/`. Revísalas antes de proponer algo que las contradiga.

# Sincronización con el remoto

El hook `.claude/hooks/git-sync.sh` (registrado en `.claude/settings.json`) hace `git fetch` al abrir la sesión y, como máximo, cada 3 minutos en segundo plano. Avisa con un mensaje `[git-sync]` si tu rama o `origin/main` tienen commits que no tienes, o si otra rama remota modifica archivos que tú cambiaste.

Ante un aviso `[git-sync]`: infórmalo al usuario en una o dos líneas y sugiere cómo integrar. Integrar (pull, rebase, merge), hacer push o resolver conflictos lo decide siempre el usuario.
