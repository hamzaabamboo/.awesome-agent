"""What both kinds of copies need: clones that take no space, and SQLite files that are whole."""
import os
import sqlite3
import subprocess

GIB = 1024 ** 3


class Bad(Exception):
    pass


def disk_free(folder):
    disk = os.statvfs(folder)
    return disk.f_bavail * disk.f_frsize / GIB


def connect(file, mode="ro"):
    return sqlite3.connect(f"file:{file}?mode={mode}", uri=True, timeout=20, isolation_level=None)


def begin(file):
    db = connect(file)
    db.execute("begin")
    db.execute("select count(*) from sqlite_master").fetchone()
    return db


def clone(source, target):
    subprocess.run(["/bin/cp", "-cRp", str(source), str(target)], check=True, capture_output=True, text=True)


def beside(file, ending):
    return file.with_name(f"{file.name}{ending}")


def whole(file, look=lambda db: None):
    """Folds the write-ahead log in and reads every page. Raises Bad unless the copy is whole, and leaves one single file."""
    try:
        db = connect(file, "rw")
        try:
            db.execute("pragma cache_size = -65536")
            db.execute("pragma wal_checkpoint(truncate)").fetchall()
            found = [row[0] for row in db.execute("pragma quick_check")]
            seen = look(db)
        finally:
            db.close()
    except sqlite3.Error as error:
        raise Bad(f"{file.name}: {type(error).__name__}: {error}") from error
    if found != ["ok"]:
        raise Bad(f"{file.name}, quick_check: {'; '.join(found[:3])}")
    if has_log(file):
        raise Bad(f"{file.name}: the write-ahead log could not be folded in")
    for ending in ("-wal", "-shm"):
        beside(file, ending).unlink(missing_ok=True)
    return seen


def has_log(file):
    try:
        return beside(file, "-wal").stat().st_size > 0
    except FileNotFoundError:
        return False


def is_sqlite(file):
    try:
        with file.open("rb") as data:
            return data.read(16) == b"SQLite format 3\0"
    except FileNotFoundError:
        return False


def clone_database(source, target):
    """A small SQLite file that a program may be writing. An open read keeps its log still; without a log there is nothing to hold."""
    for _ in range(5):
        for ending in ("", "-wal", "-shm"):
            beside(target, ending).unlink(missing_ok=True)
        if has_log(source):
            held = begin(source)
            try:
                clone(source, target)
                clone(beside(source, "-wal"), beside(target, "-wal"))
            finally:
                held.close()
            break
        clone(source, target)
        if not has_log(source):
            break
    else:
        raise Bad(f"{source.name} never kept still")
    whole(target)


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
