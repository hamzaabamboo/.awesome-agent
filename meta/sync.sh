#!/bin/bash

set -euo pipefail

TARGET_ROOT="${TARGET_ROOT:-$HOME}"
PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOCAL_SHARED_SKILLS="${LOCAL_SHARED_SKILLS:-$PROJECT_ROOT/shared/local-skills}"
CORE_PROFILE="$PROJECT_ROOT/shared/core_profile.md"
SKILL_SYSTEM="$PROJECT_ROOT/shared/skill_system.md"
AGENT_SKILLS_BLOCK="$PROJECT_ROOT/shared/agent_skills.md"
AGENTS_MD="${AGENTS_MD:-$PROJECT_ROOT/shared/AGENTS.md}"
REMOTE_SKILLS_INSTALLER="$PROJECT_ROOT/meta/install-remote-skills.sh"
BUILD_ROOT="${PROJECT_TEMP_DIR:-$PROJECT_ROOT/.build}"
BUILD_SKILLS_DIR="$BUILD_ROOT/skills"
VERBOSE=false
CLEAN=false
DRY_RUN=false
YES=false
SKILLS_ONLY=false
SKIP_REMOTE_SKILLS_INSTALL="${SKIP_REMOTE_SKILLS_INSTALL:-false}"

while [[ "$#" -gt 0 ]]; do
    case "$1" in
        -v|--verbose)
            VERBOSE=true
            echo "Verbose mode enabled."
            ;;
        -c|--clean)
            CLEAN=true
            echo "Clean mode enabled."
            ;;
        -d|--dry-run)
            DRY_RUN=true
            echo "Dry run mode enabled."
            ;;
        -y|--yes)
            YES=true
            ;;
        --skills-only)
            SKILLS_ONLY=true
            ;;
        *)
            echo "Unknown parameter: $1"
            exit 1
            ;;
    esac
    shift
done

if [ "$SKILLS_ONLY" = true ] && [ "$CLEAN" = true ]; then
    echo "--skills-only cannot be combined with --clean" >&2
    exit 1
fi

if [ "$SKILLS_ONLY" = true ] && [ -L "$TARGET_ROOT/.claude/skills" ]; then
    echo "--skills-only requires a directory at $TARGET_ROOT/.claude/skills; preserving existing symlink" >&2
    exit 1
fi

log() {
    if [ "$VERBOSE" = true ]; then
        echo "$1"
    fi
}

run() {
    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] $*"
        return 0
    fi
    "$@"
}

reset_dir() {
    local path="$1"
    if [ -L "$path" ] || [ -f "$path" ]; then
        run rm -f "$path"
    elif [ -d "$path" ]; then
        run rm -rf "$path"
    fi
    run mkdir -p "$path"
}

link_path() {
    local source="$1"
    local target="$2"
    run mkdir -p "$(dirname "$target")"
    if [ -e "$target" ] || [ -L "$target" ]; then
        run rm -rf "$target"
    fi
    run ln -s "$source" "$target"
}

clean_broken_symlinks() {
    for root in \
        "$TARGET_ROOT/.claude" \
        "$TARGET_ROOT/.gemini" \
        "$TARGET_ROOT/.agent" \
        "$TARGET_ROOT/.agents" \
        "$TARGET_ROOT/.codex"
    do
        if [ ! -d "$root" ]; then
            continue
        fi

        find "$root" -type l ! -exec test -e {} \; -print 2>/dev/null | while read -r broken_link; do
            log "Removing broken symlink: $broken_link"
            run rm -f "$broken_link"
        done
    done
}

clean_claude_paths() {
    local claude_dir="$TARGET_ROOT/.claude"
    local commands_path="$claude_dir/commands"
    local rules_path="$claude_dir/rules"

    if [ -L "$commands_path" ] && [ "$(readlink "$commands_path")" != "$claude_dir/commands" ]; then
        log "Removing Claude commands link not managed by this repo: $commands_path"
        run rm -f "$commands_path"
    fi

    if [ -L "$rules_path" ]; then
        log "Removing Claude rules link not managed by this repo: $rules_path"
        run rm -f "$rules_path"
    fi
}

clean_legacy_skill_links() {
    for path in \
        "$TARGET_ROOT/.claude/skills" \
        "$TARGET_ROOT/.gemini/skills" \
        "$TARGET_ROOT/.gemini/antigravity/skills" \
        "$TARGET_ROOT/.codex/skills"
    do
        if [ -L "$path" ]; then
            run rm -rf "$path"
        fi
    done
}

install_remote_skills() {
    if [ "$SKIP_REMOTE_SKILLS_INSTALL" = true ]; then
        log "Skipping remote skills install."
        return 0
    fi

    if [ ! -x "$REMOTE_SKILLS_INSTALLER" ]; then
        echo "Remote skills installer not found: $REMOTE_SKILLS_INSTALLER" >&2
        exit 1
    fi

    if [ "$DRY_RUN" = true ]; then
        "$REMOTE_SKILLS_INSTALLER" --dry-run
        return 0
    fi

    "$REMOTE_SKILLS_INSTALLER"
}

normalize_skill() {
    local skill_root="$1"
    local skill_name="$2"
    local skill_file="$skill_root/SKILL.md"

    if [ ! -f "$skill_file" ]; then
        return 0
    fi

    python3 - "$skill_file" "$skill_name" <<'PY'
import pathlib
import re
import sys

path = pathlib.Path(sys.argv[1])
skill_name = sys.argv[2]
text = path.read_text()

if text.startswith('---'):
    parts = text.split('---', 2)
    if len(parts) == 3:
        frontmatter = parts[1].strip().splitlines()
        body = parts[2].lstrip('\n')
        updated = []
        seen_name = False
        for line in frontmatter:
            if re.match(r'^name\s*:', line):
                updated.append(f'name: {skill_name}')
                seen_name = True
            else:
                updated.append(line)
        if not seen_name:
            updated.insert(0, f'name: {skill_name}')
        path.write_text('---\n' + '\n'.join(updated).strip() + '\n---\n\n' + body)
        sys.exit(0)

path.write_text(f'---\nname: {skill_name}\n---\n\n{text}')
PY

    if [ -d "$skill_root/rules" ]; then
        python3 - "$skill_file" "$skill_root/rules" <<'PY'
import pathlib
import sys

skill_path = pathlib.Path(sys.argv[1])
rules_dir = pathlib.Path(sys.argv[2])
parts = skill_path.read_text().split('---', 2)
if len(parts) != 3:
    sys.exit(0)
header = '---' + parts[1] + '---'
body = parts[2].strip()
rules = []
for rule in sorted(rules_dir.glob('*.md')):
    rules.append(rule.read_text().strip())
chunks = [chunk for chunk in [body] + rules if chunk]
skill_path.write_text(header + '\n\n' + '\n\n'.join(chunks) + '\n')
PY
    fi
}

copy_skill_dir() {
    local src="$1"
    local dest_root="$2"
    local skill_name
    skill_name="$(basename "$src")"
    run mkdir -p "$dest_root/$skill_name"
    run cp -R "$src/." "$dest_root/$skill_name/"
    if [ "$DRY_RUN" = false ]; then
        normalize_skill "$dest_root/$skill_name" "$skill_name"
    fi
}

copy_skill_file() {
    local src="$1"
    local dest_root="$2"
    local skill_name
    skill_name="$(basename "${src%.md}")"
    run mkdir -p "$dest_root/$skill_name"
    run cp "$src" "$dest_root/$skill_name/SKILL.md"
    if [ "$DRY_RUN" = false ]; then
        normalize_skill "$dest_root/$skill_name" "$skill_name"
    fi
}

process_skill_source() {
    local source_dir="$1"
    local dest_root="$2"

    if [ ! -d "$source_dir" ]; then
        return 0
    fi

    find "$source_dir" -mindepth 1 -maxdepth 1 | sort | while read -r entry; do
        if [ -d "$entry" ]; then
            copy_skill_dir "$entry" "$dest_root"
        elif [[ "$entry" == *.md ]]; then
            copy_skill_file "$entry" "$dest_root"
        fi
    done
}

sync_agents_skill_links() {
    local agents_skills="$TARGET_ROOT/.agents/skills"

    if [ -L "$agents_skills" ]; then
        run rm -f "$agents_skills"
    fi

    run mkdir -p "$agents_skills"

    if [ ! -d "$BUILD_SKILLS_DIR" ]; then
        return 0
    fi

    find "$BUILD_SKILLS_DIR" -mindepth 1 -maxdepth 1 -type d | sort | while read -r skill_dir; do
        local skill_name
        local target
        skill_name="$(basename "$skill_dir")"
        target="$agents_skills/$skill_name"

        if [ -e "$target" ] && [ ! -L "$target" ]; then
            log "Preserving existing global skill: $target"
            continue
        fi

        link_path "$skill_dir" "$target"
    done
}

sync_relative_skill_links() {
    local skills_root="$1"
    local link_prefix="$2"
    local label="$3"
    local source_root="${4:-$BUILD_SKILLS_DIR}"

    run mkdir -p "$skills_root"

    if [ ! -d "$source_root" ]; then
        return 0
    fi

    find -L "$source_root" -mindepth 1 -maxdepth 1 -type d ! -name '.*' | sort | while read -r skill_dir; do
        local skill_name
        local target
        skill_name="$(basename "$skill_dir")"
        target="$skills_root/$skill_name"

        if [ -e "$target" ] && [ ! -L "$target" ]; then
            log "Preserving existing $label skill: $target"
            continue
        fi

        if [ -L "$target" ]; then
            run rm -f "$target"
        fi

        run ln -s "$link_prefix/.agents/skills/$skill_name" "$target"
    done
}

sync_claude_skill_links() {
    sync_relative_skill_links "$TARGET_ROOT/.claude/skills" "../.." "Claude"
}

sync_claude_extra_config_dirs() {
    local primary="$TARGET_ROOT/.claude"
    local dir entry name
    for dir in "$TARGET_ROOT"/.claude-*/; do
        dir="${dir%/}"
        [ -d "$dir" ] && [ ! -L "$dir" ] || continue
        link_path "$AGENTS_MD" "$dir/CLAUDE.md"
        for name in settings.json hooks commands; do
            [ -e "$primary/$name" ] && link_path "$primary/$name" "$dir/$name"
        done
        run mkdir -p "$dir/skills"
        for entry in "$dir"/skills/*; do
            [ -L "$entry" ] && [ ! -e "$entry" ] && run rm -f "$entry"
        done
        for entry in "$primary"/skills/*; do
            name="$(basename "$entry")"
            [ "$name" = synced ] && continue
            link_path "$entry" "$dir/skills/$name"
        done
    done
}

sync_antigravity_skill_links() {
    sync_relative_skill_links "$TARGET_ROOT/.gemini/config/skills" "../../.." "Antigravity" "$TARGET_ROOT/.agents/skills"
}

sync_hermes_skills() {
    local agents_skills
    agents_skills="$(python3 -c 'import json, sys; print(json.dumps([sys.argv[1]]))' "$TARGET_ROOT/.agents/skills")"

    if [ "$TARGET_ROOT" != "$HOME" ]; then
        log "Skipping Hermes config for non-home target: $TARGET_ROOT"
        return 0
    fi

    if ! command -v hermes >/dev/null 2>&1; then
        log "Hermes CLI not found; skipping Hermes skill registration."
        return 0
    fi

    run hermes config set skills.external_dirs "$agents_skills"
}

render_agents_prompt() {
    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] render $AGENTS_MD"
        log "[dry-run] append $AGENT_SKILLS_BLOCK"
        return 0
    fi

    cat "$CORE_PROFILE" > "$AGENTS_MD"
    printf '\n' >> "$AGENTS_MD"
    cat "$SKILL_SYSTEM" >> "$AGENTS_MD"

    local machine machine_file
    machine="${AGENT_MACHINE:-$(hostname -s | tr '[:upper:]' '[:lower:]')}"
    for machine_file in "$PROJECT_ROOT/shared/machines/$machine.md" "$PROJECT_ROOT/shared/machines/$machine.local.md"; do
        [ -f "$machine_file" ] || continue
        printf '\n' >> "$AGENTS_MD"
        cat "$machine_file" >> "$AGENTS_MD"
    done

    python3 - "$BUILD_SKILLS_DIR" >> "$AGENTS_MD" <<'PY'
import pathlib
import re
import sys

skills_dir = pathlib.Path(sys.argv[1])
skill_dirs = sorted([p for p in skills_dir.iterdir() if p.is_dir()]) if skills_dir.exists() else []

print("\n## Repo-Local Skills\n")

if not skill_dirs:
    print("- None")
    sys.exit(0)

for skill_dir in skill_dirs:
    skill_file = skill_dir / "SKILL.md"
    description = ""
    if skill_file.exists():
        text = skill_file.read_text()
        match = re.search(r"^description:\s*(.*)$", text, re.MULTILINE)
        if match:
            description = match.group(1).strip()
    line = f"- `{skill_dir.name}`"
    if description:
        line += f": {description}"
    print(line)
PY

    printf '\n' >> "$AGENTS_MD"
    cat "$AGENT_SKILLS_BLOCK" >> "$AGENTS_MD"
}

sync_claude_commands() {
    local claude_dir="$TARGET_ROOT/.claude"
    reset_dir "$claude_dir/commands"
}

sync_gemini_commands() {
    local gemini_dir="$TARGET_ROOT/.gemini/extensions/init-repo/commands"
    local extension_dir="$TARGET_ROOT/.gemini/extensions/init-repo"
    local extension_file="$extension_dir/gemini-extension.json"
    reset_dir "$gemini_dir"

    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] generate $extension_file"
    else
        cat > "$extension_file" <<'JSON'
{
  "name": "init-repo",
  "description": "Repo setup commands managed by .awesome-agent.",
  "version": "1.0.0"
}
JSON
    fi

    if [ ! -d "$PROJECT_ROOT/shared/commands" ]; then
        return 0
    fi

    find "$PROJECT_ROOT/shared/commands" -maxdepth 1 -type f -name '*.md' | sort | while read -r cmd_path; do
        local cmd_name
        cmd_name="$(basename "${cmd_path%.md}")"
        if [ "$DRY_RUN" = true ]; then
            log "[dry-run] generate $gemini_dir/$cmd_name.toml"
            continue
        fi

        python3 - "$cmd_path" "$gemini_dir/$cmd_name.toml" <<'PY'
import json
import pathlib
import re
import sys

source = pathlib.Path(sys.argv[1])
target = pathlib.Path(sys.argv[2])
raw = source.read_text()
description = "Agent command"
match = re.search(r'^description:\s*(.*)$', raw, re.MULTILINE)
if match:
    description = match.group(1).strip()
content = raw
if raw.startswith('---'):
    parts = raw.split('---', 2)
    if len(parts) == 3:
        content = parts[2].strip()
target.write_text(
    f'description = {json.dumps(description)}\n'
    'prompt = """\n'
    + content +
    '\n"""\n'
)
PY
    done
}

sync_wrappers() {
    local source_dir="$PROJECT_ROOT/shared/wrappers"
    local target_dir="$TARGET_ROOT/.local/bin"

    if [ ! -d "$source_dir" ]; then
        return 0
    fi

    run mkdir -p "$target_dir"

    find "$source_dir" -mindepth 1 -maxdepth 1 -type f | sort | while read -r wrapper; do
        local name
        name="$(basename "$wrapper")"
        link_path "$wrapper" "$target_dir/$name"
    done
}

sync_launch_agents() {
    local launch_agents="$TARGET_ROOT/Library/LaunchAgents"
    local plist="$launch_agents/com.awesome-agent.pxpipe.plist"
    local home="$TARGET_ROOT"

    run mkdir -p "$launch_agents"
    run mkdir -p "$home/.pxpipe"

    if [ "$DRY_RUN" = true ]; then
        log "[dry-run] generate $plist"
        return 0
    fi

    python3 - "$plist" "$home" <<'PY'
import pathlib
import plistlib
import sys

plist = pathlib.Path(sys.argv[1])
home = sys.argv[2]
path = [
    f"{home}/.local/share/mise/installs/node/22/bin",
    "/opt/homebrew/bin",
    "/usr/local/bin",
    "/usr/bin",
    "/bin",
]
data = {
    "Label": "com.awesome-agent.pxpipe",
    "ProgramArguments": ["/usr/bin/env", "npx", "-y", "pxpipe-proxy"],
    "EnvironmentVariables": {
        "HOME": home,
        "PATH": ":".join(path),
    },
    "WorkingDirectory": home,
    "RunAtLoad": True,
    "KeepAlive": True,
    "ThrottleInterval": 10,
    "StandardOutPath": f"{home}/.pxpipe/launchd.out.log",
    "StandardErrorPath": f"{home}/.pxpipe/launchd.err.log",
}
plist.write_bytes(plistlib.dumps(data, sort_keys=False))
PY
}

echo "Standardizing skills..."

if [ "$YES" = false ]; then
    log "Running without --yes."
fi

if [ "$CLEAN" = true ]; then
    clean_broken_symlinks
fi

if [ "$SKILLS_ONLY" = false ]; then
    clean_claude_paths
fi

run rm -rf "$BUILD_SKILLS_DIR"
run mkdir -p "$BUILD_SKILLS_DIR"

process_skill_source "$LOCAL_SHARED_SKILLS" "$BUILD_SKILLS_DIR"

render_agents_prompt

run mkdir -p "$TARGET_ROOT/.agent"
link_path "$BUILD_SKILLS_DIR" "$TARGET_ROOT/.agent/skills"
run mkdir -p "$TARGET_ROOT/.agents"
sync_agents_skill_links
if [ "$SKILLS_ONLY" = false ]; then
    sync_hermes_skills
fi

for agent in gemini claude; do
    run mkdir -p "$TARGET_ROOT/.$agent"
done

sync_claude_skill_links
sync_antigravity_skill_links

link_path "$AGENTS_MD" "$TARGET_ROOT/.claude/CLAUDE.md"
sync_claude_extra_config_dirs
link_path "$AGENTS_MD" "$TARGET_ROOT/.gemini/GEMINI.md"

if [ "$SKILLS_ONLY" = false ]; then
    sync_claude_commands
    sync_gemini_commands
fi
# sync_wrappers
# sync_launch_agents

if [ "$SKILLS_ONLY" = false ]; then
    reset_dir "$TARGET_ROOT/.claude/rules"
fi
link_path "$AGENTS_MD" "$TARGET_ROOT/.codex/AGENTS.md"
link_path "$PROJECT_ROOT/shared/hooks/codex-hooks.json" "$TARGET_ROOT/.codex/hooks.json"
link_path "$PROJECT_ROOT/shared/hooks/antigravity-hooks.json" "$TARGET_ROOT/.gemini/config/hooks.json"
if [ "$SKILLS_ONLY" = false ]; then
    clean_legacy_skill_links
fi
install_remote_skills

echo "---"
echo "Sync complete."
echo "Canonical prompt: $AGENTS_MD"
echo "Canonical skills: $TARGET_ROOT/.agent/skills"
echo "Global skills: $TARGET_ROOT/.agents/skills"
echo "Antigravity skills: $TARGET_ROOT/.gemini/config/skills"
