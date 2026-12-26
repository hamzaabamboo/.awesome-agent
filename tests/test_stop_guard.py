import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path

GUARDS = Path(__file__).resolve().parents[1] / "shared/guards"
spec = importlib.util.spec_from_file_location("stop_guard", GUARDS / "stop_guard.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)

MINE, THEIRS = frozenset({b"T3CODE_THREAD_ID=mine"}), frozenset({b"T3CODE_THREAD_ID=theirs"})
NONE = frozenset()
TABLE = {
    pid: guard.Process(*row) for pid, row in {
        10: (1, "/Applications/T3 Code.app/Contents/MacOS/T3 Code", NONE, True),
        20: (10, "claude", MINE, True), 21: (20, "/bin/zsh", NONE, False), 22: (21, "/usr/bin/python3", MINE, True),
        23: (20, "/bin/bash", NONE, False), 24: (1, "/opt/node", MINE, True), 25: (1, "/bin/bash", NONE, False),
        26: (25, "/opt/node", MINE, True), 27: (1, "/Applications/Docker.app/Contents/MacOS/Docker", MINE, True),
        28: (1, "/Applications/Xcode.app/Contents/Developer/Python", MINE, True),
        29: (22, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", MINE, True),
        30: (10, "claude", THEIRS, True), 31: (30, "/bin/bash", NONE, False), 32: (1, "/opt/node", THEIRS, True),
        40: (1, "/opt/node", NONE, True), 41: (1, "claude", NONE, True), 42: (41, "/bin/bash", NONE, False),
        43: (10, "/usr/bin/caffeinate", NONE, False), 44: (40, "/usr/bin/ssh", NONE, False), 45: (1, "/opt/tmux", NONE, False),
        46: (45, "/opt/node", MINE, True), 47: (45, "/opt/node", THEIRS, True), 48: (20, "/bin/bash", NONE, False),
        49: (48, "/opt/node", THEIRS, True), 60: (1, "/opt/tmux", NONE, False), 61: (60, "/opt/node", MINE, True),
        **{pid: (1, "/bin/bash", NONE, False) for pid in range(50, 60)},
        70: (1, "sshd-session: me@notty", NONE, False), 71: (70, "/opt/fish", NONE, True), 72: (71, "/bin/bash", NONE, False),
        73: (72, "/usr/bin/python3", NONE, True), 74: (72, "/opt/node", NONE, True),
    }.items()
}
LATE = [
    ("pkill", "-f|text|-u|me|-n"), ("pkill", "-9|-f|text|-n"), ("pkill", "text|-9"), ("pkill", "-TERM|-u|me|text|-f"),
    ("pkill", "-term|text|-f"), ("pkill", "-f|--|text|-n"), ("pgrep", "-f|text|-u|me"), ("pgrep", "-x|Electron|-l"),
    ("killall", "node|-u|me"), ("killall", "-m|--|a|-int"), ("killall", "-qm|node|-v"),
]
ORDERED = [
    ("pkill", "-f|text"), ("pkill", "-9|-f|text"), ("pkill", "-KILL|-u|me|-f|a b -n"), ("pkill", "-f|--|--user-data-dir=/x"),
    ("pkill", "-P|12"), ("pkill", "-USR1|-x|run"), ("pkill", "-sigkill|-f|a"), ("pkill", "-LF|/a.pid"), ("pgrep", "-fl|text"),
    ("pgrep", "-u|me|-n|-f|a|b"), ("pgrep", "-f|-"), ("killall", "-9|node"), ("killall", "-u|me|-SIGTERM|node"), ("killall", "node|-kill"),
]


def refused(call, *arguments):
    try:
        call(*arguments)
    except guard.Refusal as refusal:
        return str(refusal)
    return ""


class Order(unittest.TestCase):
    def split(self, tool, words):
        return refused(guard.split_call, tool, words)

    def test_options_after_the_search_text(self):
        for tool, words in LATE:
            self.assertIn("comes after the search text", self.split(tool, words.split("|")), (tool, words))
        for tool, words in ORDERED:
            self.assertEqual("", self.split(tool, words.split("|")), (tool, words))


class Ownership(unittest.TestCase):
    def matches(self, *pids):
        return refused(guard.check_matches, pids, TABLE, MINE, 22)

    def test_own_processes_pass(self):
        for pids in [(), (22,), (23,), (24,), (25,), (26,), (28,), (29,), (60, 61), (23, 24, 25, 26, 28), (50,), (50, 51, 52, 53, 54), (24, 50), (999,)]:
            self.assertEqual("", self.matches(*pids), pids)

    def test_others_are_refused(self):
        for pids in [(10,), (20,), (27,), (30,), (31,), (32,), (40,), (42,), (43,), (44,), (45,), (48,), (21,), (24, 32), tuple(range(50, 56)), tuple(TABLE)]:
            self.assertIn("Not known to be from this session", self.matches(*pids), pids)

    def test_refusal_names_what_is_yours(self):
        self.assertIn("From this session: 24.", self.matches(24, 32))
        self.assertIn("Matches: 2. Not known to be from this session: 1 (1 node).", self.matches(24, 32))

    def test_over_ssh_only_what_the_connection_started_is_own(self):
        self.assertEqual("", refused(guard.check_matches, (74,), TABLE, set(), 73))
        for pid in (24, 29, 40, 41):
            self.assertIn("None is from this session", refused(guard.check_matches, (pid,), TABLE, set(), 73), pid)


class RealCalls(unittest.TestCase):
    """Runs the entry point against the real process list. The real commands are stubs that only print, and every call
    names its link by full path and sends signal 0, so nothing can be stopped even if a stub is missing."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.links, stubs = Path(folder.name, "links"), Path(folder.name, "stubs")
        self.links.mkdir()
        stubs.mkdir()
        for name in ("pkill", "killall", "pgrep"):
            (self.links / name).symlink_to(GUARDS / "stop")
            (stubs / name).write_text(f'#!/bin/sh\necho "REAL {name} $*"\n')
            (stubs / name).chmod(0o755)
        self.marker = f"stop-guard-{uuid.uuid4().hex}"
        self.plain = {"PATH": "/usr/bin:/bin", "HOME": os.environ["HOME"], "STOP_GUARD_BIN": str(stubs)}

    def call(self, command, after="", **identity):
        tool, _, words = command.partition(" ")
        signal = "" if tool == "pgrep" or words.startswith("-") and guard.is_signal(words.split()[0]) else "-0 "
        line = f"{self.links}/{tool} {signal}{words} {after}"
        return subprocess.run(["/bin/sh", "-c", line], capture_output=True, text=True, env={**self.plain, **identity}, timeout=60)

    def start(self, marker, **identity):
        code = "import sys, time; print(1, flush=True); time.sleep(120)"
        process = subprocess.Popen([sys.executable, "-c", code, marker], env={**self.plain, **identity}, stdout=subprocess.PIPE, start_new_session=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        process.stdout.readline()

    def assert_refused(self, reason, result):
        self.assertEqual((2, ""), (result.returncode, result.stdout), result.args)
        self.assertIn("refused, nothing was stopped. ", result.stderr)
        self.assertIn(reason, result.stderr, result.args)

    def test_each_agent_is_checked_and_others_are_not(self):
        late = f"pkill -f {self.marker} -u nobody -n"
        for name in ("T3CODE_THREAD_ID", "CLAUDECODE", "CODEX_THREAD_ID", "ANTIGRAVITY_AGENT"):
            self.assert_refused("`-u` comes after", self.call(late, **{name: "1"}))
        self.assertEqual(f"REAL pkill -0 -f {self.marker} -u nobody -n \n".split(), self.call(late).stdout.split())
        self.assertIn("REAL pkill", self.call(late, SHELLOPTS="nounset").stdout)

    def test_commands_over_ssh_are_checked_and_a_person_at_a_terminal_is_not(self):
        late = f"pkill -f {self.marker} -u nobody -P 1"
        self.assert_refused("`-u` comes after", self.call(late, SSH_CONNECTION="1.2.3.4 5 6.7.8.9 22"))
        self.assertIn("REAL pkill", self.call(late, SSH_CONNECTION="1.2.3.4 5 6.7.8.9 22", SSH_TTY="/dev/ttys001").stdout)

    def test_own_process_reaches_the_real_command(self):
        for name in ("T3CODE_THREAD_ID", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "ANTIGRAVITY_CONVERSATION_ID"):
            marker, identity = self.marker + name, {name: self.marker, "CLAUDECODE": "1"}
            self.start(marker, **identity)
            result = self.call(f"pkill -f '{marker}$'", **identity)
            self.assertEqual(f"REAL pkill -0 -f {marker}$\n", result.stdout, result.stderr)

    def test_names_in_the_arguments_do_not_count(self):
        self.start(f"T3CODE_THREAD_ID=theirs {self.marker}", T3CODE_THREAD_ID="mine")
        self.assertIn("REAL ", self.call(f"pkill -f '{self.marker}$'", T3CODE_THREAD_ID="mine").stdout)
        self.assert_refused("None is from this session", self.call(f"pkill -f '{self.marker}$'", T3CODE_THREAD_ID="theirs"))

    def test_renamed_process_keeps_its_owner(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        title = self.marker[-12:]
        code = f"process.title = '{title}'; console.log(1); setTimeout(() => 0, 120000)"
        process = subprocess.Popen([node, "-e", code], env={**self.plain, "T3CODE_THREAD_ID": "theirs"}, stdout=subprocess.PIPE, start_new_session=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        process.stdout.readline()
        self.assert_refused("None is from this session", self.call(f"pkill -f {title}", T3CODE_THREAD_ID="mine"))
        self.assertIn("REAL ", self.call(f"pkill -f {title}", T3CODE_THREAD_ID="theirs").stdout)

    def test_wide_calls_are_refused(self):
        user = subprocess.run(["id", "-un"], capture_output=True, text=True, check=True).stdout.strip()
        for command in ("pkill -f .", "pkill -v -f zzz", "killall -m .", "killall -qm .", "killall -m '[[:alpha:]]'", f"killall -qu {user}"):
            self.assert_refused("Not known to be from this session", self.call(command, T3CODE_THREAD_ID="mine"))

    def test_unreadable_calls_are_refused(self):
        self.assert_refused("options could not be read", self.call("pkill -Q -f a", CLAUDECODE="1"))
        self.assert_refused("options could not be read", self.call("pkill -D -f a", CLAUDECODE="1"))
        self.assert_refused("comes after", self.call("pkill -f a $(printf '%b' '-\\0377')", CLAUDECODE="1"))
        self.assert_refused("pgrep could not check it", self.call("pkill -F /dev/stdin", CLAUDECODE="1"))

    def test_harmless_calls_are_left_to_the_real_command(self):
        for command in (f"pkill -f {self.marker}x[y]", "killall -vs node", "killall -l", "killall", "killall --help", "pgrep -fl node", "pgrep -Q"):
            self.assertIn("REAL ", self.call(command, CLAUDECODE="1").stdout, command)

    def test_refusal_stays_visible_when_errors_are_hidden(self):
        self.assertIn("refused", self.call("pkill -f a -n", "2>/dev/null", CLAUDECODE="1").stdout)
        self.assertEqual("", self.call("pgrep -f a -n", "2>/dev/null", CLAUDECODE="1").stdout)


if __name__ == "__main__":
    unittest.main()
