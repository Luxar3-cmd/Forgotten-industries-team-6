#!/usr/bin/env bash
# Hook de Claude Code: mantiene al agente al tanto del remoto sin tocar el trabajo local.
# Solo hace `git fetch` (no integra nada) y avisa si hay drift o riesgo de conflicto.
# Uso: git-sync.sh session|prompt   (registrado en .claude/settings.json)
set -u
export GIT_TERMINAL_PROMPT=0	# sin credenciales guardadas, el fetch falla en silencio en vez de colgarse

modo="${1:-prompt}"
intervalo=180	# segundos mínimos entre fetches en modo prompt

cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0
git remote get-url origin >/dev/null 2>&1 || exit 0

sello="$(git rev-parse --git-common-dir)/claude-sync-fetch"
ultimo_aviso="$(git rev-parse --git-dir)/claude-sync-aviso"
ahora="$(date +%s)"
previo="$(cat "$sello" 2>/dev/null)"
[[ "$previo" =~ ^[0-9]+$ ]] || previo=0

# Fetch: síncrono al abrir la sesión; en segundo plano y con throttle en cada mensaje.
if [ "$modo" = session ]; then
	echo "$ahora" > "$sello"
	git fetch --prune --quiet origin >/dev/null 2>&1
elif [ $((ahora - previo)) -ge "$intervalo" ]; then
	echo "$ahora" > "$sello"
	nohup git fetch --prune --quiet origin </dev/null >/dev/null 2>&1 &
fi

rama="$(git symbolic-ref --quiet --short HEAD 2>/dev/null)"
upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)"
lineas=()

# 1. Drift: commits del remoto que la rama local no tiene.
if [ -n "$upstream" ]; then
	atras="$(git rev-list --count "HEAD..$upstream" 2>/dev/null || echo 0)"
	[ "$atras" -gt 0 ] && lineas+=("- Tu rama (${rama:-HEAD}) está $atras commit(s) atrás de $upstream.")
fi
if git rev-parse --verify --quiet origin/main >/dev/null && [ "$upstream" != origin/main ]; then
	atras_main="$(git rev-list --count HEAD..origin/main 2>/dev/null || echo 0)"
	[ "$atras_main" -gt 0 ] && lineas+=("- origin/main tiene $atras_main commit(s) que tu rama no incluye.")
fi

# 2. Riesgo de conflicto: otras ramas remotas que tocan archivos que yo cambié.
mios="$(
	{
		git rev-parse --verify --quiet origin/main >/dev/null && git diff --name-only origin/main...HEAD 2>/dev/null
		git diff --name-only HEAD 2>/dev/null
	} | sort -u
)"
if [ -n "$mios" ]; then
	while read -r ref; do
		case "$ref" in origin | origin/HEAD) continue ;; esac
		suyos="$(git diff --name-only "HEAD...$ref" 2>/dev/null | sort -u)"
		[ -z "$suyos" ] && continue
		comunes="$(comm -12 <(printf '%s\n' "$mios") <(printf '%s\n' "$suyos"))"
		[ -z "$comunes" ] && continue
		total="$(printf '%s\n' "$comunes" | wc -l | tr -d ' ')"
		muestra="$(printf '%s\n' "$comunes" | head -5 | paste -sd, - | sed 's/,/, /g')"
		[ "$total" -gt 5 ] && muestra="$muestra (y $((total - 5)) más)"
		lineas+=("- $ref modifica archivos que tú también cambiaste: $muestra")
	done < <(git for-each-ref --format='%(refname:short)' refs/remotes/origin)
fi

# Sin novedades: silencio. En modo prompt, solo se avisa si el estado cambió.
if [ "${#lineas[@]}" -eq 0 ]; then
	rm -f "$ultimo_aviso"
	exit 0
fi
reporte="$(printf '%s\n' "${lineas[@]}")"
if [ "$modo" = prompt ] && [ "$reporte" = "$(cat "$ultimo_aviso" 2>/dev/null)" ]; then
	exit 0
fi
printf '%s\n' "$reporte" > "$ultimo_aviso"

echo "[git-sync] Estado respecto del remoto (según el último fetch):"
echo "$reporte"
echo "Avísale al usuario en una o dos líneas y sugiere cómo integrar (pull, rebase o merge). No integres, no hagas push ni resuelvas conflictos sin su confirmación."
exit 0
