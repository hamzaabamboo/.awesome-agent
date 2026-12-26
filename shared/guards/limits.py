"""What this machine can carry: its limits from shared/machines/limits.json, and the readings to hold against them."""
import contextlib
import json
import os
import subprocess
from pathlib import Path

# One Python here prints the processor name when ctypes loads a library, which would spoil the JSON answer of a hook.
with contextlib.redirect_stdout(None), contextlib.redirect_stderr(None):
    import ctypes
    LIBC = ctypes.CDLL(None)

LIMITS = Path(__file__).resolve().parents[1] / "machines/limits.json"
GB = 1 << 30


class Swap(ctypes.Structure):
    _fields_ = [("total", ctypes.c_uint64), ("free", ctypes.c_uint64), ("used", ctypes.c_uint64),
                ("page", ctypes.c_uint32), ("encrypted", ctypes.c_bool)]


def machine_name():
    """The name set on the Mac. `hostname` follows the network and changes between home and office."""
    if os.environ.get("AGENT_MACHINE"):
        return os.environ["AGENT_MACHINE"]
    try:
        return subprocess.run(["/usr/sbin/scutil", "--get", "LocalHostName"], capture_output=True, text=True, timeout=5).stdout.strip().lower()
    except (OSError, subprocess.SubprocessError):
        return ""


def limits():
    if "MACHINE_LIMITS" in os.environ:
        return json.loads(os.environ["MACHINE_LIMITS"])
    return json.loads(LIMITS.read_text()).get(machine_name(), {})


def disk_free():
    disk = os.statvfs(Path.home())
    return disk.f_bavail * disk.f_frsize / GB


def swap_used():
    swap = Swap()
    size = ctypes.c_size_t(ctypes.sizeof(swap))
    failed = LIBC.sysctlbyname(b"vm.swapusage", ctypes.byref(swap), ctypes.byref(size), None, ctypes.c_size_t(0))
    return 0 if failed else swap.used / GB


def shortage(allowed):
    """What is missing before a heavy job may start, or None."""
    missing = []
    if "disk_free_gb" in allowed and (free := disk_free()) < allowed["disk_free_gb"]:
        missing.append(f"disk: {free:.1f} GB free, {allowed['disk_free_gb']} needed, {allowed['disk_free_gb'] - free:.1f} too little")
    if "swap_used_gb" in allowed and (used := swap_used()) >= allowed["swap_used_gb"]:
        missing.append(f"swap: {used:.1f} GB in use, limit {allowed['swap_used_gb']}, {used - allowed['swap_used_gb']:.1f} too much")
    return " and ".join(missing) or None
