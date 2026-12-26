"""The agents' own chat files, which a session needs to go on. One copy a day, only the newest stays."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sqlite3
import time

from common import Bad, clone, clone_database, is_sqlite, sizes

HOME = Path.home()
FOLDER = "agents"
PROOF = "copy.json"
DAY = re.compile(r"\d{4}-\d\d-\d\d")
LOGINS = re.compile(r"credential|passw|secret|(^|[-_.])login[-_.]|^auth([-_.].*)?\.json$|^\.env|\.(pem|key|p12)$", re.I)
ANTIGRAVITY = ("conversations", "brain", "annotations", "implicit", "conversation_summaries.db", "jetbox_summaries_proto.pb")


def compare(source, copy, before):
    """Agents go on writing at the end of their files, so a copy may be longer than before, but nothing may be missing."""
    copied, live = sizes(copy), sizes(source)
    for name, size in before.items():
        if name in live and copied.get(name, -1) < min(size, live[name]):
            raise Bad(f"{name} is {'cut short' if name in copied else 'missing'} in the copy")


def drop_logins(folder):
    for file in list(folder.rglob("*")):
        if LOGINS.search(file.name) and (file.is_symlink() or not file.is_dir()):
            file.unlink()


def take_folder(source, target):
    before = sizes(source)
    databases = [name for name in before if name.endswith(".db") and is_sqlite(source / name)]
    apart = {name + ending for name in databases for ending in ("", "-wal", "-shm")}
    subprocess.run(["/bin/cp", "-cRp", str(source), str(target)], capture_output=True)
    compare(source, target, {name: size for name, size in before.items() if name not in apart})
    for name in databases:
        try:
            clone_database(source / name, target / name)
        except (sqlite3.Error, subprocess.CalledProcessError) as error:
            if (source / name).exists():
                raise Bad(f"{name}: {getattr(error, 'stderr', None) or error}") from error
    drop_logins(target)
    return len(before)


def take_antigravity(source, target):
    """Live logins lie right beside these chats, so this takes six names and never the folder."""
    number = 0
    for account in sorted(source.glob("*/antigravity-acp")):
        place = target / account.parent.name
        place.mkdir(parents=True)
        for name in ANTIGRAVITY:
            item = account / name
            if item.is_symlink() or not item.exists():
                continue
            if item.is_dir():
                number += take_folder(item, place / name)
                continue
            if name.endswith(".db"):
                clone_database(item, place / name)
            else:
                clone(item, place / name)
            number += 1
    return number


SOURCES = {
    "claude-projects": (HOME / ".claude/projects", take_folder),
    "codex-sessions": (HOME / ".codex/sessions", take_folder),
    "antigravity": (HOME / ".t3/userdata/providers/antigravity", take_antigravity),
}


def histories(copies):
    folder = copies / FOLDER
    return sorted(item.name for item in folder.iterdir() if DAY.fullmatch(item.name) and (item / PROOF).is_file()) if folder.is_dir() else []


def make_history(sources, copies, today):
    """The copy before goes only after the new one is checked."""
    folder = copies / FOLDER
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for left in folder.glob(".new-*"):
        shutil.rmtree(left)
    old, fresh = histories(copies), folder / f".new-{today}"
    fresh.mkdir(mode=0o700)
    started = time.monotonic()
    try:
        number = {name: take(source, fresh / name) for name, (source, take) in sources.items() if source.is_dir()}
        proof = {"made": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": number, "seconds": round(time.monotonic() - started)}
        (fresh / PROOF).write_text(json.dumps(proof, indent=1) + "\n")
        shutil.rmtree(folder / today, ignore_errors=True)
        fresh.rename(folder / today)
    except (OSError, sqlite3.Error, subprocess.CalledProcessError) as error:
        raise Bad(f"{type(error).__name__}: {getattr(error, 'stderr', None) or error}") from error
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    for name in set(old) - {today}:
        shutil.rmtree(folder / name)
    return sum(number.values())
