import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/memory-guard"))
import guard
import jobs
from processes import Process, Reader, disk_free, swap_used

LIMITS = guard.Limits()
BROWSER = "/Users/x/.agent-browser/browsers/chrome-1/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"


def process(pid, parent, name, size=0.1, path="", args=(), group=0, **marks):
    return Process(pid, parent, group, (pid, 0), name, size, path, args, marks)


def found(*processes, **options):
    return jobs.find_jobs({item.pid: item for item in processes}, **options)


T3 = process(10, 1, "T3 Code (Nightly)", 1, "/Applications/T3 Code (Nightly).app/Contents/MacOS/T3 Code (Nightly)")
CLAUDE = process(20, 10, "claude", 9, "/Users/x/.local/share/claude/versions/2.1.0", ("claude",))


class Judge(unittest.TestCase):
    def verdict(self, *samples):
        return guard.judge(samples, LIMITS)[0]

    def test_december_26(self):
        self.assertEqual(self.verdict((0, 5.3, 10.8), (30, 9.0, 7.0)), "close")
        self.assertEqual(self.verdict((0, 5.3, 10.8), (40, 9.6, 6.0)), "end")

    def test_a_lot_of_swap_alone_is_normal(self):
        self.assertIsNone(self.verdict((0, 11.0, 8.0), (40, 11.2, 7.8)))
        self.assertIsNone(self.verdict((0, 2.0, 20.0), (40, 6.0, 16.0)))

    def test_full_disk_counts_only_while_it_gets_worse(self):
        self.assertNotEqual(self.verdict((0, 9.0, 1.5), (40, 9.0, 1.5)), "end")
        self.assertEqual(self.verdict((0, 9.0, 1.9), (40, 9.3, 1.6)), "end")

    def test_a_disk_that_fills_without_swap_is_only_about_huge_jobs(self):
        self.assertEqual(self.verdict((0, 1.9, 12.0), (40, 1.9, 6.5)), "end huge")
        self.assertIsNone(self.verdict((0, 1.9, 16.0), (40, 1.9, 12.0)))
        self.assertIsNone(self.verdict((0, 0.5, 1.5), (40, 0.5, 1.0)))

    def test_growth_before_the_window_does_not_count(self):
        self.assertIsNone(self.verdict((0, 1.0, 12.0), (50, 6.0, 7.0), (90, 6.1, 6.9)))


class Jobs(unittest.TestCase):
    def test_a_browser_counts_with_all_its_processes(self):
        result = found(process(30, 1, "agent-browser-darwin-arm64", path="/x/agent-browser/bin/agent-browser-darwin-arm64", thread="t", browser="shop"),
                       process(31, 30, "Google Chrome for Testing", 0.5, BROWSER), *[process(40 + n, 31, "Google Chrome for Testing Helper", 1, BROWSER) for n in range(5)])
        self.assertEqual([(round(job.size, 1), len(job.members), job.label, job.marks["thread"]) for job in result], [(5.6, 7, "test browser shop", "t")])

    def test_a_job_reaches_up_to_the_session_that_started_it(self):
        result = found(T3, CLAUDE, process(30, 20, "zsh", args=("/bin/zsh", "-c", "uv run x")), process(31, 30, "uv"), process(32, 31, "python3.12", 24))
        self.assertEqual([sorted(member.pid for member in job.members) for job in result], [[30, 31, 32]])

    def test_a_session_inside_a_job_is_kept(self):
        inner = process(32, 31, "claude", 5, args=("claude", "-p"))
        result = found(T3, CLAUDE, process(30, 20, "zsh", args=("zsh", "-c", "x")), process(31, 30, "node", 2), inner, process(33, 32, "node", 1))
        self.assertEqual([[member.pid for member in job.members] for job in result], [[30, 31], [33]])

    def test_apps_sessions_services_and_databases_are_never_a_job(self):
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        self.assertEqual(found(
            T3, CLAUDE, process(30, 1, "codex", 8, args=("codex", "app-server")), process(31, 1, "Google Chrome", 9, chrome),
            process(32, 31, "Google Chrome Helper", 9, chrome), process(33, 1, "Slack", 5, "/Applications/Slack.app/Contents/MacOS/Slack"),
            process(34, 1, "com.apple.Virtualization.VirtualMachine", 5, "/System/Library/Frameworks/Virtualization.framework/x"),
            process(35, 20, "postgres", 3, "/x/bin/postgres", thread="t"), process(36, 1, "python3", 3, args=("python3", "/x/.awesome-agent/services/recall/server.py"), thread="t"),
            process(37, 1, "java", 6, "/Users/x/minecraft/java"), process(38, 33, "node", 4, "/x/node")), [])

    def test_apps_count_only_without_a_window(self):
        apps = "/Applications/{0}.app/Contents/MacOS/{0}"
        cases = [("Blender", ("-b", "x.blend"), 1), ("Blender", ("x.blend",), 0), ("gimp-3.2", ("-i", "-b", "x"), 1), ("gimp-3.2", ("-b", "x"), 0),
                 ("soffice", ("--headless", "x"), 1), ("Google Chrome", ("--headless=new",), 1), ("Google Chrome", ("--remote-debugging-port=9222",), 0)]
        for name, args, count in cases:
            with self.subTest(name=name, args=args):
                self.assertEqual(len(found(T3, CLAUDE, process(30, 20, name, 6, apps.format(name), (name, *args)))), count)

    def test_left_over_processes_count_together_when_a_session_started_them(self):
        result = found(*[process(30 + n, 1, "worker", 0.5, group=30, thread="t") for n in range(4)], process(50, 1, "worker", 9, group=50))
        self.assertEqual([(job.size, len(job.members)) for job in result], [(2.0, 4)])

    def test_typed_in_a_terminal_only_tools_count_and_the_shell_stays(self):
        shell = process(30, 10, "fish", args=("-fish",))
        result = found(T3, shell, process(31, 30, "bun", 4, args=("bun", "dev")), process(32, 30, "vim", 6))
        self.assertEqual([[member.pid for member in job.members] for job in result], [[31]])
        self.assertLess(result[0].weight, 1)

    def test_a_tool_that_t3_starts_itself_counts(self):
        result = found(T3, process(30, 10, "git", 74, "/opt/homebrew/bin/git", ("git", "add", "-A")))
        self.assertEqual([(job.label, job.size) for job in result], [("git", 74)])

    def test_an_install_goes_after_a_test_run_of_similar_size(self):
        result = found(T3, CLAUDE, process(30, 20, "bun", 3, args=("bun", "install")), process(31, 20, "node", 2, args=("node", "a/run.test.mjs")))
        self.assertEqual([job.label for job in result], ["node run.test.mjs", "bun"])

    def test_video_decoders_count_together(self):
        path = "/System/Library/x/VTDecoderXPCService"
        self.assertEqual(found(*[process(30 + n, 1, "VTDecoderXPCService", 6, path) for n in range(5)])[0].size, 30)

    def test_a_label_never_shows_other_arguments(self):
        job = found(T3, CLAUDE, process(30, 20, "node", 2, args=("node", "--key=abc.def", "https://x/?token=se.cret", "a/b/run.mjs")))[0]
        self.assertEqual(job.label, "node run.mjs")


class Ending(unittest.TestCase):
    def start(self, code):
        child = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, env={**os.environ, "T3CODE_THREAD_ID": "memory-guard-unit-test"})
        self.addCleanup(child.stdout.close)
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        child.stdout.readline()
        return child

    def test_ends_a_job_that_ignores_the_polite_signal(self):
        child = self.start("import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print('up', flush=True); time.sleep(60)")
        me = Reader().scan()[child.pid]
        self.assertEqual(me.marks["thread"], "memory-guard-unit-test")
        guard.end(jobs.Job("x", [me]), lambda: [], patience=0.3)
        self.assertEqual(child.wait(5), -signal.SIGKILL)

    def test_never_signals_a_process_that_took_over_the_number(self):
        child = self.start("import time; print('up', flush=True); time.sleep(60)")
        stale = Reader().scan()[child.pid]
        stale.started = (1, 1)
        self.assertEqual(guard.end(jobs.Job("x", [stale]), lambda: [], patience=0.1), [])
        time.sleep(0.2)
        self.assertIsNone(child.poll())

    def test_reads_the_real_machine(self):
        self.assertGreater(disk_free(), 0)
        self.assertGreaterEqual(swap_used(), 0)


class Acting(unittest.TestCase):
    def ends(self, samples, size):
        with tempfile.TemporaryDirectory() as folder:
            watch = guard.Guard(LIMITS, guard.Log(Path(folder)), tell=False, clock=lambda: samples[-1][0])
            watch.samples.extend(samples[:-1])
            job = jobs.Job("x", [process(30, 1, "magick", size)])
            with mock.patch.object(watch, "jobs", lambda: [job]), mock.patch.object(guard, "swap_used", lambda: samples[-1][1]), \
                    mock.patch.object(guard, "disk_free", lambda: samples[-1][2]), mock.patch.object(guard, "end", return_value=[]) as end:
                watch.step()
            return end.called

    def test_the_size_that_counts_depends_on_the_cause(self):
        swapping, writing = [(0, 5.3, 10.8), (40, 9.6, 6.0)], [(0, 1.9, 12.0), (40, 1.9, 6.5)]
        self.assertEqual([self.ends(swapping, 2), self.ends(writing, 2), self.ends(writing, 20)], [True, False, True])


class Telling(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.db = sqlite3.connect(self.folder / "t3.sqlite")
        self.addCleanup(self.db.close)
        self.db.execute("create table orchestration_v2_projection_threads (thread_id, title, archived_at, deleted_at, updated_at, payload_json)")
        for thread, title, settled in (("open", "Shop guy", None), ("done", "Old guy", "2026-12-25"), ("desk", "Receptionist", None)):
            self.db.execute("insert into orchestration_v2_projection_threads values (?, ?, null, null, '1', ?)", (thread, title, json.dumps({"settledAt": settled})))
        self.db.commit()

    def test_goes_to_the_owner_or_else_the_receptionist(self):
        self.assertEqual([guard.receiver(self.db, thread) for thread in ("open", "done", None, "gone")], ["open", "desk", "desk", "desk"])

    def test_the_message_names_the_job(self):
        facts = {"thread": "open", "label": "node sync.mjs", "size": 8.9, "folder": "/x", "reason": "r", "decoder": False}
        self.assertIn("ended a job of yours: node sync.mjs, 8.9 GB, in /x", guard.message(facts, True))


if __name__ == "__main__":
    unittest.main()
