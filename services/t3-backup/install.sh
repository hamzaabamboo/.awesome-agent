#!/bin/bash
# Copies T3's database every six hours and once after login, without any chat or T3.
#   install.sh            turns it on
#   install.sh --dry-run  says what a copy would do, and changes nothing
#   install.sh --remove   turns it off; the copies stay
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
label=com.awesome-agent.t3-backup
plist="$HOME/Library/LaunchAgents/$label.plist"
state="$HOME/.local/state/t3-backup"
domain="gui/$(id -u)"

stop_job() {
  launchctl bootout "$domain/$label" 2>/dev/null || true
  for _ in $(seq 1 20); do
    launchctl print "$domain/$label" > /dev/null 2>&1 || return 0
    sleep 0.5
  done
  echo "The running copy does not stop; try again in a minute." >&2
  exit 1
}

case "${1:-}" in
  --dry-run) exec /usr/bin/python3 -B "$here/backup.py" --dry-run ;;
  --remove)
    stop_job
    rm -f "$plist"
    echo "The T3 backup is off. The copies are still in ~/Backups/t3."
    ;;
  "")
    /usr/bin/python3 -B "$here/backup.py" --dry-run
    stop_job
    mkdir -p "$HOME/Library/LaunchAgents" "$state"
    /usr/bin/python3 - "$plist" "$label" "$here/backup.py" "$state/errors.log" <<'PY'
import plistlib
import sys

path, label, program, errors = sys.argv[1:]
with open(path, "wb") as file:
    plistlib.dump({
        "Label": label,
        "ProgramArguments": ["/usr/bin/python3", "-B", program],
        "RunAtLoad": True,
        "StartInterval": 6 * 60 * 60,
        "LowPriorityIO": True,
        "Nice": 10,
        "StandardErrorPath": errors,
    }, file)
PY
    launchctl bootstrap "$domain" "$plist"
    echo "The T3 backup is on; the first copy is being made now."
    ;;
  *) sed -n '2,5p' "$0"; exit 2 ;;
esac
