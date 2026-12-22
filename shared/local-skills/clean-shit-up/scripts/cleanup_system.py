import bisect
import fcntl
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import unicodedata

OPEN_FILES_SECONDS = 5


def run(cmd, timeout=20):
    env = {**os.environ, "LC_ALL": "en_US.UTF-8", "DO_NOT_TRACK": "1", "GIT_OPTIONAL_LOCKS": "0"}
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout, env=env,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as error:
        return subprocess.CompletedProcess(cmd, 124, "", str(error))


def git(repo, *args):
    return run(["git", "-c", "core.fsmonitor=false", "-c", "status.showUntrackedFiles=all", "-C", str(repo), *args])


def free_bytes():
    data = "/System/Volumes/Data"
    return shutil.disk_usage(data if os.path.isdir(data) else "/").free


def same_name(name):
    return unicodedata.normalize("NFC", name).casefold()


def is_folder(path):
    try:
        return path.is_dir() and not path.is_symlink()
    except OSError:
        return False


def real(path):
    path = Path(os.path.abspath(os.path.expanduser(str(path))))
    parent, name = os.path.realpath(path.parent), path.name
    try:
        if sys.platform == "darwin":
            folder = os.open(parent, os.O_RDONLY)
            try:
                parent = os.fsdecode(fcntl.fcntl(folder, fcntl.F_GETPATH, bytes(1024)).rstrip(b"\0"))
            finally:
                os.close(folder)
        names = {entry.name: entry.inode() for entry in os.scandir(parent)}
        if name not in names:
            inode = os.lstat(path).st_ino
            name = next((n for n, i in names.items() if i == inode and same_name(n) == same_name(name)), name)
    except OSError:
        pass
    return Path(parent) / name


def temp_roots():
    names = [n for n in os.environ.get("CLEANUP_TEMP_ROOTS", "").split(":") if n]
    names = names or ["/tmp"] + run(["getconf", "DARWIN_USER_TEMP_DIR"]).stdout.split()
    return [Path(p) for p in dict.fromkeys(os.path.realpath(n) for n in names) if os.path.isdir(p)]


class OpenFiles:
    def __init__(self):
        self.read_at = 0
        self.refresh()

    def refresh(self):
        if time.monotonic() - self.read_at < OPEN_FILES_SECONDS and self.read_at:
            return
        holder, rows, self.loose = "", [], set()
        listing = run(["lsof", "-n", "-P", "-w", "-u", str(os.getuid()), "-F", "cn"], timeout=60)
        for line in listing.stdout.splitlines():
            if line.startswith("c"):
                holder = line[1:]
            elif line.startswith("n/"):
                name = re.sub(r"^/(tmp|var)/", r"/private/\1/", line[1:]) if sys.platform == "darwin" else line[1:]
                rows.append((name, holder))
            elif line.startswith("n"):
                self.loose.add(os.path.basename(line[1:]))
        if not rows:
            raise RuntimeError(f"cannot tell which files are in use, lsof gave no list {listing.stderr[-200:]}")
        self.rows, self.read_at = sorted(rows), time.monotonic()

    def holder(self, item):
        text = str(item.path)
        for start in (text, text + "/"):
            index = bisect.bisect_left(self.rows, (start,))
            if index < len(self.rows):
                name, holder = self.rows[index]
                if name == text or name.startswith(text + "/"):
                    return holder
        return "a socket" if self.loose.intersection(item.sockets) else ""
