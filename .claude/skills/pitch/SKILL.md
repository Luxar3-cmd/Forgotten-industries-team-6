---
name: pitch
description: Punto de control de pivote. Genera un pitch breve, para decir en voz alta, que el integrante presenta al equipo antes de aplicar un pivote o una idea de relevancia media o alta (criterios en CLAUDE.md). Úsala cuando un pedido cumpla esos criterios, o cuando el usuario escriba /pitch, «quiero pitchear», «propuesta para el equipo» o «pivote».
---

# Pitch de pivote

El objetivo es alinear al equipo sin frenarlo. Los criterios que activan el pitch y las reglas de bloqueo están en `CLAUDE.md` («Puntos de control de pivote»). Esta skill es el procedimiento.

## Pasos

1. **Aclarar solo si hace falta.** Si la idea es ambigua, haz como máximo 2 preguntas con AskUserQuestion. Si está clara, no preguntes.
2. **Reunir contexto** sin pedirle datos al usuario:
   - Lee `docs/pivotes/` para no contradecir decisiones ya aprobadas sin decirlo. Si las contradice, menciónalo en el pitch.
   - Estima qué áreas del repo toca y a qué integrantes afecta. Usa `git log` sobre esas rutas para ver quién trabaja ahí.
3. **Escribir el pitch:** 80 a 120 palabras de prosa corrida, sin markdown ni viñetas, porque se dice en voz alta en persona. Debe cubrir en este orden:
   1. Qué propongo, en una frase.
   2. Por qué, ligado al problema o a la demo.
   3. Qué cambia: funcionalidad o interfaz.
   4. Costo: tiempo estimado, a quién afecta y qué áreas toca.
   5. Qué se descarta o se deja de hacer.
   6. La decisión que se pide: sí, no o ajustar.
4. **Registrar** en `docs/pivotes/<AAAA-MM-DD-HHMM>-<autor>-<slug>.md` con la plantilla de `docs/pivotes/README.md`. Saca la hora de `date +%Y-%m-%d-%H%M` y el autor de `git config user.name` (en kebab-case, para el nombre del archivo). El estado inicial es `propuesto`. Si cambia la interfaz, el boceto ASCII va en el archivo, no en el texto hablado.
5. **Entregar** en el chat el texto del pitch en un bloque citado, listo para leer, junto con la ruta del archivo. Termina con una línea: «Cuando el equipo decida, responde *dale* (aprobado), *no* (descartado), *ajustar: …* o *sin pitch*».
6. **En el mismo turno,** haz la parte del pedido que no es pivote ni depende de él, y termina el turno. No implementes la parte que es pivote.
7. **Cerrar** según la respuesta. Si llega en otra sesión, busca en `docs/pivotes/` el archivo `propuesto` más reciente de ese autor y confirma en una línea que es ese:
   - `dale`: estado `aprobado`, anota la decisión e implementa.
   - `no`: estado `descartado`, anota el motivo si lo dio y no implementes.
   - `ajustar: …`: actualiza el pitch en el mismo archivo y vuelve al paso 5.
   - `sin pitch`: si el archivo no está commiteado, bórralo; si ya lo está, márcalo `descartado` con la nota «omitido (sin pitch)». Sigue sin punto de control.

No hagas commit ni push por tu cuenta. Al cerrar, sugiere commitear y pushear el archivo del pitch por separado, para que los agentes de los demás vean la decisión; va sin co-autoría de Claude.
