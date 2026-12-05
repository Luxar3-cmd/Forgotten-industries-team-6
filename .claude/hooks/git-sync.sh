#!/usr/bin/env bash
# Hook de Claude Code: mantiene al agente al tanto del remoto sin tocar el trabajo local.
# Solo hace `git fetch` (no integra nada) y avisa si hay drift, riesgo de conflicto o si el fetch falla.
# Uso: git-sync.sh session|prompt   (registrado en .claude/settings.json)
set -u
export GIT_TERMINAL_PROMPT=0	# sin credenciales guardadas, el fetch falla en vez de quedarse esperando
[ -z "${GIT_SSH_COMMAND:-}" ] && export GIT_SSH_COMMAND="ssh -o BatchMode=yes -o ConnectTimeout=5"
export LC_ALL=C	# orden consistente entre sort y comm

modo="${1:-prompt}"
intervalo=180	# segundos mínimos entre fetches en modo prompt
max_refs=30	# ramas remotas analizadas (las de commit más reciente)
max_lineas=8	# ramas listadas en el aviso

cd "${CLAUDE_PROJECT_DIR:-.}" 2>/dev/null || exit 0
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0
git remote get-url origin >/dev/null 2>&1 || exit 0

g() { git -c core.quotepath=off "$@"; }

# Corta un comando que se cuelga (remoto que acepta la conexión y no responde).
con_timeout() {
	local s="$1"
	shift
	if command -v timeout >/dev/null 2>&1; then
		timeout "$s" "$@"
	elif command -v gtimeout >/dev/null 2>&1; then
		gtimeout "$s" "$@"
	else
		"$@"
	fi
}

hacer_fetch() {
	con_timeout "$1" git -c http.lowSpeedLimit=1000 -c http.lowSpeedTime=5 \
		fetch --prune --quiet origin </dev/null >/dev/null 2>&1
}

comun="$(git rev-parse --git-common-dir)"
sello="$comun/claude-sync-fetch"
pidf="$comun/claude-sync-fetch.pid"
estado_fetch="$comun/claude-sync-fetch.rc"
ultimo_aviso="$(git rev-parse --git-dir)/claude-sync-aviso"
ahora="$(date +%s)"
previo="$(cat "$sello" 2>/dev/null)"
if [[ "$previo" =~ ^[0-9]+$ ]]; then previo=$((10#$previo)); else previo=0; fi
[ "$previo" -gt "$ahora" ] && previo=0

# Fetch: síncrono y acotado al abrir la sesión; en segundo plano, con throttle y sin duplicarse, en cada mensaje.
if [ "$modo" = session ]; then
	echo "$ahora" > "$sello"
	hacer_fetch 8
	echo "$?" > "$estado_fetch"
elif [ $((ahora - previo)) -ge "$intervalo" ]; then
	pid="$(cat "$pidf" 2>/dev/null)"
	if ! { [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null; }; then
		echo "$ahora" > "$sello"
		(
			trap '' HUP
			hacer_fetch 30
			echo "$?" > "$estado_fetch"
			rm -f "$pidf"
		) </dev/null >/dev/null 2>&1 &
		echo "$!" > "$pidf"
	fi
fi

rama="$(git symbolic-ref --quiet --short HEAD 2>/dev/null)"
upstream="$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null)"
[ -n "$upstream" ] && ! git rev-parse --verify --quiet "$upstream" >/dev/null 2>&1 && upstream=""
hay_main=0
git rev-parse --verify --quiet origin/main >/dev/null && hay_main=1
lineas=()

# 0. El último fetch falló: el resto del aviso puede estar desactualizado.
rc="$(cat "$estado_fetch" 2>/dev/null)"
if [[ "$rc" =~ ^[0-9]+$ ]] && [ "$rc" -ne 0 ]; then
	lineas+=("- No pude hacer fetch de origin (código $rc: sin red, remoto caído o sin credenciales). Lo que sigue puede estar desactualizado.")
fi

# 1. Drift: commits del remoto que la rama local no tiene.
if [ -n "$upstream" ]; then
	atras="$(git rev-list --count "HEAD..$upstream" 2>/dev/null || echo 0)"
	[ "$atras" -gt 0 ] && lineas+=("- Tu rama (${rama:-HEAD}) está $atras commit(s) atrás de $upstream.")
fi
if [ "$hay_main" = 1 ] && [ "$upstream" != origin/main ]; then
	atras_main="$(git rev-list --count HEAD..origin/main 2>/dev/null || echo 0)"
	[ "$atras_main" -gt 0 ] && lineas+=("- origin/main tiene $atras_main commit(s) que tu rama no incluye.")
fi

# 2. Riesgo de conflicto: otras ramas remotas que tocan archivos que yo cambié (commiteados, sin commitear o nuevos).
mios="$(
	{
		[ "$hay_main" = 1 ] && g diff --name-only origin/main...HEAD 2>/dev/null
		g diff --name-only HEAD 2>/dev/null
		g ls-files --others --exclude-standard 2>/dev/null
	} | sort -u
)"
conflictos=()
if [ -n "$mios" ]; then
	while read -r ref; do
		case "$ref" in origin | origin/HEAD) continue ;; esac
		suyos="$(g diff --name-only "HEAD...$ref" 2>/dev/null | sort -u)"
		[ -z "$suyos" ] && continue
		comunes="$(comm -12 <(printf '%s\n' "$mios") <(printf '%s\n' "$suyos"))"
		# Descarta archivos cuyo contenido en la rama ya está en main (p. ej. rama squash-mergeada sin borrar).
		if [ -n "$comunes" ] && [ "$hay_main" = 1 ] && [ "$ref" != origin/main ]; then
			distintos="$(g diff --name-only origin/main "$ref" 2>/dev/null | sort -u)"
			comunes="$(comm -12 <(printf '%s\n' "$comunes") <(printf '%s\n' "$distintos"))"
		fi
		[ -z "$comunes" ] && continue
		total="$(printf '%s\n' "$comunes" | wc -l | tr -d ' ')"
		muestra="$(printf '%s\n' "$comunes" | head -5 | paste -sd ';' - | sed 's/;/; /g')"
		[ "$total" -gt 5 ] && muestra="$muestra (y $((total - 5)) más)"
		conflictos+=("- $ref modifica archivos que tú también cambiaste: $muestra")
	done < <(git for-each-ref --sort=-committerdate --count="$max_refs" --format='%(refname:short)' refs/remotes/origin)
fi
if [ "${#conflictos[@]}" -gt 0 ]; then
	lineas+=("${conflictos[@]:0:$max_lineas}")
	[ "${#conflictos[@]}" -gt "$max_lineas" ] && lineas+=("- (y $((${#conflictos[@]} - max_lineas)) rama(s) más con archivos en común)")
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

echo "[git-sync] Estado respecto del remoto (según el último fetch; en modo prompt puede ir un mensaje atrasado):"
echo "$reporte"
echo "Avísale al usuario en una o dos líneas y sugiere cómo integrar (pull, rebase o merge). No integres, no hagas push ni resuelvas conflictos sin su confirmación."
exit 0
