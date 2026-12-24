#!/bin/bash
# Turns memory and code search on for this Mac.
#   install.sh                  key, indexes and the local web service for the T3 frontend
#   install.sh --frontend DIR   lets the frontend build in DIR use the service
#   install.sh --memory         keeps a note of the user's decisions per project; delete ~/.awesome-agent/memory to stop
#   install.sh --remove         turns the service off; the indexes stay in ~/.local/state/past
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
label=com.awesome-agent.recall
plist="$HOME/Library/LaunchAgents/$label.plist"
key="$HOME/.config/recall/token"
domain="gui/$(id -u)"
umask 077

case "${1:-}" in
  --remove)
    launchctl bootout "$domain/$label" 2>/dev/null || true
    rm -f "$plist" "$key"
    echo "Search service removed."
    ;;
  --frontend)
    [[ -f "${2:?folder of the frontend build}/index.html" ]] || { echo "No frontend build in $2" >&2; exit 1; }
    [[ -s "$key" ]] || { echo "Run install.sh first" >&2; exit 1; }
    printf '{"url":"http://127.0.0.1:5746","key":"%s"}\n' "$(cat "$key")" > "$2/stage-search.json"
    ;;
  --memory)
    mkdir -p "$here/../../memory" "$HOME/.local/state/past"
    /usr/bin/python3 - "$HOME/.claude/settings.json" "$here/../../shared/hooks/memory_notes.py" <<'PY'
import json
import os
import sys

path, hook = sys.argv[1], os.path.realpath(sys.argv[2])
with open(path) as file:
    settings = json.load(file)
for event, group, mode in (("SessionStart", {"matcher": "compact|clear"}, "start"), ("UserPromptSubmit", {}, "prompt")):
    groups = settings.setdefault("hooks", {}).setdefault(event, [])
    if not any("memory_notes.py" in each.get("command", "") for known in groups for each in known.get("hooks", [])):
        groups.append({**group, "hooks": [{"type": "command", "command": f"python3 {hook} {mode}", "timeout": 10}]})
with open(path + ".new", "w") as file:
    json.dump(settings, file, indent=2, ensure_ascii=False)
    file.write("\n")
os.replace(path + ".new", path)
PY
    echo "Memory is on: $(cd "$here/../../memory" && pwd)"
    ;;
  "")
    mkdir -p "$(dirname "$key")" "$HOME/Library/LaunchAgents"
    [[ -s "$key" ]] || openssl rand -hex 32 > "$key"
    /usr/bin/python3 "$here/past.py" "first run" > /dev/null
    /usr/bin/python3 "$here/find_code.py" --refresh
    /usr/bin/python3 - "$plist" "$label" "$here/server.py" <<'PY'
import plistlib
import sys

path, label, server = sys.argv[1:]
with open(path, "wb") as file:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": ["/usr/bin/python3", server, "--once"],
        "inetdCompatibility": {"Wait": False},
        "Sockets": {"Listeners": {"SockNodeName": "127.0.0.1", "SockServiceName": "5746", "SockFamily": "IPv4"}},
        "ProcessType": "Interactive",
    }, file)
PY
    launchctl bootout "$domain/$label" 2>/dev/null || true
    launchctl bootstrap "$domain" "$plist"
    echo "Search service is on."
    ;;
  *) sed -n '2,6p' "$0"; exit 2 ;;
esac
