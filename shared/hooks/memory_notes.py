#!/usr/bin/env python3
"""Tells a session what the user already decided in its project, and has new messages read for more.

As a script it answers Claude's hooks: `prompt` for UserPromptSubmit, and `start` for SessionStart after a compaction in the
middle of a turn. Claude cuts the text of one hook at 10,000 characters, so it does not share one with a named skill. Codex
and Antigravity get it through agent_gates.py, Codex also after a tool call that follows a compaction. agent_gates.py calls
`read_new` when a turn ends. Does nothing on a computer without the notes folder, and never raises.
"""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SERVICE = Path(__file__).resolve().parents[2] / "services/recall"
sys.path.append(str(SERVICE))
import note  # noqa: E402

STATE = Path(os.environ.get("MEMORY_STATE", note.HOME / ".local/state/past"))
SEEN = STATE / "seen"
CHECK_SECONDS = int(os.environ.get("MEMORY_CHECK", "120"))
KEEP_SECONDS = 30 * 86400
COMPACTED = (b'"compact_boundary"', b'"type":"compacted"')


def off():
    return bool(os.environ.get("MEMORY_OFF")) or not note.NOTES.is_dir()


def forgot(path, start):
    """Whether the conversation was compacted since byte `start` of its transcript, and where it ends now."""
    try:
        if not start:
            return False, os.path.getsize(path)
        with open(path, "rb") as handle:
            handle.seek(start)
            found = any(mark in line for line in handle for mark in COMPACTED)
            return found, handle.tell()
    except (OSError, TypeError, ValueError):
        return False, start


def told(payload, fresh=False, only_after_compaction=False):
    """The decisions this session does not know yet."""
    try:
        project = None if off() else note.project_of(payload.get("cwd") or os.getcwd())
        session = payload.get("session_id") or payload.get("conversationId")
        if not project or not session:
            return ""
        path = SEEN / (re.sub(r"[^A-Za-z0-9_.-]", "-", f"{session}__{project}")[-200:] + ".json")
        try:
            known = json.loads(path.read_text())
        except (OSError, ValueError):
            known = {"lines": [], "read": 0}
        compacted, end = forgot(payload.get("transcript_path"), known["read"])
        seen = [] if fresh or compacted else known["lines"]
        text = "" if only_after_compaction and not compacted else note.for_agent(project, seen)
        if text or end != known["read"]:
            SEEN.mkdir(parents=True, exist_ok=True, mode=0o700)
            path.write_text(json.dumps({"lines": note.shown(project) if text else seen, "read": end}, ensure_ascii=False))
        return text
    except Exception as error:
        print(f"memory_notes: {type(error).__name__}", file=sys.stderr)
        return ""


def read_new():
    """Reads the user's new messages in the background, at most every two minutes for the whole computer. A turn that ends
    in between is read when the two minutes are over; the time of the stamp file is the last start, or the next."""
    try:
        stamp, now = STATE / "memory-check", time.time()
        last = stamp.stat().st_mtime if stamp.exists() else 0
        if off() or last > now:
            return
        wait = max(0, int(last + CHECK_SECONDS - now))
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        stamp.touch()
        os.utime(stamp, (now + wait, now + wait))
        for old in SEEN.glob("*.json"):
            if now - old.stat().st_mtime > KEEP_SECONDS:
                old.unlink()
        python = "/usr/bin/python3" if os.path.exists("/usr/bin/python3") else sys.executable
        subprocess.Popen([python, str(SERVICE / "memory.py"), "retain", "--wait", str(wait)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except Exception as error:
        print(f"memory_notes: {type(error).__name__}", file=sys.stderr)


def main():
    start = sys.argv[1:] == ["start"]
    try:
        text = told(json.load(sys.stdin), fresh=start)
    except (ValueError, AttributeError):
        return
    if text:
        event = "SessionStart" if start else "UserPromptSubmit"
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
