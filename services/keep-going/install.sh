#!/bin/bash
# Continues stopped T3 sessions on this Mac by itself.
#   install.sh            turns it on; stops from before this moment are left alone
#   install.sh --remove   turns it off
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
label=com.awesome-agent.keep-going
plist="$HOME/Library/LaunchAgents/$label.plist"
state="$HOME/.local/state/keep-going"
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
    rm -f "$plist" "$state/state.json"
    echo "Stopped sessions are no longer continued."
    ;;
  "")
    [[ -x "$HOME/.t3/bin/t3" ]] || { echo "T3's own command is missing: $HOME/.t3/bin/t3" >&2; exit 1; }
    /usr/bin/python3 "$here/keep_going.py" --dry-run > /dev/null
    [[ -e "$here/../../shared/work-ticks.local.json" ]] || echo "Note: no shared/work-ticks.local.json here, so no session has work hours."
    stop_job
    mkdir -p "$HOME/Library/LaunchAgents" "$state"
    [[ -s "$state/state.json" ]] || printf '{"enabled_at": "%s", "threads": {}, "hosts": {}}\n' "$(date -u +%Y-%m-%dT%H:%M:%S.000Z)" > "$state/state.json"
    /usr/bin/python3 - "$plist" "$label" "$here/keep_going.py" "$state/errors.log" <<'PY'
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
    echo "Stopped sessions are continued from now on."
    ;;
  *) sed -n '2,4p' "$0"; exit 2 ;;
esac
