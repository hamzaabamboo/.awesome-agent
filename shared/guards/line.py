"""Who is next in the build queue. Every waiting job keeps a ticket file locked while it lives, so a killed one leaves the line by itself."""
import fcntl
import json
import os
import time

UP_AFTER_SECONDS = 1800


def first_threads(file):
    """The sessions that go first, in order. Without a usable file everybody waits by time."""
    try:
        listed = json.loads(file.read_text())
    except (OSError, ValueError):
        return []
    return [item for item in listed if isinstance(item, str)] if isinstance(listed, list) else []


def rank(ticket, listed, now):
    since = ticket["since"]
    if ticket["thread"] in listed:
        return 0, listed.index(ticket["thread"]), since
    if now - since >= UP_AFTER_SECONDS:
        return 0, len(listed), since
    return 1, 0, since


class Place:
    def __init__(self, folder, first_file, thread, now=time.time):
        self.folder, self.first_file, self.now = folder, first_file, now
        folder.mkdir(parents=True, exist_ok=True)
        self.name = f"{os.getpid()}-{time.time_ns()}.json"
        fresh = folder / f"{self.name}.new"
        self.handle = fresh.open("w")
        fcntl.flock(self.handle, fcntl.LOCK_EX)
        self.handle.write(json.dumps({"thread": thread or "", "since": now()}))
        self.handle.flush()
        fresh.rename(folder / self.name)

    def tickets(self):
        for file in self.folder.glob("*.json"):
            try:
                with file.open() as handle:
                    try:
                        fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
                    except BlockingIOError:
                        yield file.name, json.loads(handle.read())
                        continue
                    file.unlink()
            except (OSError, ValueError):
                continue

    def position(self):
        """(place in line from 1, jobs in line)"""
        listed, now = first_threads(self.first_file), self.now()
        order = sorted((rank(ticket, listed, now), name) for name, ticket in self.tickets())
        names = [name for _, name in order]
        return (names.index(self.name) + 1 if self.name in names else 1), max(len(names), 1)

    def leave(self):
        try:
            (self.folder / self.name).unlink()
        except FileNotFoundError:
            pass
        self.handle.close()
