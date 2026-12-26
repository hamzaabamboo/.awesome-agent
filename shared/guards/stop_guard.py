"""Checks an agent's pkill, killall or pgrep call against the running processes before the real command runs."""
import contextlib
import ctypes
import getopt
import os
import re
import signal
import stat
import subprocess
import sys
from collections import Counter, namedtuple

OPTIONS = {"pgrep": "LafilnoqvxF:G:P:U:d:g:t:u:", "pkill": "ILafilnovxF:G:P:U:g:t:u:", "killall": "c:dej:Ilmqst:u:vz"}
SIGNALS = {item.name.removeprefix("SIG") for item in signal.Signals}
HARMLESS = {"-l", "-s", "-d"}
IDENTITY = re.compile(rb"\0((?:T3CODE_THREAD|CLAUDE_CODE_SESSION|CODEX_THREAD|ANTIGRAVITY_CONVERSATION)_ID=[^\0]+)")
KERN_PROCARGS2 = (1, 49)
MOST_ARGUMENT_BYTES = 1 << 20
AGENTS = {"claude", "codex", "agy", "hermes"}
APPS = re.compile(r"(?:/System/|(?:/Users/[^/]+)?/Applications/(?!Xcode[^/]*\.app/Contents/Developer/))")
UNKNOWN_LIMIT = 5
REFUSED = 2
SAFE = "Stop processes by number instead: `pgrep -fl '<text>'`, read the list, then `kill <pid>` only for what you started."

Process = namedtuple("Process", "parent path ids readable")


class Refusal(Exception):
    pass


def is_signal(word):
    return bool(re.fullmatch(r"-\+?\d+", word)) or word[:1] == "-" and word[1:].upper().removeprefix("SIG") in SIGNALS


def split_call(tool, words):
    """Reads the words as the real tool does: pkill takes a signal only as its first word, killall takes one anywhere."""
    if tool == "killall":
        end = words.index("--") if "--" in words else len(words)
        words = [word for word in words[:end] if not is_signal(word)] + words[end:]
    elif tool == "pkill" and words and is_signal(words[0]):
        words = words[1:]
    options, names = getopt.getopt(words, OPTIONS[tool])
    marked = len(names) < len(words) and words[len(words) - len(names) - 1] == "--"
    late = next((name for name in names[1 if marked else 0:] if name.startswith("-") and len(name) > 1), None)
    if late:
        raise Refusal(f"`{late}` comes after the search text. macOS reads it, and every word after it, as more search texts, "
                      f"so {tool} would match far more than you meant. Put every option before the search text.")
    return options, names


def run(*command):
    return subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=20)


def matches_of(tool, options, names):
    """Asks pgrep, or killall in its show-only mode, which processes the call would reach."""
    kept = [part for flag, value in options if flag not in {"-I", "-l"} for part in (flag, value) if part]
    if tool == "killall":
        shown = run("/usr/bin/killall", "-s", *kept, "--", *names)
        return [int(pid) for pid in re.findall(r"^kill -\w+ (\d+)$", shown.stdout, re.M)]
    found = run("/usr/bin/pgrep", *kept, "--", *names)
    if found.returncode > 1:
        raise Refusal(f"pgrep could not check it: {found.stderr.strip()[:200]}.")
    return [int(pid) for pid in found.stdout.split()]


def read_processes():
    listing = run("/bin/ps", "-axo", "pid=,ppid=,comm=")
    if listing.returncode:
        raise Refusal("The list of running processes could not be read, so nothing shows whose processes this would stop.")
    libc, buffer = ctypes.CDLL(None), ctypes.create_string_buffer(MOST_ARGUMENT_BYTES)
    processes = {}
    for pid, parent, path in re.findall(r"^\s*(\d+)\s+(\d+) (.*)$", listing.stdout, re.M):
        size = ctypes.c_size_t(MOST_ARGUMENT_BYTES)
        failed = libc.sysctl((ctypes.c_int * 3)(*KERN_PROCARGS2, int(pid)), 3, buffer, ctypes.byref(size), None, ctypes.c_size_t(0))
        details = b"" if failed else ctypes.string_at(buffer, size.value)
        processes[int(pid)] = Process(int(parent), path, frozenset(IDENTITY.findall(details)), b"\0PATH=" in details)
    return processes


def ancestors(pid, processes):
    chain = []
    while pid in processes and pid > 1 and pid not in chain:
        chain.append(pid)
        pid = processes[pid].parent
    return chain


def started_below(processes):
    below = {}
    for child, process in processes.items():
        for above in ancestors(child, processes)[1:] if process.ids else ():
            below.setdefault(above, set()).add(process.ids)
    return below


class Session:
    """What the calling session started, told by the IDs its programs inherit and by who started whom."""

    def __init__(self, caller, processes, mine):
        self.processes, self.mine, self.callers = processes, mine, ancestors(caller, processes)
        self.below = started_below(processes)
        agent = next((place for place, pid in enumerate(self.callers) if self.is_agent(pid) or self.is_ssh_login(pid)), 0)
        self.root = set(self.callers[:agent + 1])

    def is_agent(self, pid):
        return os.path.basename(self.processes[pid].path) in AGENTS

    def is_ssh_login(self, pid):
        """The shell that the ssh server started for this one connection."""
        above = self.processes.get(self.processes[pid].parent)
        return bool(above) and os.path.basename(above.path).startswith("sshd")

    def is_outside(self, pid):
        return self.is_agent(pid) or self.processes[pid].readable or bool(APPS.match(self.processes[pid].path))

    def owner(self, pid):
        chain, process = ancestors(pid, self.processes), self.processes[pid]
        if pid in self.callers or APPS.match(process.path) and not self.root & set(chain):
            return "other"
        if not process.ids and pid in self.below:
            return "own" if all(ids & self.mine for ids in self.below[pid]) else "other"
        for above in chain:
            if self.processes[above].ids:
                return "own" if self.processes[above].ids & self.mine else "other"
            if above in self.root:
                return "own"
        return "other" if any(map(self.is_outside, chain)) else "unknown"


def check_matches(matches, processes, mine, caller):
    session = Session(caller, processes, mine)
    owners = {pid: session.owner(pid) for pid in matches if pid in processes and pid != caller}
    count = Counter(owners.values())
    if not count["other"] and count["unknown"] <= UNKNOWN_LIMIT:
        return
    names = Counter(os.path.basename(processes[pid].path) for pid, kind in owners.items() if kind != "own")
    listed = ", ".join(f"{number} {name}" for name, number in names.most_common(6))
    yours = " ".join(str(pid) for pid, kind in owners.items() if kind == "own")
    raise Refusal(f"Matches: {len(owners)}. Not known to be from this session: {len(owners) - count['own']} ({listed}). "
                  + (f"From this session: {yours}." if yours else "None is from this session."))


def check(tool, words, environment, caller):
    """Codex's sandbox hides the process list, and lets a command signal only what runs inside the same sandbox."""
    try:
        options, names = split_call(tool, words)
    except getopt.GetoptError as problem:
        if tool == "pgrep" or {"-help", "--help"} & set(words):
            return
        raise Refusal(f"Its options could not be read: {problem}.")
    flags = {flag for flag, _ in options}
    if tool == "pgrep" or tool == "killall" and (flags & HARMLESS or not names and not flags & {"-u", "-t", "-c"}):
        return
    if b"CODEX_SANDBOX" in environment:
        return
    matches = matches_of(tool, options, names)
    mine = set(IDENTITY.findall(b"".join(b"\0%s=%s" % pair for pair in environment.items())))
    if matches:
        check_matches(matches, read_processes(), mine, caller)


def hidden(stream):
    try:
        return os.fstat(stream).st_rdev == os.stat(os.devnull).st_rdev and stat.S_ISCHR(os.fstat(stream).st_mode)
    except OSError:
        return True


def main():
    real, words = sys.argv[1], sys.argv[2:]
    tool = os.path.basename(real)
    try:
        check(tool, words, os.environb, os.getpid())
    except (Refusal, OSError, subprocess.SubprocessError) as problem:
        reason = str(problem) if isinstance(problem, Refusal) else f"The check failed ({type(problem).__name__})."
        stream = 1 if tool != "pgrep" and hidden(2) else 2
        with contextlib.suppress(OSError):
            os.write(stream, f"{tool} refused, nothing was stopped. {reason} {SAFE}\n".encode(errors="replace"))
        sys.exit(REFUSED)
    signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    os.execv(real, [real, *words])


if __name__ == "__main__":
    main()
