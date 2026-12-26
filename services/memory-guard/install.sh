#!/bin/bash
# Keeps a runaway job from filling this Mac's memory and disk, from login on and without any chat or T3.
#   install.sh            turns it on
#   install.sh --remove   turns it off
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
label=com.awesome-agent.memory-guard
plist="$HOME/Library/LaunchAgents/$label.plist"
state="$HOME/.local/state/memory-guard"
domain="gui/$(id -u)"

stop_job() {
  launchctl bootout "$domain/$label" 2>/dev/null || true
  for _ in $(seq 1 20); do
    launchctl print "$domain/$label" > /dev/null 2>&1 || return 0
    sleep 0.5
  done
  echo "The running guard does not stop; try again in a minute." >&2
  exit 1
}

case "${1:-}" in
  --remove)
    stop_job
    rm -f "$plist"
    echo "The memory guard is off."
    ;;
  "")
    /usr/bin/python3 -B "$here/guard.py" --show > /dev/null
    stop_job
    mkdir -p "$HOME/Library/LaunchAgents" "$state"
    /usr/bin/python3 - "$plist" "$label" "$here/guard.py" "$state/errors.log" <<'PY'
import plistlib
import sys

path, label, program, errors = sys.argv[1:]
with open(path, "wb") as file:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": ["/usr/bin/python3", "-B", program],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 5,
        "ProcessType": "Interactive",
        "StandardErrorPath": errors,
    }, file)
PY
    launchctl bootstrap "$domain" "$plist"
    echo "The memory guard is on."
    ;;
  *) sed -n '2,4p' "$0"; exit 2 ;;
esac
