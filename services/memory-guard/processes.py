"""Reads this user's processes straight from the kernel, without starting another program."""
import ctypes
import os
import struct
from dataclasses import dataclass, field

GIB = 1 << 30
WANTED = {b"T3CODE_THREAD_ID": "thread", b"CODEX_THREAD_ID": "codex", b"CLAUDE_CODE_SESSION_ID": "claude", b"AGENT_BROWSER_SESSION": "browser"}
BSD_INFO, FOLDERS = 3, 9
libc = ctypes.CDLL(None, use_errno=True)


@dataclass
class Process:
    pid: int
    parent: int
    group: int
    started: tuple
    name: str
    size: float
    path: str = ""
    args: tuple = None
    marks: dict = field(default_factory=dict)


def pid_info(pid, flavor, size):
    buffer = ctypes.create_string_buffer(size)
    return buffer.raw if libc.proc_pidinfo(pid, flavor, ctypes.c_uint64(0), buffer, size) == size else None


def identity(pid):
    """(parent, owner, group, start time, short name), or None when the process is gone or not readable."""
    raw = pid_info(pid, BSD_INFO, 136)
    if raw is None:
        return None
    parent, owner = struct.unpack_from("II", raw, 16)
    name = raw[48:64].split(b"\0", 1)[0].decode(errors="replace")
    return parent, owner, struct.unpack_from("I", raw, 100)[0], struct.unpack_from("QQ", raw, 120), name


def footprint(pid):
    buffer = ctypes.create_string_buffer(96)
    return struct.unpack_from("Q", buffer.raw, 72)[0] / GIB if libc.proc_pid_rusage(pid, 0, buffer) == 0 else 0.0


def path_of(pid):
    buffer = ctypes.create_string_buffer(4096)
    return buffer.value.decode(errors="replace") if libc.proc_pidpath(pid, buffer, 4096) > 0 else ""


def folder_of(pid):
    raw = pid_info(pid, FOLDERS, 2352)
    return raw[152:1176].split(b"\0", 1)[0].decode(errors="replace") if raw else ""


def arguments(pid):
    """The command line and the few variables that name the session which started it."""
    query, size = (ctypes.c_int * 3)(1, 49, pid), ctypes.c_size_t(1 << 20)
    buffer = ctypes.create_string_buffer(size.value)
    if libc.sysctl(query, 3, buffer, ctypes.byref(size), None, ctypes.c_size_t(0)) or size.value < 4:
        return None, {}
    raw = buffer.raw[:size.value]
    count = struct.unpack_from("i", raw)[0]
    parts = raw[4:].split(b"\0", 1)[-1].lstrip(b"\0").split(b"\0")
    marks = {}
    for item in parts[count:]:
        key, _, value = item.partition(b"=")
        if key in WANTED and value:
            marks[WANTED[key]] = value.decode(errors="replace")
    return tuple(part.decode(errors="replace") for part in parts[:count]), marks


class Reader:
    """Command lines are read once per process: reading one from a paged-out process can hang."""

    def __init__(self):
        self.known = {}

    def scan(self):
        room = libc.proc_listallpids(None, 0) + 200
        pids = (ctypes.c_int * room)()
        count = libc.proc_listallpids(pids, ctypes.sizeof(pids))
        found, known = {}, {}
        for pid in pids[:count]:
            facts = identity(pid) if pid > 1 else None
            if facts is None or facts[1] != os.getuid():
                continue
            parent, _, group, started, name = facts
            key = (pid, started, name)
            path, args, marks = known[key] = self.known.get(key) or (path_of(pid), *arguments(pid))
            found[pid] = Process(pid, parent, group, started, name, footprint(pid), path, args, marks)
        self.known = known
        return found


def swap_used():
    buffer, size = ctypes.create_string_buffer(32), ctypes.c_size_t(32)
    if libc.sysctlbyname(b"vm.swapusage", buffer, ctypes.byref(size), None, ctypes.c_size_t(0)):
        raise OSError(ctypes.get_errno(), "vm.swapusage")
    return struct.unpack_from("QQQ", buffer.raw)[2] / GIB


def disk_free():
    disk = os.statvfs("/System/Volumes/Data")
    return disk.f_bavail * disk.f_frsize / GIB
