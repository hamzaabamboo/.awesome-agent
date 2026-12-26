#!/usr/bin/env python3
"""Keeps checked copies of T3's database and settings and of the agents' history, so that one broken file doesn't take every session with it.

backup.py               makes a copy, checks it and drops the old ones
backup.py --dry-run     says what it would do and changes nothing
backup.py --list        the copies there are
backup.py --to FOLDER   puts the newest copy on an external drive, in full, and compares it byte for byte
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import time

SERVICES = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(SERVICES.parent / "shared/guards"), str(SERVICES / "memory-guard")]
from limits import limits

HOME = Path.home()
SOURCE = HOME / ".t3/userdata"
COPIES = HOME / "Backups/t3"
STATE = HOME / ".local/state/t3-backup"
DATABASE = "statev2.sqlite"
SETTINGS = ("settings.json", "client-settings.json", "desktop-settings.json", "keybindings.json", "keybindings-migrations", "environment-id",
            "desktop-host-scope", "compacted-at-v2")
FOLDERS = ("attachments", "themes")
COUNTED = ("orchestration_v2_projection_threads", "orchestration_v2_projection_messages", "orchestration_v2_projection_turn_items",
           "orchestration_v2_events", "projection_projects", "scheduled_tasks")
HISTORY = {"claude-projects": HOME / ".claude/projects", "codex-sessions": HOME / ".codex/sessions"}
HISTORY_FOLDER = "agents"
LOGINS = re.compile(r"credential|^auth([-_.].*)?\.json$|^\.env|\.(pem|key|p12)$", re.I)
NAME = re.compile(r"\d{4}-\d\d-\d\d-\d{4}")
DAY = re.compile(r"\d{4}-\d\d-\d\d")
PROOF = "copy.json"
DATABASE_NAME, HISTORY_NAME = "T3's database", "the agents' history"
LIMITS = {"copies": 3, "low_disk_gb": 11, "too_low_gb": 3, "tell": "Receptionist", **limits().get("t3_backup", {})}
GIB = 1024 ** 3


class Bad(Exception):
    pass


def disk_free(folder):
    disk = os.statvfs(folder)
    return disk.f_bavail * disk.f_frsize / GIB


def connect(file, mode="ro"):
    return sqlite3.connect(f"file:{file}?mode={mode}", uri=True, timeout=20, isolation_level=None)


def count(db):
    there = {row[0] for row in db.execute("select name from sqlite_master where type = 'table'")}
    return {table: db.execute(f'select count(*) from "{table}"').fetchone()[0] for table in COUNTED if table in there}


def begin(file):
    db = connect(file)
    db.execute("begin")
    db.execute("select count(*) from sqlite_master").fetchone()
    return db


def clone(source, target):
    subprocess.run(["/bin/cp", "-cRp", str(source), str(target)], check=True, capture_output=True, text=True)


def snapshot(source, folder):
    """Clones the live database. The open read keeps T3 from restarting its write-ahead log between the two files."""
    first = begin(source / DATABASE)
    try:
        clone(source / DATABASE, folder / DATABASE)
        log = source / f"{DATABASE}-wal"
        if log.exists():
            clone(log, folder / log.name)
        second = begin(source / DATABASE)
        try:
            return count(first), count(second)
        finally:
            second.close()
    finally:
        first.close()


def check(file, before, after):
    """Folds the write-ahead log in, then reads every page. Raises Bad unless the copy is whole."""
    try:
        db = connect(file, "rw")
        try:
            db.execute("pragma cache_size = -65536")
            db.execute("pragma wal_checkpoint(truncate)").fetchall()
            found = [row[0] for row in db.execute("pragma quick_check")]
            rows = count(db)
        finally:
            db.close()
    except sqlite3.Error as error:
        raise Bad(f"{type(error).__name__}: {error}") from error
    if found != ["ok"]:
        raise Bad(f"quick_check: {'; '.join(found[:3])}")
    if rows.keys() != before.keys():
        raise Bad("tables are missing")
    for left in (file.with_name(f"{file.name}-wal"), file.with_name(f"{file.name}-shm")):
        if left.name.endswith("-wal") and left.exists() and left.stat().st_size:
            raise Bad("the write-ahead log could not be folded in")
        left.unlink(missing_ok=True)
    for table, number in rows.items():
        low, high = sorted((before[table], after[table]))
        if not low <= number <= high:
            raise Bad(f"{table} has {number} rows, the live one {low} to {high}")
    return rows


def finished(copies):
    if not copies.is_dir():
        return []
    return sorted(item.name for item in copies.iterdir() if NAME.fullmatch(item.name) and (item / PROOF).is_file() and (item / DATABASE).is_file())


def kept(names, today):
    """The newest ones and the last one from an earlier day."""
    names = sorted(names)
    earlier = [name for name in names if name[:10] < today]
    return set(names[-LIMITS["copies"]:]) | set(earlier[-1:])


def make(source, copies, now=time.localtime):
    copies.mkdir(parents=True, exist_ok=True)
    copies.chmod(0o700)
    for left in copies.glob(".new-*"):
        shutil.rmtree(left)
    name = time.strftime("%Y-%m-%d-%H%M", now())
    if (copies / name).exists():
        raise Bad(f"{name} is already there")
    fresh = copies / f".new-{name}"
    fresh.mkdir(mode=0o700)
    try:
        started = time.monotonic()
        before, after = snapshot(source, fresh)
        rows = check(fresh / DATABASE, before, after)
        for item in SETTINGS + FOLDERS:
            if (source / item).exists():
                clone(source / item, fresh / item)
        for file in fresh.glob(f"{DATABASE}*"):
            file.chmod(0o600)
        proof = {"made": time.strftime("%Y-%m-%dT%H:%M:%S%z", now()), "quick_check": "ok", "rows": rows,
                 "gb": round((fresh / DATABASE).stat().st_size / GIB, 2), "seconds": round(time.monotonic() - started)}
        (fresh / PROOF).write_text(json.dumps(proof, indent=1) + "\n")
        fresh.rename(copies / name)
    except (OSError, sqlite3.Error, subprocess.CalledProcessError) as error:
        raise Bad(f"{type(error).__name__}: {getattr(error, 'stderr', None) or error}") from error
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    return name


def sizes(folder):
    found = {}
    for place, _, names in os.walk(folder):
        for name in names:
            path = os.path.join(place, name)
            try:
                if not os.path.islink(path):
                    found[os.path.relpath(path, folder)] = os.path.getsize(path)
            except FileNotFoundError:
                pass
    return found


def compare(source, copy, before):
    """Agents go on writing at the end of their files, so a copy may be longer than before, but nothing may be missing."""
    copied, live = sizes(copy), sizes(source)
    for name, size in before.items():
        if name in live and copied.get(name, -1) < min(size, live[name]):
            raise Bad(f"{name} is {'cut short' if name in copied else 'missing'} in the copy")


def histories(copies):
    folder = copies / HISTORY_FOLDER
    return sorted(item.name for item in folder.iterdir() if DAY.fullmatch(item.name) and (item / PROOF).is_file()) if folder.is_dir() else []


def make_history(sources, copies, today):
    """Clones the agents' own chat files. Only the newest copy stays; the one before goes after the new one is checked."""
    folder = copies / HISTORY_FOLDER
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for left in folder.glob(".new-*"):
        shutil.rmtree(left)
    old, fresh = histories(copies), folder / f".new-{today}"
    fresh.mkdir(mode=0o700)
    started, count_of = time.monotonic(), {}
    try:
        for name, source in sources.items():
            if not source.is_dir():
                continue
            before = sizes(source)
            subprocess.run(["/bin/cp", "-cRp", str(source), str(fresh / name)], capture_output=True)
            compare(source, fresh / name, before)
            for file in list((fresh / name).rglob("*")):
                if LOGINS.search(file.name) and not file.is_dir():
                    file.unlink()
            count_of[name] = len(before)
        (fresh / PROOF).write_text(json.dumps({"made": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": count_of, "seconds": round(time.monotonic() - started)}, indent=1) + "\n")
        fresh.rename(folder / today)
    except OSError as error:
        raise Bad(f"{type(error).__name__}: {error}") from error
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    for name in old:
        shutil.rmtree(folder / name)
    return sum(count_of.values())


def tidy(copies, today, free=disk_free, settle=2.0):
    """Drops copies nobody needs. While the disk is low the agents' history goes first, then the oldest databases; the newest always stays."""
    gone = []

    def drop(name):
        shutil.rmtree(copies / name)
        gone.append(name)

    names = finished(copies)
    for name in sorted(set(names) - kept(names, today)):
        drop(name)
        time.sleep(settle)
    for name in histories(copies):
        if free(copies) < LIMITS["low_disk_gb"]:
            shutil.rmtree(copies / HISTORY_FOLDER / name)
            gone.append(f"{HISTORY_FOLDER}/{name}")
            time.sleep(settle)
    while len(finished(copies)) > 1 and free(copies) < LIMITS["low_disk_gb"]:
        drop(finished(copies)[0])
        time.sleep(settle)
    return gone


def mount_of(folder):
    folder = folder.resolve()
    while not os.path.ismount(folder):
        folder = folder.parent
    return folder


def drive_facts(folder):
    mount = mount_of(folder)
    done = subprocess.run(["/usr/sbin/diskutil", "info", "-plist", str(mount)], capture_output=True)
    return mount, plistlib.loads(done.stdout) if done.returncode == 0 else {}


def digest(file):
    total = hashlib.sha256()
    with file.open("rb", buffering=0) as data:
        fcntl.fcntl(data, fcntl.F_NOCACHE, 1)
        while block := data.read(1 << 22):
            total.update(block)
    return total.hexdigest()


def files(folder):
    return sorted(item.relative_to(folder) for item in folder.rglob("*") if item.is_file() and not item.is_symlink())


def copy_out(copies, folder, facts=drive_facts):
    """A real second copy. Only a drive plugged into this Mac will do: company chats are in the database."""
    names = finished(copies)
    if not names:
        raise Bad("there is no checked copy yet")
    mount, about = facts(folder)
    if not str(mount).startswith("/Volumes/") or about.get("Internal", True):
        raise Bad(f"{folder} is not on an external drive")
    name, target = names[-1], folder / "T3 backup"
    size = sum((copies / name / item).stat().st_size for item in files(copies / name)) / GIB
    if disk_free(folder) < size + 1:
        raise Bad(f"{name} needs {size:.1f} GB, {disk_free(folder):.1f} GB is free there")
    if name in finished(target):
        return target / name, about
    fresh = target / f".new-{name}"
    shutil.rmtree(fresh, ignore_errors=True)
    target.mkdir(exist_ok=True)
    try:
        shutil.copytree(copies / name, fresh, symlinks=True)
        if files(fresh) != files(copies / name):
            raise Bad("files are missing on the drive")
        for item in files(fresh):
            if digest(fresh / item) != digest(copies / name / item):
                raise Bad(f"{item} differs on the drive")
        fresh.rename(target / name)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    return target / name, about


def tell(text, send=subprocess.run):
    """One message to the session named in the limits, found the way the memory guard finds it."""
    import guard
    guard.FALLBACK = LIMITS["tell"]
    db = connect(SOURCE / DATABASE)
    try:
        target = guard.receiver(db, None)
    finally:
        db.close()
    if target is None:
        return f"no open session named {LIMITS['tell']}"
    words = f"[Automatic message from the T3 backup (services/t3-backup), not from the user.]\n\n{text}"
    done = send([str(guard.T3), "thread", "send", target, words, "--json"], capture_output=True, text=True, timeout=120, env={**os.environ, "DO_NOT_TRACK": "1"})
    return None if done.returncode == 0 else done.stderr.strip()[-200:]


def write_log(state, kind, text):
    with (state / "backup.log").open("a") as file:
        file.write(f"{time.strftime('%m-%d %H:%M:%S')} {kind} {text}\n")


def failed(state, what, names, copies, reason, telling=tell):
    """Tells once per row of failures, not every six hours."""
    write_log(state, "FAILED", f"{what}: {reason}")
    mark = state / f"failing-{what.split()[-1]}"
    if mark.exists():
        return
    try:
        problem = telling(f"The copy of {what} failed: {reason}. The last good copy is {names[-1] if names else 'missing: there is none'}, in {copies}; "
                          f"it was not touched. The next try is in six hours. Log: {state / 'backup.log'}. You get no further message until a copy works again.")
    except Exception as error:
        problem = f"{type(error).__name__}: {error}"
    write_log(state, "NOT-TOLD" if problem else "TOLD", problem or LIMITS["tell"])
    if not problem:
        mark.write_text(reason + "\n")


def run_history(sources, copies, state, telling=tell):
    today = time.strftime("%Y-%m-%d")
    if today in histories(copies) or disk_free(HOME) < LIMITS["low_disk_gb"]:
        return 0
    try:
        number = make_history(sources, copies, today)
    except Bad as error:
        failed(state, HISTORY_NAME, histories(copies), copies / HISTORY_FOLDER, str(error), telling)
        print(f"Failed: {error}", file=sys.stderr)
        return 1
    (state / f"failing-{HISTORY_NAME.split()[-1]}").unlink(missing_ok=True)
    write_log(state, "OK", f"{HISTORY_FOLDER}/{today}, {number} files")
    print(f"{HISTORY_FOLDER}/{today}, {number} files")
    return 0


def run(source, copies, state, telling=tell, sources=HISTORY):
    state.mkdir(parents=True, exist_ok=True)
    with (state / "lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another copy is being made.")
            return 0
        try:
            free = disk_free(HOME)
            if free < LIMITS["too_low_gb"]:
                raise Bad(f"only {free:.1f} GB of disk is free")
            name = make(source, copies)
        except Bad as error:
            failed(state, DATABASE_NAME, finished(copies), copies, str(error), telling)
            print(f"Failed: {error}", file=sys.stderr)
            return 1
        (state / f"failing-{DATABASE_NAME.split()[-1]}").unlink(missing_ok=True)
        gone = tidy(copies, time.strftime("%Y-%m-%d"))
        text = f"{name}, {free:.1f} GB free before, {disk_free(HOME):.1f} after; dropped {', '.join(gone) or 'none'}"
        write_log(state, "OK", text)
        print(text)
        if any(name.startswith(HISTORY_FOLDER) for name in gone):
            return 0
        return run_history(sources, copies, state, telling)


def show(copies):
    for name in finished(copies):
        proof = json.loads((copies / name / PROOF).read_text())
        print(f"{name}  {proof['gb']} GB  {proof['rows'].get(COUNTED[0], '?')} sessions  {proof['rows'].get(COUNTED[2], '?')} items")


    for name in histories(copies):
        proof = json.loads((copies / HISTORY_FOLDER / name / PROOF).read_text())
        print(f"{HISTORY_FOLDER}/{name}  {', '.join(f'{number} files in {folder}' for folder, number in proof['files'].items())}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--to", type=Path)
    options = parser.parse_args()
    if options.list:
        return show(COPIES)
    if options.to:
        try:
            place, about = copy_out(COPIES, options.to)
        except Bad as error:
            sys.exit(f"Not copied: {error}")
        print(f"Copied and compared: {place}")
        if not (about.get("Encryption") or about.get("FileVault")):
            print("This drive is not encrypted: whoever has it can read every chat in the copy.")
        return
    if options.dry_run:
        names, name = finished(COPIES), time.strftime("%Y-%m-%d-%H%M")
        drop = sorted({*names, name} - kept([*names, name], name[:10]))
        print(f"{disk_free(HOME):.1f} GB free. Would copy {SOURCE / DATABASE} ({(SOURCE / DATABASE).stat().st_size / GIB:.1f} GB) to {COPIES / name}, "
              f"then drop {', '.join(drop) or 'nothing'}; below {LIMITS['low_disk_gb']} GB also the oldest ones, never the last. Agents' history: "
              f"{'copied today already' if name[:10] in histories(COPIES) else 'would be copied as well'}.")
        return
    sys.exit(run(SOURCE, COPIES, STATE))


if __name__ == "__main__":
    main()
