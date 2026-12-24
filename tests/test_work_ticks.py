import contextlib
from datetime import datetime
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("work_ticks", ROOT / "meta/work_ticks.py")
GATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(GATE)
FIXTURE_POLICY = {
    "environment_id": "fixture-environment",
    "project_id": "fixture-project",
    "timezone": "Asia/Tokyo",
    "clocked_off": "~/fixture/clocked_off",
    "tasks": {
        "scheduled-task:fixture-conductor": {"name": "Conductor", "start": "09:00", "end": "19:30", "end_inclusive": True},
        "scheduled-task:fixture-operations": {"name": "Operations", "start": "09:00", "end": "20:00", "end_inclusive": False},
    },
    "calendar_sha256": "be1ec0a783b91604aafdf34399df4617698e36a748df4718980b9cf0fbe82504",
}


class WorkTicksTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.marker = Path(self.temp.name) / "clocked_off"
        self.policy = json.loads(GATE.POLICY.read_text()) if GATE.POLICY.exists() else FIXTURE_POLICY
        self.calendar = json.loads(GATE.CALENDAR.read_text())
        self.conductor, self.operations = self.policy["tasks"]

    def check(self, at="2026-12-17T12:00:00+09:00", task=None, **overrides):
        args = dict(policy=self.policy, calendar=self.calendar, task_id=task or self.operations,
                    project_id=self.policy["project_id"], environment_id=self.policy["environment_id"],
                    now=datetime.fromisoformat(at), marker=self.marker)
        args.update(overrides)
        return GATE.check(**args)

    def test_work_hour_boundaries(self):
        for task, times in [(self.operations, [("08:59", False), ("09:00", True), ("19:59", True), ("20:00", False)]),
                            (self.conductor, [("08:59", False), ("09:00", True), ("19:30", True), ("19:31", False)])]:
            for time, allowed in times:
                with self.subTest(task=task, time=time):
                    self.assertEqual(self.check(f"2026-12-17T{time}:00+09:00", task)["allow"], allowed)
        self.assertTrue(self.check("2026-12-17T00:00:00+00:00")["allow"])
        self.assertFalse(self.check("2026-12-17T11:00:00+00:00")["allow"])

    def test_holidays_and_weekends(self):
        for days in self.calendar["years"].values():
            for day in days:
                for task in self.policy["tasks"]:
                    with self.subTest(day=day, task=task):
                        self.assertFalse(self.check(day + "T12:00:00+09:00", task)["allow"])
        for day in ["2026-12-19", "2026-12-20", "2027-01-02", "2027-01-03"]:
            self.assertFalse(self.check(day + "T12:00:00+09:00")["allow"])
        self.assertIn("2026-09-22", self.calendar["years"]["2026"])
        self.assertIn("2027-03-22", self.calendar["years"]["2027"])

    def test_marker_and_recovery(self):
        self.marker.touch()
        self.assertEqual(self.check()["reason"], "clocked off")
        self.marker.unlink()
        self.assertTrue(self.check()["allow"])
        self.marker.symlink_to(Path(self.temp.name) / "absent")
        self.assertFalse(self.check()["allow"])

    def test_scope_rejects_former_personal_targets(self):
        former = ["dfa77f3d-04d7-4fc0-9087-38e2af8d92bb", "a847df82-10a7-462c-80a2-b9c28bf99922",
                  "f1b9271a-1608-4014-b845-d6c40253ff20", "c9fe3fc9-2872-4e6e-b189-341782ead7aa",
                  "198ed5d8-db6d-4973-b004-e2d63ed611e6", "d8050328-5579-43a1-87ac-74e81a0fa3ae",
                  "9c6c5932-1feb-4e4f-87bb-deeed7b69fb5", "9e4c909e-8720-4083-b25b-86b81c16abe0",
                  "bd23d3ce-93d4-462b-b1e9-90afde34ec79", "52182635-ae41-4653-8098-ef5f56169e67",
                  "b0a0103b-434b-4dbf-b460-9b85df4cb340", "d9b9dba8-1be6-4c51-80f3-3dc31450527b",
                  "18c4aa39-f89d-402e-9dcb-7284ad5f0adf",
                  "command:mcp:98935bfc-b2b1-4c09-97fe-598deba5694a:schedule-task:hourly-t3-conversation-organization-20261120"]
        for task in former:
            with self.subTest(task=task), self.assertRaises(ValueError):
                self.check(task="scheduled-task:" + task)
        for key in ["project_id", "environment_id"]:
            with self.subTest(scope=key), self.assertRaises(ValueError):
                self.check(**{key: "other"})

    def test_uncovered_or_incomplete_calendar(self):
        with self.assertRaises(ValueError):
            self.check("2028-01-04T12:00:00+09:00")
        self.calendar["years"]["2026"].pop("2026-09-22")
        with self.assertRaises(ValueError):
            self.check()

    def test_changed_holiday_with_same_count(self):
        days = self.calendar["years"]["2026"]
        days["2026-09-24"] = days.pop("2026-09-22")
        with self.assertRaisesRegex(ValueError, "integrity mismatch"):
            self.check("2026-09-22T12:00:00+09:00")

    def test_cli_calendar_failure_and_recovery(self):
        path = Path(self.temp.name) / "calendar.json"
        policy = Path(self.temp.name) / "policy.json"
        policy.write_text(json.dumps({**self.policy, "clocked_off": str(self.marker)}))
        args = ["--task-id", self.operations, "--project-id", self.policy["project_id"],
                "--environment-id", self.policy["environment_id"]]
        for contents, expected in [(None, 2), ("broken", 2), (json.dumps(self.calendar), 0)]:
            if contents is not None:
                path.write_text(contents)
            stream = io.StringIO()
            with patch.object(GATE, "CALENDAR", path), patch.object(GATE, "POLICY", policy), \
                    patch.object(GATE, "datetime") as clock:
                clock.now.return_value = datetime.fromisoformat("2026-12-17T12:00:00+09:00")
                with contextlib.redirect_stdout(stream):
                    status = GATE.main(args)
            self.assertEqual(status, expected)
            self.assertEqual(json.loads(stream.getvalue())["allow"], expected == 0)

    def test_gate_exit_code_wakes_only_in_work_hours_or_on_a_defect(self):
        path, policy = Path(self.temp.name) / "calendar.json", Path(self.temp.name) / "policy.json"
        policy.write_text(json.dumps({**self.policy, "clocked_off": str(self.marker)}))
        good = json.dumps(self.calendar)
        for at, contents, name, expected in [("2026-12-17T12:00", good, "Conductor", 0), ("2026-12-17T19:45", good, "Conductor", 1),
                                             ("2026-12-17T19:45", good, "Operations", 0), ("2026-12-19T12:00", good, "Conductor", 1),
                                             ("2026-12-19T12:00", "broken", "Conductor", 0), ("2026-12-19T12:00", good, "Unknown", 0)]:
            path.write_text(contents)
            with self.subTest(at=at, name=name, contents=contents[:6]), patch.object(GATE, "CALENDAR", path), \
                    patch.object(GATE, "POLICY", policy), patch.object(GATE, "datetime") as clock, \
                    contextlib.redirect_stdout(io.StringIO()):
                clock.now.return_value = datetime.fromisoformat(at + ":00+09:00")
                self.assertEqual(GATE.main(["--gate", name]), expected)


if __name__ == "__main__":
    unittest.main()
