import json
import os
import socket
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/needs-you"))
import needs_you as ny

kg = ny.kg
os.environ["TZ"] = "Asia/Tokyo"
time.tzset()
NOON = datetime(2026, 12, 23, 12, 0, tzinfo=timezone(timedelta(hours=9)))
ASK = "All done.\n\nNeeds user: pick the red or the blue logo."
SCHEMA = """
create table orchestration_v2_projection_threads (thread_id, title, archived_at, deleted_at, updated_at, payload_json);
create table orchestration_v2_projection_runs (run_id, thread_id, ordinal, provider_instance_id, status, requested_at, completed_at, payload_json);
create table orchestration_v2_projection_turn_items (run_id, thread_id, node_id, ordinal, type, status, updated_at, payload_json);
create table orchestration_v2_projection_runtime_requests (runtime_request_id, thread_id, node_id, kind, status, created_at);
create table projection_projects (project_id, workspace_root);
"""


def after(minutes):
    return NOON + timedelta(minutes=minutes)


class Questions(unittest.TestCase):
    def check(self, text, question):
        self.assertEqual(ny.question_in(text), question)

    def test_plain_bold_and_list_lines(self):
        self.check(ASK, "pick the red or the blue logo.")
        self.check("**Needs user:** say go.", "say go.")
        self.check("**Needs user**: say go.", "say go.")
        self.check("**Needs user: say go.**", "say go.")
        self.check("- External blocker: the bank must answer.\n- Tests pass.", "the bank must answer.")
        self.check("2. needs user: say go.\n   It takes a minute.\n3. Pushed.", "say go.\n   It takes a minute.")

    def test_a_list_or_code_after_a_colon_belongs_to_it(self):
        self.check("**Needs user**, same two questions as before:\n\n1. Red?\n\n2. Big?\n\nThe rest is done.", "same two questions as before:\n1. Red?\n2. Big?")
        self.check("Needs user: paste this:\n```\na\n\nb\n```\nThen I go on.", "paste this:\n```\na\n\nb\n```")

    def test_several_lines_become_one_question(self):
        self.check("Needs user: red or blue?\nExternal blocker: the key is missing.", "red or blue?\n\nthe key is missing.")

    def test_no_question(self):
        for text in ("Done.", "The form needs user names.", "Needs user accounts first.", "```\nNeeds user: example\n```", "The line `Needs user:` is missing."):
            self.check(text, None)

    def test_a_session_can_take_its_question_back(self):
        for text in ("Needs user: none.", "Needs user: nothing right now", "**Needs user:** nothing, Ham answered elsewhere"):
            self.check(text, "")

    def test_local_links_and_long_texts(self):
        self.assertEqual(ny.tidy("Hear [this](/Users/x/a.mp3) or [that](https://x.jp/b)."), "Hear this or [that](https://x.jp/b).")
        self.assertLess(len(ny.tidy("word " * 2000)), ny.LONGEST + 40)


class NeedsYou(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.execute("insert into projection_projects values ('shop', '/home/me/code/shop'), ('firm', '/home/me/firm/app')")
        self.up = self.internet = self.t3 = True
        self.probes = 0
        self.state, self.calls, self.told, self.online, self.refused = {"asks": {}, "listed": self.day(), "queues": self.day()}, [], [], True, set()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.accounts = Path(folder.name) / "accounts.json"
        self.accounts.write_text('{"managed": "firm_account"}')
        patch = mock.patch.object(ny, "ACCOUNTS", self.accounts)
        patch.start()
        self.addCleanup(patch.stop)

    def day(self, minutes=0):
        return f"{after(minutes).astimezone():%Y-%m-%d}"

    def session(self, title, **payload):
        body = {"providerInstanceId": "own", "projectId": "shop", **payload}
        self.db.execute("insert into orchestration_v2_projection_threads values (?, ?, null, null, ?, ?)", ("t:" + title, title, kg.stamp(NOON), json.dumps(body)))

    def change(self, title, **payload):
        row = self.db.execute("select payload_json from orchestration_v2_projection_threads where title = ?", (title,)).fetchone()
        self.db.execute("update orchestration_v2_projection_threads set payload_json = ? where title = ?", (json.dumps({**json.loads(row[0]), **payload}), title))

    def run_(self, title, end, text=None, by="user", said="hi", status="completed", work=True, account="own", message=None):
        ordinal = self.db.execute("select count(*) from orchestration_v2_projection_runs").fetchone()[0]
        run, start = f"r{ordinal}", kg.stamp(after((end or 0) - 1))
        ended = None if end is None else kg.stamp(after(end))
        self.db.execute("insert into orchestration_v2_projection_runs values (?, ?, ?, ?, ?, ?, ?, '{}')", (run, "t:" + title, ordinal, account, status, start, ended))
        items = [("user_message", {"createdBy": by, "messageId": message or f"m{ordinal}", "text": said}, start)] * bool(by)
        items += [("command_execution", {}, start)] * work + [("assistant_message", {"text": text}, ended)] * bool(text)
        for number, (kind, content, when) in enumerate(items):
            self.db.execute("insert into orchestration_v2_projection_turn_items values (?, ?, null, ?, ?, 'completed', ?, ?)",
                            (run, "t:" + title, ordinal * 100 + number, kind, when or start, json.dumps(content)))

    def request(self, title, card, kind="user_input", minute=0):
        self.db.execute("insert into orchestration_v2_projection_runtime_requests values ('q1', ?, 'n1', ?, 'pending', ?)", ("t:" + title, kind, kg.stamp(after(minute))))
        self.db.execute("insert into orchestration_v2_projection_turn_items values ('r', ?, 'n1', 1, ?, 'waiting', ?, ?)",
                        ("t:" + title, "user_input_request" if kind == "user_input" else "approval_request", kg.stamp(after(minute)), json.dumps(card)))

    def pass_(self, minutes):
        def call(verb, content):
            if self.online:
                self.calls.append((verb, content))
            return None if self.online and content.get("key") in self.refused else self.online
        return [(who, action) for who, action, _ in ny.run_pass(self.db, self.state, after(minutes), call, lambda _: None, ["/home/me/firm"], "env",
                                                                self.tell, self.probe, lambda: self.internet)]

    def tell(self, *report):
        if self.t3:
            self.told.append(report)
        return self.t3

    def probe(self):
        self.probes += 1
        return self.up

    def sent(self):
        return [content for verb, content in self.calls if verb == "send"]

    def test_a_question_is_sent_once_after_two_minutes(self):
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.assertEqual(self.pass_(1), [("Shop guy", "wait")])
        self.assertEqual(self.pass_(2), [("Shop guy", "sent")])
        self.assertEqual(self.pass_(60), [])
        [ping] = self.sent()
        self.assertEqual((ping["who"], ping["question"], ping["private"]), ("Shop guy", "pick the red or the blue logo.", False))
        self.assertEqual(ping["link"], "https://app.t3.codes/threads/env/t%3AShop%20guy")

    def test_an_answer_marks_the_ping_and_the_next_question_is_new(self):
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.pass_(3)
        self.run_("Shop guy", None, status="running", said="red")
        self.db.execute("update orchestration_v2_projection_turn_items set updated_at = ? where run_id = 'r1'", (kg.stamp(after(5)),))
        self.assertEqual(self.pass_(6), [("Shop guy", "done")])
        self.db.execute("update orchestration_v2_projection_runs set status = 'completed', completed_at = ? where run_id = 'r1'", (kg.stamp(after(8)),))
        self.run_("Shop guy", 9, ASK, by=None)
        self.assertEqual(self.pass_(12), [("Shop guy", "sent")])
        self.assertEqual([verb for verb, _ in self.calls], ["send", "done", "send"])
        self.assertEqual(self.calls[0][1]["key"], self.calls[1][1]["key"])

    def test_another_agent_before_the_first_ping_does_not_swallow_it(self):
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.run_("Shop guy", 1.2, "No, the page belongs elsewhere.", by="agent", said="A question from another guy")
        self.assertEqual(self.pass_(1.5), [("Shop guy", "wait")])
        self.assertEqual(self.pass_(3), [("Shop guy", "sent")])
        self.assertEqual(self.sent()[0]["question"], "pick the red or the blue logo.")

    def test_only_the_user_or_the_session_itself_closes_a_question(self):
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.pass_(3)
        self.run_("Shop guy", 4, "Noted.", by=None, work=False)
        self.run_("Shop guy", 5, "Did more work.", by="agent")
        self.run_("Shop guy", 6, "The nightly job is done.", by="user", said="Run the nightly job.", message="scheduled-task-message:x")
        self.run_("Shop guy", 7, None, by="user", said="/compact", work=False)
        self.assertEqual(self.pass_(8), [])
        self.run_("Shop guy", None, by="agent", status="running")
        self.assertEqual(self.pass_(9), [])
        self.assertEqual(len(self.calls), 1)

    def test_a_question_is_sent_while_agents_keep_the_session_busy(self):
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.run_("Shop guy", None, by="agent", status="running")
        self.assertEqual(self.pass_(3), [("Shop guy", "sent")])

    def test_the_session_replaces_or_takes_back_its_question(self):
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.pass_(3)
        self.run_("Shop guy", 5, "Needs user: may I print it?", by="agent")
        self.assertEqual(self.pass_(8), [("Shop guy", "done"), ("Shop guy", "sent")])
        self.run_("Shop guy", 10, "Needs user: nothing, it was answered elsewhere.", by="agent")
        self.assertEqual(self.pass_(11), [("Shop guy", "done")])
        self.assertEqual([content["text"] for verb, content in self.calls if verb == "done"], ["~~**Shop guy**~~ · no longer open"] * 2)

    def test_a_question_closed_by_mistake_is_opened_again_without_a_ping(self):
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.pass_(3)
        [known] = self.state["asks"].values()
        known["status"] = "done"
        self.online = False
        self.assertEqual(self.pass_(5), [("Shop guy", "reopen later")])
        self.online = True
        self.assertEqual(self.pass_(7), [("Shop guy", "reopen")])
        self.assertEqual(self.pass_(9), [])
        self.assertEqual([verb for verb, _ in self.calls], ["send", "reopen"])

    def test_putting_a_session_away_closes_it_and_snoozing_does_not(self):
        for title in ("Shop guy", "Game guy"):
            self.session(title)
            self.run_(title, 0, ASK)
        self.pass_(3)
        self.change("Shop guy", snoozedUntil=kg.stamp(after(900)))
        self.change("Game guy", settledOverride="settled")
        self.assertEqual(self.pass_(8), [("Game guy", "done")])

    def test_what_the_user_has_read_is_left_alone(self):
        self.session("Shop guy", lastVisitedAt=kg.stamp(after(0.1)))
        self.session("Game guy", opens={"openedAt": after(1).timestamp() * 1000})
        self.session("Farm guy", lastVisitedAt=kg.stamp(after(-1)))
        for title in ("Shop guy", "Game guy", "Farm guy"):
            self.run_(title, 0, ASK)
        self.assertEqual(sorted(self.pass_(5)), [("Farm guy", "sent"), ("Game guy", "seen"), ("Shop guy", "seen")])

    def test_sessions_that_never_ping(self):
        for title, payload in {"settled": {"settledOverride": "settled"}, "snoozed": {"snoozedUntil": kg.stamp(after(900))},
                               "worker": {"lineage": {"relationshipToParent": "subagent"}}, "side chat": {"lineage": {"sideChat": True}}, "archived": {}}.items():
            self.session(title, **payload)
            self.run_(title, 0, ASK)
        self.db.execute("update orchestration_v2_projection_threads set archived_at = 'x' where title = 'archived'")
        self.session("answered")
        self.run_("answered", 0, ASK)
        self.run_("answered", None, by="user", said="the red one", status="running")
        self.db.execute("update orchestration_v2_projection_turn_items set updated_at = ? where payload_json like '%the red one%'", (kg.stamp(after(1)),))
        self.session("failed")
        self.run_("failed", 0, ASK, status="failed")
        self.assertEqual(self.pass_(5), [])

    def test_company_sessions_send_no_content(self):
        self.session("by account", providerInstanceId="firm_account")
        self.session("by folder", projectId="firm")
        self.session("moved away")
        self.session("unknown project", projectId="gone")
        for title in ("by account", "by folder", "unknown project"):
            self.run_(title, 0, ASK)
        self.run_("moved away", 0, ASK, account="firm_account")
        self.pass_(5)
        self.assertEqual(len(self.sent()), 4)
        for ping in self.sent():
            self.assertEqual((ping["private"], ping["question"], ping["options"]), (True, "", []))
        self.assertNotIn("logo", json.dumps([self.calls, self.state]))

    def test_an_unreadable_account_list_makes_everything_private(self):
        self.accounts.write_text("{")
        self.session("Shop guy")
        self.run_("Shop guy", 0, ASK)
        self.pass_(5)
        self.assertTrue(self.sent()[0]["private"])

    def test_question_card_and_approval(self):
        self.session("Shop guy")
        self.run_("Shop guy", None, status="running")
        self.request("Shop guy", {"questions": [{"question": "Publish now?", "options": [{"label": "Yes"}, {"label": "No"}]}]})
        self.assertEqual(self.pass_(3), [("Shop guy", "sent")])
        self.assertEqual((self.sent()[0]["question"], self.sent()[0]["options"]), ("Publish now?", ["Yes", "No"]))
        self.assertEqual(self.pass_(5), [])
        self.db.execute("update orchestration_v2_projection_runtime_requests set status = 'resolved'")
        self.assertEqual(self.pass_(7), [("Shop guy", "done")])

    def test_approval_shows_the_command(self):
        self.session("Shop guy")
        self.request("Shop guy", {"requestKind": "command", "prompt": "rm -rf dist"}, kind="command")
        self.pass_(3)
        self.assertEqual((self.sent()[0]["question"], self.sent()[0]["options"]), ("May I do this?\nrm -rf dist", ["Approve", "Decline"]))

    def test_nothing_is_lost_or_doubled_while_the_other_mac_sleeps(self):
        self.session("Shop guy")
        self.session("Game guy")
        self.run_("Shop guy", 0, ASK)
        self.run_("Game guy", 0, ASK)
        self.online = False
        self.assertEqual(sorted(self.pass_(3)), [("Game guy", "later"), ("Shop guy", "later")])
        self.change("Game guy", lastVisitedAt=kg.stamp(after(4)))
        self.online = True
        self.assertEqual(sorted(self.pass_(90)), [("Game guy", "seen"), ("Shop guy", "sent")])
        self.online = False
        self.change("Shop guy", settledOverride="settled")
        self.assertEqual(self.pass_(92), [("Shop guy", "done later")])
        self.online = True
        self.assertEqual(self.pass_(94), [("Shop guy", "done")])
        self.assertEqual(self.pass_(96), [])
        self.assertEqual([verb for verb, _ in self.calls], ["send", "done"])

    def test_a_refused_message_is_not_repeated_and_stops_nobody(self):
        self.session("Shop guy")
        self.session("Game guy")
        self.run_("Shop guy", 0, ASK)
        self.run_("Game guy", 1, ASK)
        self.refused = {key for _, _, key in ny.run_pass(self.db, {"asks": {}, "listed": self.day(), "queues": self.day()}, after(2), lambda *_: True, lambda _: None, [], "env")[:1]}
        self.assertEqual(self.pass_(5), [("Shop guy", "refused"), ("Game guy", "sent")])
        self.assertEqual(self.pass_(7), [])
        self.refused = set(self.state["asks"])
        self.change("Game guy", settledOverride="settled")
        self.assertEqual(self.pass_(9), [("Game guy", "done")])
        self.assertEqual(self.pass_(11), [])

    def test_one_list_a_day_at_noon_with_everything_open(self):
        self.state.update(listed="", queues="")
        self.session("Shop guy", lastVisitedAt=kg.stamp(after(5)))
        self.session("Firm guy", projectId="firm")
        self.run_("Firm guy", -300, ASK)
        self.assertEqual(self.pass_(-90), [("Firm guy", "sent")])
        self.run_("Shop guy", 0, ASK)
        self.online = False
        self.assertIn(("2 open", "list later"), self.pass_(3))
        self.online = True
        self.assertIn(("2 open", "list"), self.pass_(5))
        self.assertEqual(self.pass_(60), [])
        [digest] = [content for verb, content in self.calls if verb == "digest"]
        self.assertEqual((digest["day"], digest["from"]), (self.day(), "env"))
        self.assertEqual([(item["who"], item["question"]) for item in digest["items"]], [("Firm guy", ""), ("Shop guy", "pick the red or the blue logo.")])
        self.assertEqual(digest["items"][1]["since"], kg.stamp(after(0)))

    def test_no_list_outside_noon(self):
        self.state.update(listed="", queues="")
        self.session("Shop guy")
        self.run_("Shop guy", 200, ASK)
        self.assertEqual(self.pass_(-10), [("Shop guy", "wait")])
        self.assertEqual(self.pass_(210), [("Shop guy", "sent")])

    def test_messages_stuck_behind_a_running_turn_go_to_the_receptionist(self):
        self.state.update(listed=self.day(), queues="")
        for title in ("Receptionist", "Shop guy", "Game guy", "Farm guy"):
            self.session(title)
        for title in ("Shop guy", "Game guy"):
            self.run_(title, None, status="running", by="agent")
        for title, minute in (("Shop guy", -60), ("Shop guy", -50), ("Game guy", -20), ("Farm guy", -90)):
            self.run_(title, None, status="queued", by="agent")
            self.db.execute("update orchestration_v2_projection_runs set requested_at = ? where run_id = (select max(run_id) from orchestration_v2_projection_runs)", (kg.stamp(after(minute)),))
        self.assertEqual(self.pass_(1), [("1 sessions", "queues")])
        self.assertEqual(self.pass_(3), [])
        [(target, text)] = self.told
        self.assertEqual(target, "t:Receptionist")
        self.assertIn("[Shop guy](t3-thread://v2/env/t:Shop guy): 2 messages, the oldest since " + f"{after(-60).astimezone():%H:%M}", text)
        self.assertNotIn("Game guy", text)
        self.assertEqual(self.calls, [])

    def reports(self):
        return [text.split("]\n\n")[1] for _, text in self.told]

    def test_the_receptionist_hears_once_when_the_sender_is_gone_and_once_when_it_is_back(self):
        self.session("Receptionist")
        self.up = False
        for minute in (0, 2, 4, 6, 8):
            self.assertEqual(self.pass_(minute), [])
        self.assertEqual(self.pass_(10), [("pings", "away")])
        for minute in range(12, 60, 2):
            self.assertEqual(self.pass_(minute), [])
        self.up = True
        self.assertEqual(self.pass_(60), [("pings", "back")])
        self.assertEqual(self.pass_(62), [])
        away, back = self.reports()
        self.assertIn("since Wed 12:00", away)
        self.assertIn("waiting to be sent: 0", away)
        self.assertIn("again since Wed 13:00. They had stopped at Wed 12:00; 0 questions", back)
        self.assertEqual({target for target, _ in self.told}, {"t:Receptionist"})
        self.assertNotIn("away", self.state)

    def test_a_short_gap_says_nothing_and_a_new_one_counts_from_its_start(self):
        self.session("Receptionist")
        for minute, up in ((0, False), (2, False), (8, False), (9, True), (11, False), (13, False), (15, False), (17, False), (19, False)):
            self.up = up
            self.assertEqual(self.pass_(minute), [])
        self.assertEqual(self.pass_(21), [("pings", "away")])

    def test_questions_that_waited_are_counted_and_a_pass_with_a_call_needs_no_extra_check(self):
        self.session("Receptionist")
        self.session("Shop guy")
        self.session("Game guy")
        self.run_("Shop guy", -5, ASK)
        self.online = self.up = False
        for minute in range(0, 10, 2):
            self.assertEqual(self.pass_(minute), [("Shop guy", "later")])
        self.assertEqual(self.pass_(10), [("Shop guy", "later"), ("pings", "away")])
        self.run_("Game guy", 10, ASK)
        self.pass_(14)
        self.assertEqual(self.probes, 0)
        self.online = self.up = True
        self.assertEqual(self.pass_(16), [("Shop guy", "sent"), ("Game guy", "sent"), ("pings", "back")])
        self.assertIn("waiting to be sent: 1", self.reports()[0])
        self.assertIn("2 questions had to wait", self.reports()[1])

    def test_a_refused_message_is_not_an_outage(self):
        self.session("Receptionist")
        self.session("Shop guy")
        self.run_("Shop guy", -5, ASK)
        with mock.patch.object(self, "refused", mock.MagicMock(__contains__=lambda *_: True)):
            for minute in range(0, 14, 2):
                self.pass_(minute)
        self.assertEqual(self.told, [])

    def test_a_mac_that_slept_or_is_offline_itself_raises_no_alarm(self):
        self.session("Receptionist")
        self.up = False
        self.pass_(0)
        self.assertEqual(self.pass_(200), [])
        self.internet = False
        for minute in range(202, 230, 2):
            self.assertEqual(self.pass_(minute), [])
        self.internet = True
        self.assertEqual(self.pass_(230), [("pings", "away")])

    def test_a_report_that_t3_did_not_take_is_sent_later(self):
        self.session("Receptionist")
        self.up = self.t3 = False
        for minute in range(0, 10, 2):
            self.pass_(minute)
        self.assertEqual(self.pass_(10), [("pings", "away later")])
        self.t3 = True
        self.assertEqual(self.pass_(12), [("pings", "away")])
        self.up, self.t3 = True, False
        self.assertEqual(self.pass_(14), [("pings", "back later")])
        self.t3 = True
        self.assertEqual(self.pass_(16), [("pings", "back")])
        self.assertEqual(len(self.told), 2)

    def test_the_queue_list_comes_also_when_the_sender_is_gone(self):
        self.state.update(listed="", queues="")
        self.session("Receptionist")
        self.session("Shop guy")
        self.run_("Shop guy", None, status="running", by="agent")
        self.run_("Shop guy", -59, status="queued", by="agent")
        self.db.execute("update orchestration_v2_projection_runs set completed_at = null where status = 'queued'")
        self.online = self.up = False
        self.assertEqual(self.pass_(1), [("0 open", "list later"), ("1 sessions", "queues")])

    def test_checking_an_address(self):
        with socket.create_server(("127.0.0.1", 0)) as server:
            port = server.getsockname()[1]
            self.assertTrue(ny.reaches(f"127.0.0.1:{port}"))
        self.assertFalse(ny.reaches(f"127.0.0.1:{port}"))
        self.assertFalse(ny.reaches("no port"))
        self.assertTrue(ny.reaches(None))

    def test_exit_codes_of_the_sending_command(self):
        refusal = """echo '{"ok": false, "status": "invalid_input"}';"""
        for says, code, taken in (("", 0, True), ("", 1, False), (refusal, 2, None), ("", 2, False), ("echo usage;", 2, False), ("", 255, False)):
            with mock.patch("sys.stderr"):
                self.assertIs(ny.caller(["/bin/sh", "-c", f"cat > /dev/null; {says} exit {code}"])("send", {"key": "k"}), taken)
        with mock.patch("sys.stderr"):
            self.assertIs(ny.caller(["/no/such/command"])("send", {}), False)

    def test_one_broken_session_does_not_stop_the_others(self):
        self.session("Shop guy")
        self.session("broken")
        self.run_("Shop guy", 0, ASK)
        self.run_("broken", 0, ASK)
        self.db.execute("update orchestration_v2_projection_turn_items set payload_json = '{' where thread_id = 't:broken'")
        with mock.patch("sys.stderr"):
            self.assertEqual(self.pass_(3), [("Shop guy", "sent")])


if __name__ == "__main__":
    unittest.main()
