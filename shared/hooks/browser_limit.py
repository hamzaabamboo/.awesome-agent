#!/usr/bin/env python3
"""PreToolUse gate for Claude, Codex and Antigravity: only a few test browser sessions at a time on a machine with a limit."""
import fcntl
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "guards"), str(ROOT / "hooks")]
import heavy_jobs
import limits
from limits import LIBC, ctypes

STATE = Path(os.environ.get("BROWSER_LIMIT_STATE", Path.home() / ".local/state/browser-limit.json"))
THREADS = Path.home() / ".t3/userdata/statev2.sqlite"
STARTING_SECONDS = 20
MOST_FILES = 40
MAX_DEPTH = 3
WORTH_A_LOOK = re.compile(r"agent-browser|playwright|puppeteer|\b(?:node|bun|deno|tsx|ts-node|python[\d.]*|npm|pnpm|yarn|bash|sh|zsh|source)\b|\.sh\b")

TEST_BROWSER = re.compile(r"/\.agent-browser/browsers/|/ms-playwright/|/puppeteer/|Google Chrome for Testing|headless[-_]shell")
NO_BROWSER = re.compile(r"crashpad|^ffmpeg")
RUNNER = re.compile(r"(?:node|bun|deno|tsx|npm|npx|pnpm|yarn|[Pp]ython[\d.]*)$")
DAEMON = "agent-browser"
PROGRAM = r"agent-browser(?:-(?:darwin|linux|win32)(?:-\w+)+)?(?:\.(?:js|exe))?"
PROGRAM_NAME = re.compile(PROGRAM)
PROGRAM_WORD = rf"(?:[^\s\"'`]*/)?{PROGRAM}(?:@[\w.^~-]+)?"
STARTER = r"(?:\b(?:run|Popen|call|check_call|check_output|system|popen|spawn|spawnSync|exec|execSync|execFile|execFileSync|execa|sh|shell|bash)\s*\(|\$(?=`))"
STARTS_PROGRAM = re.compile(
    rf"{STARTER}\s*[frbu]*([\"'`])(?:[^\"'`\n]*[\s;&|(])?{PROGRAM_WORD}(?:\1|\s)"
    rf"|\[\s*[frbu]*([\"'`]){PROGRAM_WORD}\2"
    rf"|[\"'](?:npx|bunx|pnpx|dlx)[\"'][^\])]{{0,80}}[\"']{PROGRAM_WORD}[\"']")
CLOSES = re.compile(r"[^\n;\])]*[\s\"'`]close\b")
PROGRAM_VARIABLE = re.compile(rf"^\s*(?:(?:export|const|let|var)\s+)*(\w+)\s*=[^\n]*?([\"'`]){PROGRAM_WORD}\2", re.M)

LIBRARY = re.compile(r"""["'](?:@playwright/test|playwright(?:-core|-extra)?|puppeteer(?:-core|-extra)?)["']""")
PYTHON_LIBRARY = re.compile(r"^\s*(?:from|import)\s+(?:playwright|patchright|pyppeteer)\b", re.M)
LAUNCH = re.compile(r"\.\s*launch(?:PersistentContext|Server|_persistent_context)?\s*\(")
IMPORTED = re.compile(r"""(?:\bfrom|\bimport|\brequire\s*\(|\bimport\s*\()\s*["'](\.{1,2}/[^"']+)["']""")
ENDINGS = ("", ".mjs", ".js", ".ts", ".cjs", ".mts", ".tsx", "/index.js", "/index.ts")
SCRIPT_FILE = re.compile(r"\.(?:[cm]?[jt]sx?|py)$")
NO_START = {"session", "skills", "install", "upgrade", "doctor", "profiles", "dashboard", "connect", "plugin", "help"}
ELSEWHERE = {"--cdp", "--auto-connect", "-p", "--provider", "--help", "-h", "--version", "-V"}
PLAYWRIGHT_VERBS = {"test", "open", "codegen", "screenshot", "pdf", "cr", "ff", "wk", "run-server"}
VARIABLE = re.compile(r"\$(?:\{(\w+)(?::?-([^}]*))?\}|(\w+))")

REFUSED = (
    "This Mac runs at most {} test browser sessions at a time, across all agents, because their memory has crashed it. "
    "Running now: {}. Use a session you already have, or wait until one is closed and try again. "
    "Close only sessions you started yourself, and do not start a browser some other way."
)

Browser = namedtuple("Browser", "name thread seconds")
Process = namedtuple("Process", "parent seconds path")


def environment(pid):
    size = ctypes.c_size_t(1 << 20)
    buffer = ctypes.create_string_buffer(size.value)
    if LIBC.sysctl((ctypes.c_int * 3)(1, 49, pid), 3, buffer, ctypes.byref(size), None, ctypes.c_size_t(0)):
        return {}
    pairs = (item.split("=", 1) for item in ctypes.string_at(buffer, size.value).decode(errors="replace").split("\0") if "=" in item)
    return dict(pairs)


def age(text):
    days, _, clock = text.rpartition("-")
    seconds = 0
    for part in clock.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds + 86400 * int(days or 0)


def read_processes():
    listing = subprocess.run(["/bin/ps", "-axo", "pid=,ppid=,etime=,comm="], capture_output=True, text=True, errors="replace", timeout=8)
    return {int(pid): Process(int(parent), age(elapsed), path)
            for pid, parent, elapsed, path in re.findall(r"^\s*(\d+)\s+(\d+)\s+([\d:-]+)\s+(.*)$", listing.stdout, re.M)}


def is_test_browser(process):
    base = os.path.basename(process.path)
    own_chrome = base == "Google Chrome" and process.parent > 1
    return bool(TEST_BROWSER.search(process.path) or own_chrome) and not NO_BROWSER.search(base)


def running(processes, read_environment=environment):
    """The browser sessions that are open: one per agent-browser daemon, one per script or test run whatever number of browsers it has."""
    found = {}
    for pid, process in processes.items():
        if not is_test_browser(process) or process.parent in processes and is_test_browser(processes[process.parent]):
            continue
        above, chain = process.parent, []
        while above > 1 and above in processes and above not in chain:
            chain.append(above)
            above = processes[above].parent
        names = {each: os.path.basename(processes[each].path) for each in chain}
        daemon = next((each for each in chain if names[each].startswith(DAEMON)), None)
        top = daemon or next((each for each in reversed(chain) if RUNNER.match(names[each])), pid)
        details = read_environment(top)
        name = details.get("AGENT_BROWSER_SESSION") or "default" if daemon else None
        key = f"session {name}" if daemon else f"run {top}"
        found[key] = Browser(name or f"{names.get(top, 'browser')} (pid {top})", details.get("T3CODE_THREAD_ID"), processes[top].seconds)
    return found


def read_file(path):
    try:
        return path.read_text(errors="replace") if path.is_file() and path.stat().st_size <= heavy_jobs.SCRIPT_BYTES else ""
    except OSError:
        return ""


def opens_browser(text, folder, python=False, seen=None):
    """Whether a program starts a browser itself or through a file it imports."""
    if python:
        return bool(PYTHON_LIBRARY.search(text) and LAUNCH.search(text))
    seen = set() if seen is None else seen
    if LIBRARY.search(text) and LAUNCH.search(text):
        return True
    has_library = bool(LIBRARY.search(text))
    for name in IMPORTED.findall(text):
        path = next((path for path in (Path(os.path.normpath(folder / (name + ending))) for ending in ENDINGS) if path.is_file()), None)
        if path is None or path in seen or len(seen) >= MOST_FILES:
            continue
        seen.add(path)
        imported = read_file(path)
        if opens_browser(imported, path.parent, seen=seen) or has_library and LAUNCH.search(imported) or LIBRARY.search(imported) and LAUNCH.search(text):
            return True
    return False


def starts_agent_browser(text):
    """Whether a program runs agent-browser. Its name in a list, a comparison or a message is no start."""
    if any(not CLOSES.match(text, match.end() - 1) for match in STARTS_PROGRAM.finditer(text)):
        return True
    names = {match[1] for match in PROGRAM_VARIABLE.finditer(text)}
    return any(re.search(rf"(?:{STARTER}|\[)\s*(?:\[\s*)?{re.escape(name)}\s*[,\])]", text) for name in names)


class Reader:
    """Lists what a command does with test browsers, in order: ("open", session), ("close", session) or ("run", None)."""

    def __init__(self):
        self.events, self.variables = [], dict(os.environ)

    def values(self, text):
        """What a word may stand for. None marks a value that only the shell knows, "new" one that a loop makes up."""
        match = VARIABLE.search(text)
        if not match:
            return [None] if "$(" in text or "`" in text else [text]
        known = self.variables.get(match[1] or match[3]) or match[2]
        if known is None:
            return [None]
        return [value and text.replace(match[0], value) for value in (known if isinstance(known, list) else [known])]

    def read(self, command, folder, depth=0):
        written = dict(heavy_jobs.written_scripts(command))
        for match in heavy_jobs.HEREDOC.finditer(command):
            line = command[command.rfind("\n", 0, match.start()) + 1:match.start()]
            program = re.search(r"\b(?:node|bun|deno|tsx|(python[\d.]*))\b", line)
            if program and ">" not in line + match[3]:
                self.read_code(match[0], Path(folder), bool(program[1]))
        try:
            parts = list(heavy_jobs.segments(command))
        except ValueError:
            plain = re.sub(r"[\"'()]", " ", heavy_jobs.HEREDOC.sub("\n", command))
            parts = [piece.split() for piece in re.split(r"[;&|\n]+", plain)]
        for words in parts:
            folder = self.read_words(list(words), folder, written, depth)

    def read_words(self, words, folder, written, depth):
        if words[:1] == ["for"] and words[2:3] == ["in"]:
            items = [value for word in words[3:] for value in self.values(word)]
            self.variables[words[1]] = items if items and None not in items else ["new"]
            return folder
        while words and (heavy_jobs.ASSIGNMENT.match(words[0]) or words[0] in {"export", "env", "local", "declare"}):
            if heavy_jobs.ASSIGNMENT.match(words[0]):
                name, value = words[0].split("=", 1)
                self.variables[name] = self.values(value)[0]
            words = words[1:]
        words = heavy_jobs.strip_prefixes(words)
        if words and os.path.basename(words[0]) == "heavy":
            words = heavy_jobs.strip_prefixes(words[1:])
        if not words:
            return folder
        if words[0] == "cd" and len(words) == 2:
            return os.path.join(folder, os.path.expanduser(self.values(words[1])[0] or words[1]))
        self.read_program(words, folder, written, depth)
        return folder

    def read_program(self, words, folder, written, depth):
        name, rest = re.sub(r"(?<=.)@[\w.^~-]+$|\.[cm]?js$", "", os.path.basename(words[0])), words[1:]
        if PROGRAM_NAME.fullmatch(name):
            return self.read_agent_browser(rest)
        if name in {"playwright", "playwright-core", "playwright-cli"}:
            if set(rest[:3]) & (PLAYWRIGHT_VERBS if name != "playwright-cli" else {"open"}) and not {"--list", "--help", "-h"} & set(rest):
                self.events.append(("run", None))
            return None
        if name in {"npx", "bunx", "pnpx"}:
            rest = heavy_jobs.skip_options(rest, heavy_jobs.RUNNER_VALUES)
            return self.read_program(rest, folder, written, depth) if rest else None
        if name in heavy_jobs.MANAGERS and (rest := self.managed(name, rest, folder, depth)) is None:
            return None
        if depth < MAX_DEPTH and (text := heavy_jobs.script_text(words, folder, written)):
            return self.read(text, folder, depth + 1)
        if name in {".", "source"}:
            self.variables["AGENT_BROWSER_SESSION"] = None
        file = next((at for at, word in enumerate(rest) if not word.startswith("-")), None)
        if file is not None and RUNNER.match(name) and PROGRAM_NAME.fullmatch(os.path.basename(rest[file])):
            return self.read_agent_browser(rest[file + 1:])
        if RUNNER.match(name) or name in {"ts-node", "uv"}:
            self.read_script(rest, folder, written, name.lower().startswith("python"))
        return None

    def managed(self, name, rest, folder, depth):
        """Follows `npm run x` into package.json and `pnpm exec x` to x. The words are returned when bun itself runs a file."""
        rest = heavy_jobs.skip_options(rest, heavy_jobs.MANAGER_VALUES)
        if rest and rest[0] in {"exec", "dlx", "x"}:
            rest = heavy_jobs.skip_options(rest[1:], heavy_jobs.RUNNER_VALUES)
            return self.read_program(rest, folder, {}, depth) if rest else None
        if rest and rest[0] in {"run", "run-script"}:
            rest = heavy_jobs.skip_options(rest[1:], heavy_jobs.MANAGER_VALUES)
        if name == "bun" and rest and SCRIPT_FILE.search(rest[0]):
            return rest
        try:
            script = json.loads(read_file(Path(folder, "package.json"))).get("scripts", {}).get(rest[0]) if rest else None
        except (ValueError, AttributeError):
            script = None
        if script and depth < MAX_DEPTH:
            self.read(script, folder, depth + 1)
        return None

    def read_agent_browser(self, rest):
        preset = self.variables.get("AGENT_BROWSER_SESSION", "default")
        sessions, plain, place = preset if isinstance(preset, list) else [preset], [], 0
        while place < len(rest):
            word = rest[place]
            if word == "--session" and place + 1 < len(rest):
                sessions, place = self.values(rest[place + 1]), place + 1
            elif word.startswith("--session="):
                sessions = self.values(word.split("=", 1)[1])
            elif not word.startswith("-"):
                plain.append(word)
            place += 1
        flags = {word.split("=", 1)[0] for word in rest}
        if {"close", "quit", "exit"} & set(plain[:2]):
            self.events += [("close", "*" if "--all" in flags else session) for session in sessions]
        elif plain and not flags & ELSEWHERE and not set(plain[:1]) & NO_START:
            self.events += [("open", session) for session in sessions]

    def read_script(self, rest, folder, written, python):
        inline = next((rest[place + 1] for place, word in enumerate(rest[:-1]) if word in {"-e", "--eval", "-c", "-p"}), None)
        file = next((word for word in rest if SCRIPT_FILE.search(word) and not word.startswith("-")), None)
        if inline is not None:
            text, home = inline, Path(folder)
        elif file:
            path = Path(folder, os.path.expanduser(self.values(file)[0] or file))
            text, home = written.get(path.name) or read_file(path), path.parent
        else:
            return
        self.read_code(text, home, python)

    def read_code(self, text, home, python):
        if opens_browser(text, home, python):
            self.events.append(("run", None))
        elif starts_agent_browser(text):
            self.events.append(("open", None))


def refusal(events, open_now, me, most):
    """Plays the events against the open sessions. Returns the new ones, or None when one start too many is among them."""
    active, new = dict(open_now), []
    for what, name in events:
        key = f"session {name}" if name else f"run by {me}"
        if what == "close":
            active = {} if name == "*" else {each: value for each, value in active.items() if each != key}
        elif key in active or what == "open" and name is None and me and any(each.thread == me for each in active.values()):
            continue
        elif len(active) >= most:
            return None
        else:
            active[key] = Browser(name, me, 0)
            new.append(key)
    return new


def with_starting(open_now, starts, now):
    """Adds what was let through a moment ago and has no browser process yet."""
    merged = dict(open_now)
    for key, (thread, at) in starts.items():
        scripts = [each for known, each in open_now.items() if known.startswith("run ") and each.thread == thread]
        if key not in open_now and not (key.startswith("run by") and scripts):
            merged[key] = Browser(key.removeprefix("session ") if key.startswith("session ") else "a browser script", thread, now - at)
    return merged


def describe(browsers):
    titles = {}
    try:
        with sqlite3.connect(f"file:{THREADS}?mode=ro", uri=True, timeout=1) as db:
            for thread in {each.thread for each in browsers if each.thread}:
                row = db.execute("select title from orchestration_v2_projection_threads where thread_id = ?", (thread,)).fetchone()
                titles[thread] = row and row[0]
    except sqlite3.Error:
        pass
    return "; ".join(f"`{each.name}` of {titles.get(each.thread) or 'a session without a name'}, open for {round(each.seconds / 60)} min" for each in browsers)


def check(command, folder, me, most):
    if not WORTH_A_LOOK.search(command):
        return None
    reader = Reader()
    reader.read(command, folder)
    if not any(what != "close" for what, _ in reader.events):
        return None
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with STATE.open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        now = time.time()
        try:
            starts = {key: value for key, value in json.loads(handle.read()).items() if now - value[1] < STARTING_SECONDS}
        except (ValueError, AttributeError, TypeError, IndexError):
            starts = {}
        open_now = with_starting(running(read_processes()), starts, now)
        new = refusal(reader.events, open_now, me, most)
        if new is None:
            return REFUSED.format(most, describe(open_now.values()))
        starts.update({key: [me, now] for key in new})
        handle.truncate(0)
        handle.write(json.dumps(starts))
    return None


def main():
    try:
        payload = json.load(sys.stdin)
        call = payload.get("toolCall")
        arguments = call["args"] if call else payload["tool_input"]
        command = arguments["CommandLine" if call else "command"]
        folder = arguments.get("Cwd") or payload.get("cwd") or os.getcwd()
        most = limits.limits().get("browser_sessions")
        reason = check(command, folder, os.environ.get("T3CODE_THREAD_ID") or payload.get("session_id") or payload.get("conversationId"), most) if most else None
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError) as error:
        print(f"browser_limit: {error!r}", file=sys.stderr)
        return
    if reason and call:
        print(json.dumps({"decision": "deny", "reason": reason}))
    elif reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
