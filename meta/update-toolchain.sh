#!/bin/bash

set -euo pipefail

export DO_NOT_TRACK=1
export DISABLE_TELEMETRY=1
export HOMEBREW_NO_ANALYTICS=1
export HOMEBREW_NO_ENV_HINTS=1
export NPM_CONFIG_UPDATE_NOTIFIER=false
export NPM_CONFIG_FUND=false
export NPM_CONFIG_AUDIT=false

NODE_INSTALLS="${TOOLCHAIN_NODE_INSTALLS:-$HOME/.local/share/mise/installs/node}"
BUN_GLOBAL_PKG="${TOOLCHAIN_BUN_GLOBAL_DIR:-${BUN_INSTALL:-$HOME/.bun}/install/global}"
read -r -a BREW_CASKS <<< "${TOOLCHAIN_BREW_CASKS:-claude-code claude-code@latest codex antigravity antigravity-cli}"
read -r -a BREW_FORMULAE <<< "${TOOLCHAIN_BREW_FORMULAE:-opencode}"
read -r -a MISE_TOOLS <<< "${TOOLCHAIN_MISE_TOOLS:-npm:@google/gemini-cli gh supabase uv yt-dlp deno}"
DRY_RUN=false

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        -d|--dry-run)
            DRY_RUN=true
            ;;
        *)
            echo "Unknown parameter: $1"
            exit 1
            ;;
    esac
    shift
done

BREW_UPDATED=false

ensure_brew_updated() {
    if [ "$BREW_UPDATED" = false ]; then
        brew update -q >/dev/null
        BREW_UPDATED=true
    fi
}

update_brew_casks() {
    command -v brew >/dev/null 2>&1 || return 0

    local installed=()
    local cask
    for cask in "${BREW_CASKS[@]}"; do
        if brew list --cask "$cask" >/dev/null 2>&1; then
            installed+=("$cask")
        fi
    done
    [ "${#installed[@]}" -gt 0 ] || return 0

    ensure_brew_updated
    local outdated
    outdated="$(brew outdated --cask --greedy --verbose "${installed[@]}" || true)"
    if [ -z "$outdated" ]; then
        echo "current: brew casks ${installed[*]}"
        return 0
    fi

    printf '%s\n' "$outdated"
    if [ "$DRY_RUN" = false ]; then
        local previous=()
        for cask in "${installed[@]}"; do
            previous+=("$(brew list --cask --versions "$cask" | awk '{print $NF}')")
        done
        HOMEBREW_NO_AUTO_UPDATE=1 brew upgrade --cask --greedy "${installed[@]}"
        local i
        for i in "${!installed[@]}"; do
            keep_old_cask_paths "${installed[$i]}" "${previous[$i]}"
        done
    fi
}

update_brew_formulae() {
    command -v brew >/dev/null 2>&1 || return 0

    local installed=()
    local formula
    for formula in "${BREW_FORMULAE[@]}"; do
        if brew list --formula "$formula" >/dev/null 2>&1; then
            installed+=("$formula")
        fi
    done
    [ "${#installed[@]}" -gt 0 ] || return 0

    ensure_brew_updated
    local outdated
    outdated="$(brew outdated --formula --verbose "${installed[@]}" || true)"
    if [ -z "$outdated" ]; then
        echo "current: brew formulae ${installed[*]}"
        return 0
    fi

    printf '%s\n' "$outdated"
    local dry_plan
    dry_plan="$(HOMEBREW_NO_AUTO_UPDATE=1 brew upgrade --dry-run "${installed[@]}" 2>&1 || true)"
    if grep -q "would build from source" <<<"$dry_plan"; then
        echo "skipped: brew formulae ${installed[*]} (no bottle; would build from source)"
        return 0
    fi
    if [ "$DRY_RUN" = false ]; then
        HOMEBREW_NO_AUTO_UPDATE=1 brew upgrade "${installed[@]}"
    fi
}

update_agy() {
    if command -v brew >/dev/null 2>&1 && brew list --cask antigravity-cli >/dev/null 2>&1; then
        return 0
    fi
    command -v agy >/dev/null 2>&1 || return 0

    local current after
    current="$(agy --version 2>/dev/null | head -n 1 || true)"
    if [ "$DRY_RUN" = true ]; then
        echo "dry-run: agy ${current:-unknown} (would run agy update)"
        return 0
    fi

    agy update </dev/null
    after="$(agy --version 2>/dev/null | head -n 1 || true)"
    if [ "$current" = "$after" ]; then
        echo "current: agy $after"
    else
        echo "updated: agy $current -> $after"
    fi
}

update_mise_tools() {
    command -v mise >/dev/null 2>&1 || return 0
    [ "${#MISE_TOOLS[@]}" -gt 0 ] || return 0

    local outdated_json
    outdated_json="$(mise outdated --json 2>/dev/null || echo "{}")"
    local to_upgrade=()
    local line
    while IFS= read -r line; do
        [ -n "$line" ] || continue
        local kind name info
        kind="${line%%|*}"
        info="${line#*|}"
        if [ "$kind" = "outdated" ]; then
            name="${info%% *}"
            echo "outdated: mise $info"
            to_upgrade+=("$name")
        else
            echo "current: mise $info"
        fi
    done < <(python3 - "$outdated_json" "${MISE_TOOLS[@]}" <<'PY'
import json, sys

data = json.loads(sys.argv[1] or "{}")
targets = sys.argv[2:]
outdated = []
current = []
for name in targets:
    entry = data.get(name)
    if entry:
        outdated.append((name, entry.get("current", "?"), entry.get("latest", "?")))
    else:
        current.append(name)
for name, cur, lat in outdated:
    print(f"outdated|{name} {cur} -> {lat}")
if not outdated and current:
    print(f"current|{' '.join(current)}")
PY
    )

    if [ "${#to_upgrade[@]}" -gt 0 ] && [ "$DRY_RUN" = false ]; then
        mise upgrade "${to_upgrade[@]}"
    fi
}

keep_old_cask_paths() {
    local caskroom
    caskroom="$(brew --caskroom)/$1"
    [ -d "$caskroom" ] || return 0

    local current
    current="$(brew list --cask --versions "$1" | awk '{print $NF}')"
    [ -n "$current" ] && [ -d "$caskroom/$current" ] || return 0

    local entry
    for entry in "$caskroom"/*; do
        [ "$(basename "$entry")" = "$current" ] && continue
        if [ -L "$entry" ]; then
            ln -sfn "$caskroom/$current" "$entry"
            echo "repointed: $entry -> $current"
        fi
    done
    if [ -n "$2" ] && [ "$2" != "$current" ] && [ ! -e "$caskroom/$2" ]; then
        ln -s "$caskroom/$current" "$caskroom/$2"
        echo "kept path: $caskroom/$2 -> $current"
    fi
}

active_agent_browser_sessions() {
    command -v agent-browser >/dev/null 2>&1 || return 0
    agent-browser session list 2>/dev/null | python3 -c '
import sys
sessions = []
for raw in sys.stdin:
    line = raw.strip()
    if not line or line == "Active sessions:" or line.lower().startswith("no active sessions"):
        continue
    sessions.append(line)
print(" ".join(sessions))
'
}

update_agent_browser() {
    local active
    active="$(active_agent_browser_sessions)"
    if [ -n "$active" ]; then
        echo "skipped: agent-browser (active sessions: $active)"
        return 0
    fi

    local latest=""
    if [ -d "$NODE_INSTALLS" ]; then
        local seen=""
        local dir real package current
        for dir in "$NODE_INSTALLS"/*/; do
            real="$(cd "$dir" && pwd -P)"
            case " $seen " in
                *" $real "*) continue ;;
            esac
            seen="$seen $real"

            package="$real/lib/node_modules/agent-browser/package.json"
            [ -f "$package" ] || continue

            current="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$package")"
            if [ -z "$latest" ]; then
                latest="$("$real/bin/npm" view agent-browser version)"
            fi

            if [ "$current" = "$latest" ]; then
                echo "current: $real agent-browser $current"
                continue
            fi

            echo "outdated: $real agent-browser $current -> $latest"
            if [ "$DRY_RUN" = false ]; then
                "$real/bin/npm" install -g "agent-browser@$latest"
            fi
        done
    fi

    local bun_pkg="$BUN_GLOBAL_PKG/node_modules/agent-browser/package.json"
    if [ -f "$bun_pkg" ] && command -v bun >/dev/null 2>&1; then
        local bun_current
        bun_current="$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["version"])' "$bun_pkg")"
        if [ -z "$latest" ]; then
            latest="$(npm view agent-browser version 2>/dev/null || true)"
        fi
        if [ -z "$latest" ] || [ "$bun_current" = "$latest" ]; then
            echo "current: $BUN_GLOBAL_PKG agent-browser $bun_current"
        else
            echo "outdated: $BUN_GLOBAL_PKG agent-browser $bun_current -> $latest"
            if [ "$DRY_RUN" = false ]; then
                bun add -g "agent-browser@$latest"
            fi
        fi
    fi
}

update_brew_casks
update_brew_formulae
update_agy
update_mise_tools
update_agent_browser
echo "skills CLI latest: $(npm view skills version)"
