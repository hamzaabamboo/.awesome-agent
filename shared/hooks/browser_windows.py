#!/usr/bin/env python3
"""PreToolUse gate that keeps automated browsers from popping up or moving windows on the user's screens."""
import json
import os
import re
import sys
from pathlib import Path

STATE_DIR = Path(os.environ.get("AGENT_GATES_STATE", Path.home() / ".local/state/agent-gates"))
CLI = r"(?:agent-browser|\bab|\bb)(?:\s+--[\w-]+(?:[ =](?!open\b|close\b)[^\s;|&]+)?)*\s+"
HEADED = re.compile(r"AGENT_BROWSER_HEADED=[\"']?(?:1|true)\b|agent-browser\b[^\n;|&]*\s--headed\b(?![ =]false)")
CLOSE = re.compile(CLI + r"close\b")
OPEN = re.compile(CLI + r"open\b")
RELAUNCH = re.compile(r"agent-browser\b[^\n;|&]*\s--relaunch\b")
ARGS = re.compile(r"AGENT_BROWSER_ARGS=(?:\"([^\"]*)\"|'([^']*)'|(\S+))")
MOVE = re.compile(r"\(\s*[\"'](?:Browser\.setWindowBounds|Page\.bringToFront|Target\.activateTarget)[\"']")

DEFAULT = (
    "Browser windows stay off the user's screens: run headless (remove AGENT_BROWSER_HEADED and --headed) and show "
    "results as screenshots in the reply. Use a visible window only when the user asked to watch, or the project's "
    "test protocol requires one. If that applies, retry: open one window and keep it until the whole task is done. "
    "This reminder fires once per session."
)
RESTART = (
    "This closes and reopens a visible browser window on the user's screens. Keep the one window open for the whole "
    "task and use `reload` or `open <url>` in it, or run headless."
)
CHANGED = (
    "Changed AGENT_BROWSER_ARGS restart the visible browser and pop up a new window. Use the arguments this session "
    "started with ({}), or run headless."
)
REOPEN = (
    "You already closed this task's visible window. Run headless now. Retry only if the user asked to watch again. "
    "This reminder fires once per close."
)
MOVED = (
    "This moves or raises a browser window on the user's screens. Leave the window where it is; pages can be driven "
    "and captured without raising it."
)


def check(command, state):
    if MOVE.search(command):
        return MOVED
    headed = bool(HEADED.search(command))
    closes = bool(CLOSE.search(command))
    if not headed:
        if closes and state.get("args") is not None:
            state.update(args=None, closed=True)
        return None
    if RELAUNCH.search(command) or (closes and OPEN.search(command)):
        return RESTART
    if not state.get("reminded"):
        state["reminded"] = True
        return DEFAULT
    if closes:
        state.update(args=None, closed=True)
        return None
    if state.pop("closed", False):
        return REOPEN
    found = ARGS.search(command)
    if found:
        args = sorted(filter(None, re.split(r"[,\n]", next(g for g in found.groups() if g is not None))))
        if state.get("args") and state["args"] != args:
            return CHANGED.format(",".join(state["args"]))
        state["args"] = args
    elif state.get("args") is None:
        state["args"] = []
    return None


def main():
    try:
        payload = json.load(sys.stdin)
        command = payload["tool_input"]["command"]
    except (ValueError, KeyError, TypeError):
        return
    if not isinstance(command, str):
        return
    session = re.sub(r"[^A-Za-z0-9_-]", "_", str(payload.get("session_id") or "default"))[:128]
    path = STATE_DIR / f"windows-{session}.json"
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = {}
    before = dict(state)
    reason = check(command, state)
    if state != before:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state))
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason,
        }}))


if __name__ == "__main__":
    main()
