# Pivotes

Registro de propuestas de pivote o ideas de relevancia media o alta. Hay un archivo por propuesta, así que no hay conflictos entre los 4.

- **Nombre:** `AAAA-MM-DD-HHMM-<autor>-<slug>.md`, con la hora de creación (`date +%Y-%m-%d-%H%M`), el autor y un slug corto, ambos en kebab-case.
- **Estados:** `propuesto` → `aprobado` | `descartado`. Si se ajusta, se edita el mismo archivo y vuelve a `propuesto`. Un `propuesto` no está aprobado: nadie lo implementa.
- **Al cerrarlo:** commitear y pushear el archivo por separado, para que el resto del equipo y sus agentes vean la decisión.
- **Quién lo crea:** la skill `/pitch`, o a mano con la plantilla de abajo si no usas Claude.
- Los criterios que activan un pitch están en `CLAUDE.md`.

## Plantilla

```markdown
# <Título corto>

- **Estado:** propuesto
- **Propone:** <git config user.name>
- **Fecha:** AAAA-MM-DD HH:MM

## Pitch (para decir en voz alta, 80-120 palabras)

<Prosa corrida, sin viñetas: qué propongo, por qué, qué cambia, cuánto cuesta y a quién afecta, qué se descarta, y la decisión que pido: sí, no o ajustar.>

## Detalle

- **Qué cambia:** funcionalidad / UI / arquitectura.
- **Costo:** tiempo estimado; integrantes y áreas del repo afectadas.
- **Se descarta:** …

<Boceto ASCII opcional si cambia la UI.>

## Decisión

<Se completa al cerrar: aprobado / descartado / ajustes pedidos.>
```
