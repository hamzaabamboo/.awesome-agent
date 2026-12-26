import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/keep-going"))
import keep_going as kg

NOON = datetime(2026, 12, 23, 12, 0, tzinfo=timezone(timedelta(hours=9)))
LIMIT = {"class": "usage_limit", "message": "limit", "resetAt": kg.stamp(NOON + timedelta(hours=1))}
DROP = {"class": "provider_error", "message": "API Error: Connection dropped (ECONNRESET)."}
QUOTA = "Individual quota reached. Please upgrade your subscription to increase your limits."
SCHEMA = """
create table orchestration_v2_projection_threads (thread_id, title, archived_at, deleted_at, updated_at, payload_json);
create table orchestration_v2_projection_runs (run_id, thread_id, ordinal, provider_instance_id, status, requested_at, completed_at, payload_json);
create table orchestration_v2_projection_turn_items (run_id, thread_id, ordinal, type, status, updated_at, payload_json);
create table orchestration_v2_projection_runtime_requests (thread_id, status);
create table scheduled_tasks (task_id, thread_id);
"""


def after(minutes):
    return NOON + timedelta(minutes=minutes)


class KeepGoing(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.state = {"enabled_at": kg.stamp(after(-600)), "threads": {}, "hosts": {}}
        self.sent, self.saved, self.online, self.taken = [], [], True, True
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.policy = Path(folder.name) / "policy.json"
        patch = mock.patch.object(kg.work_ticks, "POLICY", self.policy)
        patch.start()
        self.addCleanup(patch.stop)
        settings = Path(folder.name) / "settings.json"
        settings.write_text(json.dumps({"providerInstances": {"work_account": {"driver": "claudeAgent"}, "second": {"driver": "codex"}, "gemini": {"driver": "antigravity"}}}))
        patch = mock.patch.object(kg, "SETTINGS", settings)
        patch.start()
        self.addCleanup(patch.stop)
        self.session("Receptionist")

    def session(self, title, **payload):
        self.db.execute("insert into orchestration_v2_projection_threads values (?, ?, null, null, ?, ?)",
                        (title, title, kg.stamp(NOON), json.dumps({"providerInstanceId": "work_account", **payload})))

    def run_(self, thread, start, end, status="completed", items=("command_execution",), failure=None, by="agent", message="m", steer=(),
             text=None, account="work_account", **payload):
        ordinal = self.db.execute("select count(*) from orchestration_v2_projection_runs").fetchone()[0]
        run = f"{thread}:{ordinal}"
        ended = None if end is None else kg.stamp(after(end))
        body = {"userMessageId": message, "startedAt": kg.stamp(after(start)), **payload}
        self.db.execute("insert into orchestration_v2_projection_runs values (?, ?, ?, ?, ?, ?, ?, ?)",
                        (run, thread, ordinal, account, status, kg.stamp(after(start)), ended, json.dumps(body)))
        rows = [("user_message", "completed", {"createdBy": by, "messageId": message})] * (by is not None) + [(kind, "completed", {}) for kind in items]
        rows += [("user_message", "completed", {"createdBy": person, "messageId": "s"}) for person in steer]
        if text is not None:
            rows.append(("assistant_message", "completed", {"text": text}))
        if failure:
            rows.append(("error", "failed", {"failure": failure}))
        for number, (kind, state, content) in enumerate(rows):
            self.db.execute("insert into orchestration_v2_projection_turn_items values (?, ?, ?, ?, ?, ?, ?)",
                            (run, thread, number, kind, state, ended or kg.stamp(after(start)), json.dumps(content)))
        return run

    def stopped(self, thread="Shop guy", failure=LIMIT, **more):
        self.session(thread)
        return self.run_(thread, -10, 0, "failed", failure=failure, **more)

    def pass_(self, minutes):
        def deliver(thread, text):
            if self.taken is not False:
                self.sent.append((thread, text))
            return self.taken
        results = kg.run_pass(self.db, self.state, after(minutes), deliver, lambda state: self.saved.append(json.dumps(state)), lambda host: self.online)
        return [(stop["title"], action) for stop, action, _ in results]

    def test_limit_waits_for_the_reset_and_sends_once(self):
        self.stopped()
        self.assertEqual(self.pass_(59), [("Shop guy", "wait")])
        self.assertEqual(self.pass_(62), [("Shop guy", "send")])
        self.assertEqual(self.pass_(64), [("Shop guy", "wait")])
        self.assertEqual([thread for thread, _ in self.sent], ["Shop guy"])
        self.assertIn("not from the user", self.sent[0][1])

    def test_small_runs_after_the_stop_do_not_hide_it(self):
        self.stopped()
        self.run_("Shop guy", 1, 2, items=("compaction", "checkpoint"))
        self.run_("Shop guy", 3, 4, items=("notification", "system_notice", "checkpoint"))
        self.assertEqual(self.pass_(62), [("Shop guy", "send")])

    def test_connection_must_be_steady_for_ten_minutes(self):
        self.stopped(failure=DROP)
        for minute in (2, 4, 6, 8):
            self.assertEqual(self.pass_(minute), [("Shop guy", "wait")])
        self.online = False
        self.pass_(10)
        self.online = True
        for minute in (12, 14, 16, 18, 20):
            self.assertEqual(self.pass_(minute), [("Shop guy", "wait")])
        self.assertEqual(self.pass_(22), [("Shop guy", "send")])

    def test_every_account_has_an_address_to_test(self):
        self.assertEqual([kg.host_of(name) for name in ("work_account", "second", "antigravity", "unknown")],
                         ["api.anthropic.com", "chatgpt.com", "cloudcode-pa.googleapis.com", "api.anthropic.com"])
        self.online = False
        self.stopped(failure=DROP)
        for minute in range(2, 40, 2):
            self.assertEqual(self.pass_(minute), [("Shop guy", "wait")])

    def test_a_sleeping_mac_starts_the_ten_minutes_again(self):
        self.stopped(failure=DROP)
        self.pass_(2)
        self.assertEqual(self.pass_(60), [("Shop guy", "wait")])

    def test_sessions_left_alone(self):
        for title, payload in {"settled": {"settledOverride": "settled"}, "snoozed": {"snoozedUntil": kg.stamp(after(900))},
                               "worker": {"lineage": {"relationshipToParent": "subagent"}}, "waiting": {}, "archived": {}}.items():
            self.session(title, **payload)
            self.run_(title, -10, 0, "failed", failure=LIMIT)
        self.db.execute("insert into orchestration_v2_projection_runtime_requests values ('waiting', 'pending')")
        self.db.execute("update orchestration_v2_projection_threads set archived_at = 'x' where title = 'archived'")
        self.assertEqual(self.pass_(62), [])

    def test_a_person_or_t3_already_took_over(self):
        self.stopped("answered")
        self.run_("answered", 5, 6, by="user")
        self.stopped("busy")
        self.run_("busy", 5, None, "running")
        self.stopped("queued")
        self.run_("queued", 5, None, "queued", items=(), startedAt=None)
        self.stopped("stopped by hand")
        self.run_("stopped by hand", 5, 6, "interrupted")
        self.stopped("cancelled the queue")
        self.run_("cancelled the queue", 5, 6, "cancelled", items=(), startedAt=None)
        self.assertEqual(self.pass_(62), [])

    def test_a_held_queue_does_not_hide_the_stop(self):
        self.stopped()
        self.run_("Shop guy", 5, None, "queued", items=(), startedAt=None, queueHeld=True)
        self.assertEqual(self.pass_(62), [("Shop guy", "send")])

    def test_other_failures_are_not_touched(self):
        self.stopped("killed", {"class": "transport_error", "code": "process_exited_nonzero", "message": "code 143"})
        self.stopped("refused", {"class": "provider_error", "message": "flagged"})
        self.assertEqual(self.pass_(62), [])

    def test_second_failure_goes_to_the_user_once(self):
        self.stopped()
        self.pass_(62)
        again = {**LIMIT, "resetAt": kg.stamp(after(400))}
        self.run_("Shop guy", 63, 64, "failed", items=(), failure=again)
        self.assertEqual(self.pass_(66), [("Shop guy", "tell")])
        self.assertEqual(self.sent[-1][0], "Receptionist")
        self.assertIn("Shop guy", self.sent[-1][1])
        for minute in range(500, 600, 30):
            self.run_("Shop guy", minute, minute + 1, "failed", items=(), failure=DROP)
            self.assertEqual(self.pass_(minute + 20), [("Shop guy", "leave")])
        self.assertEqual([thread for thread, _ in self.sent], ["Shop guy", "Receptionist"])

    def test_a_new_stop_after_good_work_is_continued_again(self):
        self.stopped()
        self.pass_(62)
        self.run_("Shop guy", 63, 90)
        self.run_("Shop guy", 100, 110, "failed", failure={**LIMIT, "resetAt": kg.stamp(after(200))})
        self.assertEqual(self.pass_(202), [("Shop guy", "send")])

    def test_no_reset_time_goes_to_the_user(self):
        self.stopped(failure={"class": "usage_limit", "message": "limit"})
        self.assertEqual(self.pass_(5), [("Shop guy", "tell")])

    def test_a_message_that_started_nothing_goes_to_the_user(self):
        self.stopped()
        self.pass_(62)
        self.assertEqual(self.pass_(74), [("Shop guy", "tell")])

    def test_receptionist_that_stopped_is_not_the_messenger(self):
        self.session("Harness guy")
        self.run_("Receptionist", -10, 0, "failed", failure={"class": "usage_limit", "message": "limit"})
        self.pass_(5)
        self.assertEqual([thread for thread, _ in self.sent], ["Harness guy"])

    def test_undelivered_message_is_tried_again_and_state_is_saved_first(self):
        self.stopped()
        self.taken = False
        self.assertEqual(self.pass_(62), [("Shop guy", "wait")])
        self.assertIn("sent_for", self.saved[0])
        self.taken = True
        self.assertEqual(self.pass_(64), [("Shop guy", "send")])

    def test_two_sessions_per_pass(self):
        for name in ("a", "b", "c"):
            self.stopped(name)
        self.assertEqual([action for _, action in self.pass_(62)], ["send", "send", "wait"])
        self.assertEqual([action for _, action in self.pass_(64)], ["wait", "wait", "send"])

    def test_stops_before_it_was_turned_on(self):
        self.stopped()
        self.state["enabled_at"] = kg.stamp(after(1))
        self.assertEqual(self.pass_(62), [])

    def test_timers_rest_in_the_evening_and_continue_later(self):
        local = NOON.replace(hour=19, minute=30)
        stop = {"thread": "x", "timer": True}
        with mock.patch.object(kg, "datetime", wraps=datetime):
            for when, closed in ((NOON, False), (local.replace(hour=21), True), (NOON + timedelta(days=3), True)):
                fake = mock.Mock(wraps=when)
                fake.astimezone.return_value = when
                self.assertEqual(bool(kg.closed_hours(self.db, stop, fake)), closed)
        self.stopped(message="scheduled-task-message:t")
        with mock.patch.object(kg, "closed_hours", return_value="timers rest now"):
            self.assertEqual(self.pass_(62), [("Shop guy", "wait")])
        with mock.patch.object(kg, "closed_hours", return_value=None):
            self.assertEqual(self.pass_(62 + 62 * 60), [("Shop guy", "send")])

    def test_work_sessions_follow_their_policy(self):
        self.policy.write_text(json.dumps({"tasks": {"tick": {}}, "project_id": "p", "environment_id": "e", "clocked_off": "/none"}))
        self.db.execute("insert into scheduled_tasks values ('tick', 'Shop guy')")
        self.stopped()
        with mock.patch.object(kg.work_ticks, "check", return_value={"allow": False, "reason": "outside work hours"}):
            self.assertEqual(self.pass_(62), [("Shop guy", "wait")])
        with mock.patch.object(kg.work_ticks, "check", return_value={"allow": True, "reason": "working hours"}):
            self.assertEqual(self.pass_(64), [("Shop guy", "send")])
        self.policy.write_text("{")
        self.stopped("other")
        self.assertIn(("other", "wait"), self.pass_(66))

    def test_three_days_late_goes_to_the_user(self):
        self.stopped()
        self.assertEqual(self.pass_(62 + 73 * 60), [("Shop guy", "tell")])

    def test_a_limit_of_a_week_is_still_reported(self):
        self.stopped(failure={**LIMIT, "resetAt": kg.stamp(after(7 * 24 * 60))})
        self.assertEqual(self.pass_(10 * 24 * 60 + 5), [("Shop guy", "tell")])

    def test_unknown_delivery_is_never_sent_twice(self):
        self.stopped()
        self.taken = None
        for minute in range(62, 72, 2):
            self.pass_(minute)
        self.assertEqual([thread for thread, _ in self.sent], ["Shop guy"])
        for minute in range(74, 100, 2):
            self.pass_(minute)
        self.assertEqual([thread for thread, _ in self.sent], ["Shop guy", "Receptionist", "Receptionist"])

    def test_only_a_missing_server_counts_as_not_sent(self):
        for error, code, answer in (("No running T3 Code server uses /x.", 1, False), ("Could not reach the T3 Code server", 1, None),
                                    ("unexpected t3_thread_send result", 1, None), ("", 0, True)):
            with mock.patch.object(kg.subprocess, "run", return_value=mock.Mock(returncode=code, stderr=error)), mock.patch("sys.stderr"):
                self.assertIs(kg.send("x", "y"), answer)
        with mock.patch.object(kg.subprocess, "run", side_effect=kg.subprocess.TimeoutExpired("t3", 60)):
            self.assertIsNone(kg.send("x", "y"))
        with mock.patch.object(kg.subprocess, "run", side_effect=FileNotFoundError):
            self.assertIs(kg.send("x", "y"), False)

    def quota_stop(self, thread, text, **more):
        self.session(thread, providerInstanceId="gemini")
        return self.run_(thread, -10, 0, text=text, account="gemini", **more)

    def test_a_completed_run_that_ends_with_the_quota_notice(self):
        for left, minutes in (("1h38m0s", 98), ("45m0s", 45), ("2d3h", 3060), ("166h49m4s", 10009), ("51m", 51)):
            name = f"left {left}"
            self.quota_stop(name, f"\n⚠ {QUOTA} Resets in {left}.\n")
            stop = next(stop for stop in kg.find_stops(self.db, after(5)) if stop["title"] == name)
            self.assertEqual((stop["kind"], (stop["reset"] - NOON) // timedelta(minutes=1)), ("limit", minutes))
            self.assertEqual(dict(self.pass_(minutes))[name], "wait")
            self.assertEqual(dict(self.pass_(minutes + 4))[name], "send")
            self.db.execute("delete from orchestration_v2_projection_threads where thread_id = ?", (name,))

    def test_a_message_about_quotas_is_no_stop(self):
        notice = f"⚠ {QUOTA} Resets in 1h38m0s."
        for number, text in enumerate((f"The log shows: {notice}", f"{notice}\n\nThat is why the job stopped.", f'"{notice}"', f"> {notice}", f"`{notice}`",
                                       f"{notice} I will continue then.", "Individual quota reached 80% in the test.", "The quota resets in 2h.")):
            self.quota_stop(f"writes {number}", text)
        self.session("other account")
        self.run_("other account", -10, 0, text=notice)
        self.quota_stop("went on", notice)
        self.db.execute("insert into orchestration_v2_projection_turn_items select run_id, thread_id, 99, 'command_execution', status, updated_at, '{}'"
                        " from orchestration_v2_projection_turn_items where thread_id = 'went on' and type = 'assistant_message'")
        self.assertEqual(self.pass_(200), [])

    def test_a_continued_run_that_ends_with_the_notice_is_a_second_failure(self):
        self.quota_stop("Shop guy", f"⚠ {QUOTA} Resets in 1h0m0s.")
        self.assertEqual(self.pass_(62), [("Shop guy", "send")])
        self.run_("Shop guy", 63, 64, text=f"⚠ {QUOTA} Resets in 3h0m0s.", account="gemini")
        self.assertEqual(self.pass_(66), [("Shop guy", "tell")])
        self.assertEqual(self.pass_(300), [("Shop guy", "leave")])
        self.assertEqual([thread for thread, _ in self.sent], ["Shop guy", "Receptionist"])

    def test_a_notice_without_a_time_goes_to_the_user(self):
        self.quota_stop("Shop guy", QUOTA)
        self.assertEqual(self.pass_(5), [("Shop guy", "tell")])

    def test_a_run_that_is_just_starting(self):
        for status in ("starting", "preparing"):
            self.stopped(status)
            self.run_(status, 5, None, status, by="user", startedAt=None)
        self.assertEqual(self.pass_(62), [])

    def test_stop_pressed_after_the_failure(self):
        self.stopped(items=("command_execution", "run_interrupt_request"))
        self.assertEqual(self.pass_(62), [])

    def test_killed_processes_and_side_chats(self):
        for code in ("process_exited_nonzero", "process_killed_by_signal", "process_exited"):
            self.stopped(code, {"class": "transport_error", "code": code, "message": "gone"})
        self.session("side chat", lineage={"relationshipToParent": "fork", "sideChat": True})
        self.run_("side chat", -10, 0, "failed", failure=LIMIT)
        self.session("fork", lineage={"relationshipToParent": "fork"})
        self.run_("fork", -10, 0, "failed", failure=LIMIT)
        self.assertEqual(self.pass_(62), [("fork", "send")])

    def test_other_words_for_a_lost_connection(self):
        texts = ("stream disconnected before completion: Transport error: network error", "The provider event stream closed unexpectedly.",
                 "API Error: Can't reach the API server — check your internet or DNS (EHOSTUNREACH)", "connect ENETUNREACH 192.0.2.1:443")
        for text in texts:
            self.stopped(text, {"class": "provider_error", "code": "other", "message": text})
        self.assertEqual([action for _, action in self.pass_(2)], ["wait"] * len(texts))

    def test_a_remark_or_a_failed_start_does_not_hide_the_stop(self):
        self.stopped("remark")
        self.run_("remark", 5, 6, items=("notification", "reasoning", "assistant_message"), by=None)
        self.stopped("failed start")
        self.run_("failed start", 5, 6, "failed", items=("notification",), by=None, failure={"class": "provider_error", "message": "timed out while starting up"})
        self.stopped("background command")
        self.run_("background command", 5, 6, items=("notification", "command_execution"), by=None)
        self.stopped("went on by itself")
        self.run_("went on by itself", 5, 6, items=("notification", "command_execution", "assistant_message"), by=None)
        self.stopped("reply to a person")
        self.run_("reply to a person", 5, 6, items=("assistant_message",), by="user")
        self.assertEqual(self.pass_(62), [("remark", "send"), ("failed start", "send"), ("background command", "wait")])

    def test_held_work_that_ends_after_the_message_counts_as_good(self):
        self.stopped()
        self.run_("Shop guy", 30, 90, startedAt=kg.stamp(after(70)))
        self.state["threads"]["Shop guy"] = {"sent_for": "x", "sent_at": kg.stamp(after(62))}
        self.run_("Shop guy", 300, 310, "failed", failure=DROP)
        self.assertEqual(self.pass_(312), [("Shop guy", "wait")])

    def test_settled_while_another_message_was_sent(self):
        self.stopped("a")
        self.stopped("b")
        settle = "update orchestration_v2_projection_threads set payload_json = '{\"settledOverride\": \"settled\"}' where title = 'b'"
        results = kg.run_pass(self.db, self.state, after(62), lambda thread, text: bool(self.db.execute(settle)), lambda state: None, lambda host: True)
        self.assertEqual([action for _, action, _ in results], ["send", "leave"])

    def test_changed_account_and_old_reset_time_go_to_the_user(self):
        self.session("moved", providerInstanceId="other_account")
        self.run_("moved", -10, 0, "failed", failure=LIMIT)
        self.stopped("old reset", {**LIMIT, "resetAt": kg.stamp(after(-60))})
        self.assertEqual(self.pass_(5), [("moved", "wait"), ("old reset", "tell")])
        self.assertEqual(self.pass_(31), [("moved", "wait"), ("old reset", "leave")])
        self.assertEqual(self.pass_(36), [("moved", "tell"), ("old reset", "leave")])
        self.assertEqual([thread for thread, _ in self.sent], ["Receptionist"] * 2)

    def test_an_account_changed_hours_after_the_stop_is_left_to_the_person_first(self):
        self.stopped(failure={**LIMIT, "resetAt": kg.stamp(after(300))})
        self.pass_(100)
        self.db.execute("update orchestration_v2_projection_threads set payload_json = '{\"providerInstanceId\": \"other\"}' where title = 'Shop guy'")
        self.assertEqual(self.pass_(102), [("Shop guy", "wait")])
        self.assertEqual(self.pass_(133), [("Shop guy", "tell")])

    def test_an_unsure_report_does_not_block_a_later_stop(self):
        self.stopped(failure={"class": "usage_limit", "message": "limit"})
        self.taken = None
        self.assertEqual(self.pass_(5), [("Shop guy", "wait")])
        self.run_("Shop guy", 6, 20, by="user")
        self.run_("Shop guy", 30, 40, "failed", failure=LIMIT)
        self.taken = True
        self.assertEqual(self.pass_(62), [("Shop guy", "send")])

    def test_a_timer_made_by_the_user_is_not_a_person(self):
        self.stopped()
        self.pass_(62)
        self.run_("Shop guy", 63, 64, "failed", failure=DROP)
        self.pass_(66)
        self.run_("Shop guy", 120, 121, "failed", failure=DROP, by="user", message="scheduled-task-message:t")
        with mock.patch.object(kg, "closed_hours", return_value=None):
            self.assertEqual(self.pass_(140), [("Shop guy", "leave")])
        self.assertEqual([thread for thread, _ in self.sent], ["Shop guy", "Receptionist"])

    def test_a_person_who_joined_a_run_counts(self):
        self.stopped(failure={"class": "usage_limit", "message": "limit"})
        self.pass_(5)
        self.run_("Shop guy", 10, 20, "failed", failure=LIMIT, steer=("agent", "user"))
        self.assertEqual(self.pass_(62), [("Shop guy", "send")])

    def test_a_limit_longer_than_the_search_window_is_reported_at_once(self):
        self.stopped(failure={**LIMIT, "resetAt": kg.stamp(after(20 * 24 * 60))})
        self.assertEqual(self.pass_(5), [("Shop guy", "tell")])

    def test_a_message_from_the_same_second_is_seen(self):
        self.stopped()
        run = self.run_("Shop guy", 62, None, "starting", by="user", startedAt=None)
        self.db.execute("update orchestration_v2_projection_runs set requested_at = replace(requested_at, '.000Z', '.500Z') where run_id = ?", (run,))
        self.assertIsNone(kg.last_stop(self.db, "Shop guy", after(62) + timedelta(milliseconds=600)))

    def test_a_missing_calendar_keeps_work_sessions_closed(self):
        self.policy.write_text(json.dumps({"tasks": {"tick": {}}, "project_id": "p", "environment_id": "e", "clocked_off": "/none"}))
        self.db.execute("insert into scheduled_tasks values ('tick', 'Shop guy')")
        self.stopped()
        with mock.patch.object(kg.work_ticks, "CALENDAR", Path("/none")):
            self.assertEqual(self.pass_(62), [("Shop guy", "wait")])

    def test_a_renamed_messenger_is_still_found_and_none_is_not_told(self):
        self.stopped("first", failure={"class": "usage_limit", "message": "limit"})
        self.pass_(5)
        self.db.execute("update orchestration_v2_projection_threads set title = 'Front desk' where thread_id = 'Receptionist'")
        self.stopped("second", failure={"class": "usage_limit", "message": "limit"})
        self.assertIn(("second", "tell"), self.pass_(7))
        self.db.execute("delete from orchestration_v2_projection_threads where thread_id = 'Receptionist'")
        self.stopped("third", failure={"class": "usage_limit", "message": "limit"})
        self.assertIn(("third", "wait"), self.pass_(9))
        self.assertEqual([thread for thread, _ in self.sent], ["Receptionist"] * 2)

    def test_one_unreadable_session_does_not_stop_the_others(self):
        self.session("broken")
        self.run_("broken", -10, 0, "failed", failure={**LIMIT, "resetAt": "soon"})
        self.stopped()
        with mock.patch("sys.stderr"):
            self.assertEqual(self.pass_(62), [("Shop guy", "send")])

    def test_a_damaged_state_starts_from_now_and_is_reported(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(kg, "STATE", Path(folder) / "state.json"), \
                mock.patch.object(kg, "send", return_value=False) as send:
            kg.STATE.write_text('{"threads"')
            kg.load_state(self.db, after(5))
            send.reset_mock()
            send.return_value = True
            state = kg.load_state(self.db, after(7))
            self.assertEqual(state["enabled_at"], kg.stamp(after(5)))
            self.assertEqual(send.call_args[0][0], "Receptionist")
            self.assertEqual(kg.load_state(self.db, after(9)), json.loads(kg.STATE.read_text()))
            self.assertEqual(send.call_count, 1)


if __name__ == "__main__":
    unittest.main()
