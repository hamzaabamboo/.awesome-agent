#!/usr/bin/env python3
"""The order of the build queue, with short made-up jobs."""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "shared/guards"))
import line


class Order(unittest.TestCase):
    def ranked(self, *tickets, listed=(), now=10_000):
        return [thread for thread, _ in sorted(tickets, key=lambda item: line.rank({"thread": item[0], "since": item[1]}, list(listed), now))]

    def test_without_a_list_the_first_to_come_goes_first(self):
        self.assertEqual(self.ranked(("b", 9_002), ("a", 9_001)), ["a", "b"])

    def test_listed_sessions_go_first_in_the_order_of_the_list(self):
        self.assertEqual(self.ranked(("x", 9_001), ("two", 9_002), ("one", 9_003), listed=("one", "two")), ["one", "two", "x"])

    def test_after_thirty_minutes_a_job_goes_right_behind_the_list(self):
        self.assertEqual(self.ranked(("new", 9_990), ("old", 8_200), ("one", 9_999), listed=("one",)), ["one", "old", "new"])
        self.assertEqual(self.ranked(("new", 8_300), ("old", 8_201), ("one", 9_999), listed=("one",)), ["one", "old", "new"])

    def test_an_unusable_list_changes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "first.json")
            self.assertEqual(line.first_threads(file), [])
            for text in ("", "{", '{"a": 1}', "7"):
                file.write_text(text)
                self.assertEqual(line.first_threads(file), [])
            file.write_text('["a", 3, null, "b"]')
            self.assertEqual(line.first_threads(file), ["a", "b"])


class Jobs(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box, self.jobs = Path(box.name), []
        self.addCleanup(lambda: [(job.kill(), job.wait()) for job in self.jobs if job.poll() is None])

    def start(self, thread, script, limits="{}", **more):
        env = {**os.environ, "HEAVY_LOCK": str(self.box / "heavy.lock"), "T3CODE_THREAD_ID": thread, "MACHINE_LIMITS": limits, **more}
        env.pop("HEAVY_HELD", None)
        with (self.box / f"{thread}.err").open("w") as errors:
            job = subprocess.Popen([ROOT / "meta/heavy", "bash", "-c", script], env=env, stderr=errors, stdin=subprocess.DEVNULL)
        self.jobs.append(job)
        return job

    def until(self, ready, seconds=15):
        end = time.monotonic() + seconds
        while not ready():
            self.assertLess(time.monotonic(), end, "waited too long")
            time.sleep(0.02)

    def note(self, thread):
        return f"echo {thread} >> '{self.box}/order'"

    def order(self):
        file = self.box / "order"
        return file.read_text().split() if file.exists() else []

    def said(self, thread):
        return (self.box / f"{thread}.err").read_text()

    def line_of(self, *threads):
        """A running job, and the others waiting behind it in this order."""
        self.start("running", f"{self.note('running')}; until [ -e '{self.box}/go' ]; do sleep 0.02; done; {self.note('done')}")
        self.until(lambda: self.order() == ["running"])
        for thread in threads:
            self.start(thread, self.note(thread))
            self.until(lambda: "place" in self.said(thread))

    def finish(self):
        (self.box / "go").touch()
        self.assertEqual([job.wait(30) for job in self.jobs], [0] * len(self.jobs))

    def test_as_today_without_a_list(self):
        self.line_of("a", "b", "c")
        self.finish()
        self.assertEqual(self.order(), ["running", "done", "a", "b", "c"])
        self.assertIn("place 2 of 2 in line, waiting for bash", self.said("b"))

    def test_the_list_decides_and_never_stops_a_running_job(self):
        (self.box / "heavy-first.json").write_text(json.dumps(["one", "two", "nobody"]))
        self.line_of("x", "two", "one")
        self.assertIn("place 1 of 3 in line", self.said("one"))
        self.finish()
        self.assertEqual(self.order(), ["running", "done", "one", "two", "x"])

    def test_a_list_written_later_counts_at_once(self):
        self.line_of("x", "late")
        (self.box / "heavy-first.json").write_text(json.dumps(["late"]))
        self.finish()
        self.assertEqual(self.order(), ["running", "done", "late", "x"])

    def test_a_killed_job_leaves_the_line(self):
        self.line_of("dead", "next")
        self.jobs[1].send_signal(signal.SIGKILL)
        self.jobs.pop(1).wait()
        self.finish()
        self.assertEqual(self.order(), ["running", "done", "next"])
        self.assertEqual(list((self.box / "heavy-line").iterdir()), [])

    def test_a_listed_job_passes_one_that_waits_for_room(self):
        (self.box / "heavy-first.json").write_text(json.dumps(["one"]))
        blocked = self.start("blocked", self.note("blocked"), limits='{"disk_free_gb": 1000000000}')
        self.until(lambda: "too full" in self.said("blocked"))
        self.assertEqual(self.start("one", self.note("one")).wait(20), 0)
        self.assertEqual((self.order(), blocked.poll()), (["one"], None))

    def test_never_two_at_a_time(self):
        for number in range(6):
            self.start(f"job{number}", f"mkdir '{self.box}/busy' || {self.note('OVERLAP')}; sleep 0.1; rmdir '{self.box}/busy'; {self.note('ok')}")
        self.assertEqual([job.wait(60) for job in self.jobs], [0] * 6)
        self.assertEqual(self.order(), ["ok"] * 6)


if __name__ == "__main__":
    unittest.main()
