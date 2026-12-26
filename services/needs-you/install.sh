#!/bin/bash
# Pings the user when a T3 session on this Mac waits for a decision.
#   install.sh            turns it on; shared/needs-you.local.json must name the sending command
#   install.sh --remove   turns it off; the list of sent questions stays
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
label=com.awesome-agent.needs-you
plist="$HOME/Library/LaunchAgents/$label.plist"
state="$HOME/.local/state/needs-you"
domain="gui/$(id -u)"

stop_job() {
  launchctl bootout "$domain/$label" 2>/dev/null || true
  for _ in $(seq 1 100); do
    launchctl print "$domain/$label" > /dev/null 2>&1 || return 0
    sleep 1
  done
  echo "The running pass does not end; try again in a minute." >&2
  exit 1
}

case "${1:-}" in
  --remove)
    stop_job
    rm -f "$plist"
    echo "Questions are no longer sent."
    ;;
  "")
    /usr/bin/python3 -c 'import json, sys; sys.exit(not json.load(open(sys.argv[1])).get("command"))' "$here/../../shared/needs-you.local.json" \
      || { echo "shared/needs-you.local.json does not name the sending command; see README.md" >&2; exit 1; }
    /usr/bin/python3 -B "$here/needs_you.py" --dry-run > /dev/null
    stop_job
    mkdir -p "$HOME/Library/LaunchAgents" "$state"
    chmod 700 "$state"
    /usr/bin/python3 - "$plist" "$label" "$here/needs_you.py" "$state/errors.log" <<'PY'
import plistlib
import sys

path, label, program, errors = sys.argv[1:]
with open(path, "wb") as file:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": ["/usr/bin/python3", "-B", program],
        "StartInterval": 120,
        "ProcessType": "Background",
        "StandardErrorPath": errors,
    }, file)
PY
    launchctl bootstrap "$domain" "$plist"
    echo "Questions are sent from now on."
    ;;
  *) sed -n '2,4p' "$0"; exit 2 ;;
esac
