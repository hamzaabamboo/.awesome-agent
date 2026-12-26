#!/usr/bin/env python3
"""tell.py SENDER SESSION TEXT: one automatic message to the open T3 session with that name."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

sys.path.append(str(Path(__file__).resolve().parents[2] / "services/memory-guard"))
import guard


def tell(sender, session, text, send=subprocess.run):
    guard.FALLBACK = session
    db = sqlite3.connect(f"file:{guard.DATABASE}?mode=ro", uri=True, timeout=20)
    try:
        target = guard.receiver(db, None)
    finally:
        db.close()
    if target is None:
        return f"no open session named {session}"
    words = f"[Automatic message from {sender}, not from the user.]\n\n{text}"
    done = send([str(guard.T3), "thread", "send", target, words, "--json"], capture_output=True, text=True, timeout=120, env={**os.environ, "DO_NOT_TRACK": "1"})
    return None if done.returncode == 0 else done.stderr.strip()[-200:]


if __name__ == "__main__":
    sys.exit(tell(*sys.argv[1:4]))
