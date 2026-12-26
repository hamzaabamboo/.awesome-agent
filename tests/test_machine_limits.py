#!/usr/bin/env python3
"""Free disk, swap in use and open test browsers: what may start, on made-up values."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "shared/hooks"), str(ROOT / "shared/guards")]
import browser_limit as gate
import limits
from browser_limit import Browser, Process

heavy = importlib.util.module_from_spec(importlib.util.spec_from_loader("heavy", SourceFileLoader("heavy", str(ROOT / "meta/heavy"))))
heavy.__loader__.exec_module(heavy)
ALLOWED = {"disk_free_gb": 10, "swap_used_gb": 8, "browser_sessions": 2, "tell": "PC guy"}
CHROME = "/Users/me/.agent-browser/browsers/chrome-1/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"
SHELL = "/Users/me/Library/Caches/ms-playwright/chromium_headless_shell-1/chrome-headless-shell"


class Room(unittest.TestCase):
    def missing(self, disk, swap, allowed=ALLOWED):
        with mock.patch.object(limits, "disk_free", return_value=disk), mock.patch.object(limits, "swap_used", return_value=swap):
            return limits.shortage(allowed)

    def test_both_limits(self):
        self.assertIsNone(self.missing(10, 7.9))
        self.assertIn("disk: 8.5 GB free, 10 needed, 1.5 too little", self.missing(8.5, 0))
        self.assertIn("swap: 9.2 GB in use, limit 8, 1.2 too much", self.missing(50, 9.2))
        self.assertIn(" and ", self.missing(1, 9))
        self.assertIsNone(self.missing(1, 9, {}))

    def test_real_readings(self):
        self.assertGreater(limits.disk_free(), 0)
        shown = subprocess.run(["sysctl", "-n", "vm.swapusage"], capture_output=True, text=True).stdout
        if "used = " in shown:
            self.assertAlmostEqual(limits.swap_used(), float(shown.split("used = ")[1].split("M")[0]) / 1024, delta=0.5)

    def test_limits_belong_to_one_machine(self):
        with mock.patch.dict(os.environ, {"AGENT_MACHINE": "a298"}):
            os.environ.pop("MACHINE_LIMITS", None)
            self.assertEqual(limits.limits(), ALLOWED)
        with mock.patch.dict(os.environ, {"AGENT_MACHINE": "another-mac"}):
            os.environ.pop("MACHINE_LIMITS", None)
            self.assertEqual(limits.limits(), {})

    def test_a_job_waits_for_room_and_then_starts(self):
        with mock.patch.object(heavy, "LOOK_AGAIN_SECONDS", 0.01), mock.patch("sys.stderr"), \
                mock.patch.object(limits, "shortage", side_effect=["little disk", "little disk", None]) as asked:
            with tempfile.TemporaryDirectory() as folder, mock.patch.object(heavy, "LOCK", Path(folder, "lock")), Path(folder, "lock").open("a+") as handle:
                place = mock.Mock(position=lambda: (1, 1))
                self.assertIsNone(heavy.wait_for_turn(handle, place, time.monotonic() + 5))
            self.assertEqual(asked.call_count, 3)

    def test_a_job_gives_up_with_a_message_and_does_not_run(self):
        with tempfile.TemporaryDirectory() as folder:
            mark = Path(folder, "ran")
            def start(allowed):
                env = {**os.environ, "HEAVY_LOCK": f"{folder}/lock", "HEAVY_WAIT": "1", "MACHINE_LIMITS": json.dumps(allowed)}
                env.pop("HEAVY_HELD", None)
                return subprocess.run([sys.executable, "-B", ROOT / "meta/heavy", "touch", mark], env=env, capture_output=True, text=True)
            full = start({"disk_free_gb": 10 ** 9})
            self.assertEqual((full.returncode, mark.exists()), (75, False))
            self.assertIn("not started yet, this machine is too full. disk: ", full.stderr)
            self.assertIn("NOT STARTED after 1 s. This is no failed build or test: the job never ran", full.stderr)
            self.assertIn("1000000000 needed", full.stderr)
            self.assertEqual((start({"disk_free_gb": 0}).returncode, mark.exists()), (0, True))


class Message(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sent, lock = [], mock.patch.object(heavy, "LOCK", Path(folder.name, "lock"))
        lock.start()
        self.addCleanup(lock.stop)

    def look(self, *seconds, session="PC guy"):
        for second in seconds:
            heavy.note_shortage(session, "disk: 9.9 GB free", lambda: 1e9 + second, lambda command, **_: self.sent.append(command))
        return len(self.sent)

    def test_one_message_after_five_minutes_and_again_after_thirty(self):
        self.assertEqual(self.look(*range(0, 300, 5)), 0)
        self.assertEqual(self.look(300, 305), 1)
        self.assertEqual(self.look(*range(310, 2100, 5)), 1)
        self.assertEqual(self.look(2100), 2)
        self.assertEqual(self.sent[0][-2], "PC guy")
        self.assertIn("5 minutes, because this Mac is too full: disk: 9.9 GB free", self.sent[0][-1])

    def test_time_goes_on_when_the_next_job_waits(self):
        self.look(*range(0, 200, 5))
        self.assertEqual(self.look(*range(230, 301, 5)), 1)

    def test_an_old_shortage_does_not_count(self):
        self.look(0, 5)
        self.assertEqual(self.look(4000, 4005), 0)

    def test_nobody_named_means_no_message(self):
        self.assertEqual(self.look(*range(0, 600, 5), session=None), 0)


class Browsers(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        for name, value in (("STATE", self.folder / "state.json"), ("THREADS", self.folder / "none.sqlite")):
            patch = mock.patch.object(gate, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.open = {}
        patch = mock.patch.object(gate, "running", lambda _: dict(self.open))
        patch.start()
        self.addCleanup(patch.stop)

    def file(self, name, text):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def events(self, command):
        with mock.patch.dict(os.environ):
            os.environ.pop("AGENT_BROWSER_SESSION", None)
            reader = gate.Reader()
        reader.read(command, str(self.folder))
        return reader.events

    def check(self, command, me="me"):
        return gate.check(command, str(self.folder), me, 2)

    def two_open(self):
        self.open = {"session a": Browser("a", "me", 60), "session b": Browser("b", "other", 600)}

    def test_a_third_session_is_refused_and_names_the_two(self):
        self.two_open()
        reason = self.check("agent-browser --session c open http://localhost:1")
        self.assertIn("at most 2", reason)
        self.assertIn("`a` of", reason)
        self.assertIn("`b` of a session without a name, open for 10 min", reason)
        self.open.pop("session b")
        self.assertIsNone(self.check("agent-browser --session c open http://localhost:1"))

    def test_open_sessions_keep_working(self):
        self.two_open()
        for command in ("agent-browser --session a click @e1", "AGENT_BROWSER_SESSION=b agent-browser snapshot", "agent-browser session list",
                        "export AGENT_BROWSER_SESSION=a; agent-browser reload", "S=a; agent-browser --session \"$S\" open http://x", "agent-browser skills get core",
                        "agent-browser --session=a screenshot x.png", "agent-browser --session \"$UNKNOWN\" click @e1", "agent-browser --cdp 9222 open http://x",
                        "agent-browser --session a close; agent-browser --session c open http://x", "S=${SESSION_NAME:-a}; agent-browser --session $S open http://x",
                        "source env-that-is-gone.sh; agent-browser reload", "agent-browser --version", "grep -rn agent-browser docs"):
            self.assertIsNone(self.check(command), command)
        self.assertIsNotNone(self.check("agent-browser --session \"$UNKNOWN\" open http://x", "stranger"))
        self.assertIsNotNone(self.check("agent-browser open http://x"))

    def test_many_starts_at_the_same_moment(self):
        answers = [self.check(f"agent-browser --session s{number} open http://x", f"helper {number}") for number in range(10)]
        self.assertEqual([answer is None for answer in answers], [True, True] + [False] * 8)
        self.assertIsNotNone(self.check("for s in a b c; do agent-browser --session $s open http://x; done"))

    def test_a_start_that_never_came_is_forgotten(self):
        for number in range(2):
            self.assertIsNone(self.check(f"agent-browser --session s{number} open http://x"))
        self.assertIsNotNone(self.check("agent-browser --session s2 open http://x"))
        with mock.patch.object(gate.time, "time", return_value=time.time() + gate.STARTING_SECONDS + 1):
            self.assertIsNone(self.check("agent-browser --session s2 open http://x"))

    def test_one_agent_may_run_short_scripts_one_after_another(self):
        self.file("shot.mjs", "import { chromium } from 'playwright';\nconst b = await chromium.launch();\n")
        self.open = {"session b": Browser("b", "other", 600)}
        for _ in range(4):
            self.assertIsNone(self.check("node shot.mjs"))
        self.assertIsNotNone(self.check("node shot.mjs", "third"))

    def test_browsers_started_by_programs_are_seen(self):
        self.file("direct.mjs", "import { chromium } from 'playwright';\nconst b = await chromium.launch({ headless: true });\n")
        self.file("sync.mjs", "import { start } from './lib/browser';\nawait start();\n")
        self.file("lib/browser.mjs", "import pw from \"playwright-core\";\nexport const start = () => pw.chromium.launch();\n")
        self.file("shot.py", "from playwright.sync_api import sync_playwright\nwith sync_playwright() as p:\n    p.chromium.launch()\n")
        self.file("drive.js", "execFileSync('agent-browser', ['--session', id, 'open', url]);\n")
        self.file("run.sh", "#!/bin/bash\ncd .\nnode sync.mjs user10x 1 1\n")
        self.file("package.json", json.dumps({"scripts": {"e2e": "playwright test", "dev": "vite"}}))
        for command in ("node direct.mjs", "node sync.mjs user10x 1 1", "bun direct.mjs", "bun run direct.mjs", "python3 shot.py", "bash run.sh", "npm run e2e",
                        "npx playwright test a.spec.ts", "pnpm exec playwright test", "~/.awesome-agent/meta/heavy npx playwright test", "npx -y playwright@1.50.0 test",
                        "playwright-cli open http://x", "node drive.js", "cd . && node sync.mjs", "NODE_ENV=test node --import tsx direct.mjs",
                        "node - <<'E'\nconst { chromium } = require('playwright');\nchromium.launch();\nE",
                        "cat > new.mjs <<'E'\nimport { chromium } from 'playwright';\nawait chromium.launch();\nE\nnode new.mjs",
                        "js() { timeout 8 agent-browser eval \"$1\"; }; [ \"$(js \"a\"b'c)\" = x ]",
                        "node -e \"require('playwright').chromium.launch()\"", "timeout 60 node direct.mjs"):
            self.assertTrue(self.events(command), command)

    def test_other_commands_are_not_browsers(self):
        self.file("plain.mjs", "import { spawn } from 'node:child_process';\napp.launch();\n")
        self.file("types.ts", "import type { Page } from 'playwright';\n")
        self.file("loop.mjs", "import './loop.mjs';\n")
        self.file("package.json", json.dumps({"scripts": {"dev": "vite", "again": "npm run again"}}))
        for command in ("node plain.mjs", "bun types.ts", "node loop.mjs", "npm run dev", "npm run again", "npx playwright install chromium", "npx playwright test --list",
                        "npm install playwright", "grep -rn 'playwright test' src", "git commit -m 'agent-browser open'", "cat direct.mjs", "python3 missing.py",
                        "python3 - <<'E'\ns = open('a.mjs').read().replace(\"from 'playwright'\", '')  # chromium.launch()\nE",
                        "echo 'npx playwright test' > notes.md", "node 'unclosed"):
            self.assertEqual(self.events(command), [], command)

    def test_the_name_alone_starts_nothing(self):
        for text in ('found(process(30, 1, "agent-browser-darwin-arm64", path="/x/agent-browser/bin/agent-browser-darwin-arm64"))\nsubprocess.run(["ps"])\n',
                     'BROWSERS = ("Google Chrome for Testing", "agent-browser", ".cache/puppeteer")\nsubprocess.run(["ps"])\n',
                     'DAEMON = "agent-browser"\nname.startswith(DAEMON)\nsubprocess.run(["ps"])\n', 'assert check("agent-browser --session a open http://x")\n',
                     "subprocess.run(['agent-browser', '--session', name, 'close'], capture_output=True)\n",
                     'print("use agent-browser for this")\n', 'HINT = re.compile(r"agent-browser\\b")\n'):
            self.file("names.py", text)
            self.assertEqual(self.events("python3 names.py"), [], text)
        for path in ("tests/test_memory_guard.py", "services/memory-guard/jobs.py", "shared/hooks/browser_limit.py", "shared/hooks/browser_windows.py"):
            self.assertEqual(self.events(f"python3 {ROOT / path}"), [], path)

    def test_every_way_to_start_agent_browser(self):
        package = "/x/lib/node_modules/agent-browser/bin"
        for program in ("agent-browser", f"{package}/agent-browser", "npx agent-browser@0.45.1", "npx -y agent-browser@latest", "bunx agent-browser", "pnpm dlx agent-browser",
                        f"{package}/agent-browser-darwin-arm64", "agent-browser-linux-x64", f"node {package}/agent-browser.js", "timeout 20 agent-browser"):
            self.assertEqual(self.events(f"{program} --session a open http://x"), [("open", "a")], program)
            self.file("start.sh", f"#!/bin/bash\n{program} --session a open http://x\n")
            self.assertEqual(self.events("bash start.sh"), [("open", "a")], program)
        self.assertEqual(self.events(f"{package}/agent-browser-darwin-arm64 --version"), [])

    def test_every_way_to_start_it_from_a_script(self):
        for name, text in (("a.mjs", "execFileSync('agent-browser', ['--session', id, 'open', url]);"), ("a.mjs", "spawn('/opt/x/bin/agent-browser', args)"),
                           ("a.mjs", "execSync(`agent-browser --session ${id} open ${url}`)"), ("a.mjs", "exec(\"cd app && agent-browser open http://x\")"),
                           ("a.mjs", "await $`agent-browser open ${url}`"), ("a.mjs", "spawn('npx', ['-y', 'agent-browser@latest', 'open', url])"),
                           ("a.mjs", "const AB = process.env.AB || '/opt/x/agent-browser';\nexecFile(AB, ['open', url])"),
                           ("a.py", "subprocess.run(['agent-browser', 'open', url])"), ("a.py", "subprocess.run(f\"agent-browser --session {s} open {u}\", shell=True)"),
                           ("a.py", "os.system('agent-browser open http://x')"), ("a.py", "AB = \"agent-browser\"\nsubprocess.Popen([AB, 'open', url])"),
                           ("a.py", "command = [\"/x/bin/agent-browser-darwin-arm64\", \"open\", url]\nsubprocess.run(command)")):
            self.file(name, text)
            self.assertEqual(self.events(f"{'python3' if name.endswith('py') else 'node'} {name}"), [("open", None)], text)
        self.assertEqual(self.events("python3 - <<'E'\nimport subprocess\nsubprocess.run(['agent-browser', 'open', 'http://x'])\nE"), [("open", None)])

    def test_payloads_of_the_three_agents(self):
        env = {**os.environ, "MACHINE_LIMITS": '{"browser_sessions": 0.5}', "BROWSER_LIMIT_STATE": str(self.folder / "other.json"), "T3CODE_THREAD_ID": "t"}
        Path(env["BROWSER_LIMIT_STATE"]).write_text(json.dumps({"session x": ["t", time.time()]}))
        def answer(payload, env=env):
            done = subprocess.run([sys.executable, "-B", ROOT / "shared/hooks/browser_limit.py"], input=json.dumps(payload), env=env, capture_output=True, text=True)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            return json.loads(done.stdout) if done.stdout else None
        command = "agent-browser --session new open http://x"
        claude = answer({"session_id": "s", "cwd": "/", "tool_input": {"command": command}})
        self.assertEqual(claude["hookSpecificOutput"]["permissionDecision"], "deny")
        antigravity = answer({"cwd": "/", "toolCall": {"name": "run_command", "args": {"CommandLine": command, "Cwd": "/"}}})
        self.assertEqual(antigravity["decision"], "deny")
        self.assertIsNone(answer({"tool_input": {"command": "ls"}}))
        self.assertIsNone(answer({"tool_input": {"command": command}}, {**env, "MACHINE_LIMITS": "{}"}))


class Processes(unittest.TestCase):
    def test_what_counts_as_one_session(self):
        daemon = "/opt/lib/node_modules/agent-browser/bin/agent-browser-darwin-arm64"
        processes = {1: Process(0, 9, "/sbin/launchd"), 10: Process(1, 300, daemon), 11: Process(10, 300, CHROME), 12: Process(11, 300, CHROME + " Helper"),
                     13: Process(1, 300, "/x/Google Chrome for Testing.app/chrome_crashpad_handler"), 20: Process(1, 50, "claude"), 21: Process(20, 40, "/bin/zsh"),
                     22: Process(21, 40, "node"), 23: Process(22, 39, SHELL), 24: Process(22, 39, SHELL), 25: Process(23, 38, SHELL),
                     30: Process(1, 99, "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"), 31: Process(30, 99, "/Applications/Google Chrome.app/x/Google Chrome Helper"),
                     40: Process(1, 70, SHELL)}
        details = {10: {"AGENT_BROWSER_SESSION": "shop", "T3CODE_THREAD_ID": "a"}, 22: {"T3CODE_THREAD_ID": "b"}}
        found = gate.running(processes, lambda pid: details.get(pid, {}))
        self.assertEqual(found, {"session shop": Browser("shop", "a", 300), "run 22": Browser("node (pid 22)", "b", 40), "run 40": Browser("browser (pid 40)", None, 70)})

    def test_age(self):
        self.assertEqual([gate.age(text) for text in ("00:07", "02:43", "01:00:00", "2-01:00:00")], [7, 163, 3600, 176400])


if __name__ == "__main__":
    unittest.main()
