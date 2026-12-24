#!/usr/bin/env python3
"""Sends the time agents worked to the user's own WakaTime-compatible server, such as Wakapi.

wakatime-cli reads the session files of Claude Code, Codex, Antigravity and other agents itself, but only when something
starts it, and editors start it only while someone types in them. agent_gates.py calls `send` when a turn ends. Every run
picks up all agents since the last one. It sends project, branch, file path, model, token and line counts, never the text.
Wakapi before 2.17.6 cannot read Claude's own name and shows the sender's, so the sender is called claude; others keep theirs.
Its own limit of one upload in two minutes is off, or the last turn of a day could stay in its queue.

Off without ~/.wakatime/wakatime-cli, and without an `api_url` in ~/.wakatime.cfg that names a server other than
wakatime.com. A second Claude login in its own CLAUDE_CONFIG_DIR is neither read nor used to send. Never raises.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
CLI, CONFIG, CLAUDE = HOME / ".wakatime/wakatime-cli", HOME / ".wakatime.cfg", HOME / ".claude"
STAMP = HOME / ".local/state/coding-time"
EVERY_SECONDS = int(os.environ.get("CODING_TIME_EVERY", "300"))
SETTLE_SECONDS = int(os.environ.get("CODING_TIME_SETTLE", "5"))
ARGUMENTS = ("--sync-ai-activity", "--plugin", "claude-wakatime/1.0", "--heartbeat-rate-limit-seconds", "0")
API_URL = re.compile(r"^\s*api_url\s*=\s*https?://([^/:\s]+)", re.M)


def own_server():
    server = API_URL.search(CONFIG.read_text())
    return bool(server) and not re.search(r"(^|\.)wakatime\.com$", server[1], re.I)


def send():
    """Starts one run in the background, at most every five minutes for the whole computer. The time of the stamp file is
    the last start, or the next: a turn that ends in between waits for that one."""
    try:
        login = Path(os.environ.get("CLAUDE_CONFIG_DIR") or CLAUDE)
        if os.name == "nt" or not CLI.exists() or not CONFIG.exists() or login.resolve() != CLAUDE.resolve() or not own_server():
            return
        now = time.time()
        last = STAMP.stat().st_mtime if STAMP.exists() else 0
        if last > now:
            return
        wait = max(SETTLE_SECONDS, int(last + EVERY_SECONDS - now))
        STAMP.parent.mkdir(parents=True, exist_ok=True)
        STAMP.touch()
        os.utime(STAMP, (now + wait, now + wait))
        subprocess.Popen(
            ["/bin/sh", "-c", 'sleep "$0"; exec /usr/bin/nice -n 15 "$@"', str(wait), str(CLI), *ARGUMENTS],
            env={**os.environ, "CLAUDE_CONFIG_DIR": str(CLAUDE)}, cwd=HOME, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as error:
        print(f"coding_time: {type(error).__name__}", file=sys.stderr)
