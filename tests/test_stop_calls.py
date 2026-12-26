#!/usr/bin/env python3
"""Calls that would stop too much are found inside ssh, here-documents and piped scripts, and the guard is first in every shell."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared/hooks"))
import stop_calls as gate

LINE = "pkill -f 'spawn_main.*' -u someone -P 1"
SSH = "ssh -i ~/.ssh/key -o IdentitiesOnly=yes -o BatchMode=yes someone@192.0.2.1"


class Calls(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()

    def answer(self, command, session=""):
        return gate.refusal(command, str(self.folder), session) or ""

    def test_the_line_that_closed_everything_in_every_wrapping(self):
        (self.folder / "stop.sh").write_text(f"#!/bin/bash\ncd /tmp\n{LINE}\n")
        for command in (LINE, f"{SSH} 'bash -s' <<'E'\ncd /tmp\n{LINE}\nE", f"{SSH} bash -s <<E\n{LINE}\nE", f'{SSH} "{LINE}"', f"{SSH} <<'E'\n{LINE}\nE",
                        f"cat <<'E' | {SSH} 'bash -s'\n{LINE}\nE", f"{SSH} 'bash -s' < stop.sh", f"cat stop.sh | {SSH} 'bash -s'", f"cat stop.sh | bash",
                        f'echo "{LINE}" | {SSH} \'bash -s\'', "bash stop.sh", f'bash -c "{LINE}"', f'{SSH} "bash -lc \\"pkill -f spawn_main -u someone\\""',
                        f"cat > new.sh <<'E'\n{LINE}\nE\n{SSH} 'bash -s' < stop.sh", f"sudo {LINE}", f"/usr/bin/{LINE}", f"x=1; (sleep 1; {LINE}) &",
                        f'echo "$({LINE})"', f"timeout 5 {LINE}", f"true && {LINE} || true", f'eval "{LINE}"', f"{SSH.replace('192.0.2.1', 'colab')} \"{LINE}\""):
            reason = self.answer(command)
            self.assertIn("nothing was stopped", reason, command)
            self.assertIn("comes after the search text", reason, command)
            self.assertIn("every option comes before the text", reason, command)

    def test_a_wide_search_where_the_guard_cannot_look(self):
        for command in (f"{SSH} 'pkill -f spawn_main'", f"{SSH} 'pkill -u someone -f spawn_main'", f"{SSH} 'pkill -P 1 -f spawn_main'", "/usr/bin/pkill -f spawn_main",
                        f"{SSH} 'bash -s' <<'E'\npkill -9 -f node\nE", "sudo pkill -f node", f"{SSH} 'killall -m node'", "pgrep -f node | xargs kill",
                        "pgrep -f node | grep -v 12 | xargs -n 1 kill -9", "kill $(pgrep -f node)", 'kill -9 "$(pgrep -f node)"', "P=$(pgrep -f node); kill $P",
                        'P="$(pgrep -f node)"; [ -n "$P" ] && kill "$P"', "for p in $(pgrep -f node); do kill $p; done", "pgrep -f node | while read p; do kill $p; done",
                        "kill `pgrep -f node`", f"{SSH} 'kill $(pgrep -f node)'"):
            self.assertIn("matches the whole command line", self.answer(command), command)

    def test_limited_and_harmless_calls_pass(self):
        inside = f"{self.folder}/a/b/c"
        session = "00000000-0000-4000-8000-000000000000"
        for command in ("pkill -f my-server", "pkill -u me -f my-server", "pgrep -fl node", f"{SSH} \"pgrep -fl 'spawn_main'\"", f"{SSH} 'kill 123 456'", f"{SSH} 'pkill -P 4711 -f x'",
                        "pkill -P $! -f x", f"{SSH} 'pkill -t ttys001 -f \"docker version\"'", "ssh -n -F .cache/colab/ssh_config colab 'pkill -f \"serve.mjs 5190\"'",
                        "ssh colab 'bash -s' <<'E'\npkill -f train.py\nE", 'pgrep -f "$PWD/server.mjs" | xargs kill', f"pgrep -f '/tmp/{session}/x.py' | xargs kill",
                        "pgrep -f node; kill 123", "node a.js & P=$!; pgrep -fl node; kill $P", "kill -0 $(pgrep -f node)", "killall -s node", f"{SSH} uptime",
                        "git commit -m 'explain pkill -f text -u me'", "git commit -m 'never write `pkill -f text -u me` or $(pkill -f a -n)'", f"grep -rn \"{LINE}\" docs", f"cat > notes.md <<'E'\n{LINE}\nE", f"python3 - <<'E'\nprint('''{LINE}''')\nE",
                        f"{SSH} python3 - <<'E'\n# {LINE}\nE", "ls", "", "echo 'unclosed"):
            self.assertEqual(self.answer(command, session), "", command)
        self.assertEqual(gate.refusal(f"pgrep -f {inside}/x | xargs kill", inside), None)

    def test_payloads_of_the_three_agents(self):
        def run(payload):
            done = subprocess.run([sys.executable, "-B", ROOT / "shared/hooks/stop_calls.py"], input=json.dumps(payload), capture_output=True, text=True)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            return json.loads(done.stdout) if done.stdout else None
        command = f"{SSH} 'bash -s' <<'E'\n{LINE}\nE"
        self.assertEqual(run({"session_id": "s", "cwd": "/", "tool_input": {"command": command}})["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(run({"toolCall": {"name": "run_command", "args": {"CommandLine": command, "Cwd": "/"}}})["decision"], "deny")
        self.assertIsNone(run({"tool_input": {"command": "ls"}}))


class Shells(unittest.TestCase):
    """Fresh shells with only a home folder, as the ssh server starts them. The real commands are stubs that only print."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        (self.home / ".awesome-agent").symlink_to(ROOT)
        links, self.stubs = self.home / ".local/share/stop-guard", self.home / "stubs"
        links.mkdir(parents=True)
        self.stubs.mkdir()
        for name in ("pkill", "killall", "pgrep"):
            (links / name).symlink_to(ROOT / "shared/guards/stop")
            (self.stubs / name).write_text(f'#!/bin/sh\necho "REAL {name} $*"\n')
            (self.stubs / name).chmod(0o755)
        for name in (".zshenv", ".zprofile", ".profile"):
            (self.home / name).write_text('. "$HOME/.awesome-agent/shared/guards/path.sh"\n')
        conf = self.home / ".config/fish/conf.d"
        conf.mkdir(parents=True)
        (conf / "stop-guard.fish").symlink_to(ROOT / "shared/guards/path.fish")
        self.shells = [found for found in map(shutil.which, ("zsh", "fish")) if found]

    def start(self, shell, options, text, stdin=None):
        env = {"HOME": str(self.home), "USER": "someone", "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "SSH_CONNECTION": "192.0.2.1 5 192.0.2.2 22", "STOP_GUARD_BIN": str(self.stubs)}
        return subprocess.run([shell, *options, text], input=stdin, capture_output=True, text=True, env=env, timeout=30)

    def test_the_guard_is_first_in_every_shell(self):
        guard = f"{self.home}/.local/share/stop-guard/pkill"
        for shell in self.shells:
            self.assertEqual(self.start(shell, ["-c"], "command -v pkill").stdout.strip(), guard, shell)
            self.assertEqual(self.start(shell, ["-c"], "bash -s", "command -v pkill\n").stdout.strip(), guard, shell)
            self.assertEqual(self.start(shell, ["-l", "-c"], "command -v pkill").stdout.strip(), guard, shell)
        self.assertEqual(self.start("/bin/bash", ["-lc"], "command -v pkill").stdout.strip(), guard)

    def test_the_line_itself_reaches_the_guard_and_nothing_else(self):
        for shell in self.shells:
            for done in (self.start(shell, ["-c"], LINE), self.start(shell, ["-c"], "bash -s", f"{LINE}\n")):
                self.assertNotIn("REAL", done.stdout + done.stderr, shell)
                self.assertIn("pkill refused, nothing was stopped. `-u` comes after the search text", done.stderr, shell)

    def test_sync_adds_the_line_once_and_leaves_linked_files_alone(self):
        function = (ROOT / "meta/sync.sh").read_text().split("sync_stop_guard() {", 1)[1].split("\n}\n", 1)[0]
        home = self.home / "other"
        (home / ".config/fish").mkdir(parents=True)
        (home / "dotfiles").mkdir()
        (home / "dotfiles/zprofile").write_text("mine\n")
        (home / ".zprofile").symlink_to("dotfiles/zprofile")
        (home / ".zshenv").write_text("export A=1")
        script = f"set -euo pipefail\nPROJECT_ROOT={ROOT} TARGET_ROOT={home} DRY_RUN=false\nrun() {{ \"$@\"; }}\nlog() {{ :; }}\nlink_path() {{ ln -sfn \"$1\" \"$2\"; }}\nsync_it() {{{function}\n}}\nsync_it; sync_it\n"
        subprocess.run(["/bin/bash", "-c", script], check=True, capture_output=True, text=True)
        self.assertEqual((home / "dotfiles/zprofile").read_text(), "mine\n")
        self.assertEqual((home / ".zshenv").read_text().splitlines()[0], "export A=1")
        for name in (".zshenv", ".profile"):
            self.assertEqual((home / name).read_text().count("shared/guards/path.sh\" ] ||"), 1, name)
        self.assertTrue((home / ".local/share/stop-guard/pkill").exists() and (home / ".config/fish/conf.d/stop-guard.fish").exists())

    def test_the_path_does_not_grow(self):
        self.assertEqual(self.start("/bin/sh", ["-c"], '. ~/.profile; . ~/.profile; echo "$PATH"').stdout.count("stop-guard"), 1)


if __name__ == "__main__":
    unittest.main()
