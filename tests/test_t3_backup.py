import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

SERVICE = Path(__file__).resolve().parents[1] / "services/t3-backup"
sys.path.insert(0, str(SERVICE))
os.environ["MACHINE_LIMITS"] = "{}"
import backup
import common
import history

THREADS, MESSAGES, ITEMS = backup.COUNTED[:3]


class Case(unittest.TestCase):
    def setUp(self):
        box = tempfile.TemporaryDirectory()
        self.addCleanup(box.cleanup)
        self.box = Path(box.name)
        self.source, self.copies, self.state = self.box / "userdata", self.box / "copies", self.box / "state"
        self.source.mkdir()
        self.live = sqlite3.connect(self.source / backup.DATABASE, isolation_level=None, check_same_thread=False)
        self.addCleanup(self.live.close)
        self.live.execute("pragma journal_mode = wal")
        for table in (THREADS, MESSAGES, ITEMS):
            self.live.execute(f"create table {table} (id integer primary key, text)")
        self.add(200)
        (self.source / "settings.json").write_text("{}")
        (self.source / "attachments").mkdir()
        (self.source / "attachments/a.png").write_bytes(b"picture")
        (self.source / "secrets").mkdir()
        (self.source / "secrets/key.bin").write_bytes(b"secret")
        self.told = []
        self.sources = {"claude-projects": (self.box / "claude", history.take_folder), "codex-sessions": (self.box / "codex", history.take_folder),
                        "antigravity": (self.box / "antigravity", history.take_antigravity)}

    def add(self, number, db=None):
        for table in (THREADS, ITEMS):
            (db or self.live).executemany(f"insert into {table} (text) values (?)", [("x" * 500,)] * number)

    def tell(self, text):
        self.told.append(text)

    def run_once(self, minute=0, day=26, free=50.0):
        now = time.struct_time((2026, 12, day, 12, minute, 0, 5, 360, 0))
        make = backup.make
        with mock.patch.object(backup, "make", lambda source, copies: make(source, copies, lambda: now)), \
                mock.patch.object(backup, "disk_free", lambda folder: free), \
                mock.patch("builtins.print"):
            return backup.run(self.source, self.copies, self.state, self.tell, self.sources)

    def rows(self, name, table=ITEMS):
        db = sqlite3.connect(self.copies / name / backup.DATABASE)
        try:
            return db.execute(f"select count(*) from {table}").fetchone()[0]
        finally:
            db.close()


class Copy(Case):
    def test_has_the_rows_that_are_only_in_the_log(self):
        self.live.execute("pragma wal_checkpoint(truncate)")
        self.live.execute("pragma wal_autocheckpoint = 0")
        self.add(300)
        name = backup.make(self.source, self.copies)
        self.assertEqual(sorted(item.name for item in (self.copies / name).iterdir()), ["attachments", "copy.json", "settings.json", "statev2.sqlite"])
        self.assertEqual(self.rows(name), 500)

    def test_leaves_secrets_out_and_is_private(self):
        name = backup.make(self.source, self.copies)
        self.assertFalse(list(self.copies.rglob("*key.bin")))
        self.assertEqual((self.copies / name).stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.copies / name / backup.DATABASE).stat().st_mode & 0o777, 0o600)

    def test_is_whole_while_t3_keeps_writing(self):
        stop = threading.Event()

        def write():
            db = sqlite3.connect(self.source / backup.DATABASE, isolation_level=None, timeout=20)
            db.execute("pragma wal_autocheckpoint = 20")
            while not stop.is_set():
                self.add(5, db)
            db.close()

        writer = threading.Thread(target=write)
        writer.start()
        try:
            for minute in range(8):
                name = backup.make(self.source, self.copies, lambda: time.struct_time((2026, 12, 26, 12, minute, 0, 5, 360, 0)))
                self.assertGreaterEqual(self.rows(name), 200)
        finally:
            stop.set()
            writer.join()

    def test_works_when_t3_is_closed(self):
        self.live.close()
        self.assertEqual(self.rows(backup.make(self.source, self.copies)), 200)

    def test_never_changes_the_live_database(self):
        self.live.close()
        before = (self.source / backup.DATABASE).read_bytes()
        backup.make(self.source, self.copies)
        self.assertEqual((self.source / backup.DATABASE).read_bytes(), before)

    def test_leftovers_of_a_broken_run_never_count(self):
        (self.copies / ".new-2026-12-26-0600").mkdir(parents=True)
        (self.copies / "2026-12-26-0700").mkdir()
        self.assertEqual(backup.finished(self.copies), [])
        name = backup.make(self.source, self.copies)
        self.assertEqual(backup.finished(self.copies), [name])
        self.assertFalse(list(self.copies.glob(".new-*")))


class Failures(Case):
    def damage(self):
        self.live.execute("pragma wal_checkpoint(truncate)")
        self.live.close()
        with (self.source / backup.DATABASE).open("r+b") as file:
            file.seek(4096 * 20)
            file.write(b"\xff" * 4096 * 5)

    def test_a_bad_copy_leaves_the_good_one_and_tells_once(self):
        self.assertEqual(self.run_once(0), 0)
        good = backup.finished(self.copies)
        self.damage()
        self.assertEqual([self.run_once(1), self.run_once(2)], [1, 1])
        self.assertEqual(backup.finished(self.copies), good)
        self.assertEqual(self.rows(good[0]), 200)
        self.assertEqual(len(self.told), 1)
        self.assertIn(good[0], self.told[0])

    def test_tells_again_after_a_copy_worked(self):
        with mock.patch.object(backup, "check", side_effect=backup.Bad("test")):
            self.run_once(0)
            self.run_once(1)
        self.assertEqual(self.run_once(2), 0)
        with mock.patch.object(backup, "check", side_effect=backup.Bad("test")):
            self.run_once(3)
        self.assertEqual(len(self.told), 2)

    def test_a_message_that_did_not_arrive_is_tried_again(self):
        with mock.patch.object(backup, "check", side_effect=backup.Bad("test")), mock.patch.object(self, "tell", return_value="refused") as telling:
            self.run_once(0)
            self.run_once(1)
        self.assertEqual(telling.call_count, 2)

    def test_missing_rows_are_bad(self):
        name = backup.make(self.source, self.copies)
        file = self.copies / name / backup.DATABASE
        with self.assertRaisesRegex(backup.Bad, "200 rows"):
            backup.check(file, {THREADS: 200, MESSAGES: 0, ITEMS: 201}, {THREADS: 200, MESSAGES: 0, ITEMS: 205})
        with self.assertRaisesRegex(backup.Bad, "missing"):
            backup.check(file, {THREADS: 200}, {THREADS: 200})

    def test_a_full_disk_stops_it_before_it_writes(self):
        self.assertEqual(self.run_once(0, free=2.0), 1)
        self.assertFalse(self.copies.exists())


class Tidy(Case):
    def fake(self, *names):
        for name in names:
            (self.copies / name).mkdir(parents=True)
            (self.copies / name / backup.PROOF).write_text("{}")
            (self.copies / name / backup.DATABASE).write_text("")

    def test_keeps_three_and_one_from_the_day_before(self):
        names = ["2026-12-24-1800", "2026-12-25-0600", "2026-12-25-1800", "2026-12-26-0000", "2026-12-26-0600", "2026-12-26-1200", "2026-12-26-1800"]
        self.assertEqual(sorted(backup.kept(names, "2026-12-26")), ["2026-12-25-1800", "2026-12-26-0600", "2026-12-26-1200", "2026-12-26-1800"])
        self.assertEqual(backup.kept(names[:1], "2026-12-26"), {"2026-12-24-1800"})

    def test_low_disk_drops_the_oldest_until_there_is_room(self):
        names = ["2026-12-25-1800", "2026-12-26-0600", "2026-12-26-1200"]
        self.fake(*names)
        gone = backup.tidy(self.copies, "2026-12-26", lambda folder: 9 + 3 - len(backup.finished(self.copies)) + 1, 0)
        self.assertEqual(gone, names[:1])

    def test_low_disk_never_takes_the_last_one(self):
        self.fake("2026-12-25-1800", "2026-12-26-0600")
        self.assertEqual(backup.tidy(self.copies, "2026-12-26", lambda folder: 1.0, 0), ["2026-12-25-1800"])
        self.assertEqual(backup.finished(self.copies), ["2026-12-26-0600"])

    def test_touches_nothing_else_in_the_folder(self):
        self.fake("2026-12-20-0600", "2026-12-26-0600")
        (self.copies / "tools").mkdir()
        backup.tidy(self.copies, "2026-12-26", lambda folder: 1.0, 0)
        self.assertTrue((self.copies / "tools").is_dir())


class History(Case):
    def setUp(self):
        super().setUp()
        self.claude = self.box / "claude"
        self.chat = self.claude / "-code-game/abc.jsonl"
        self.chat.parent.mkdir(parents=True)
        self.chat.write_text("line\n" * 100)
        (self.chat.parent / "test_credentials.md").write_text("login")
        for name in ("auth.json", "site-login.md", "password-was-typed.md"):
            (self.chat.parent / name).write_text("login")
        (self.chat.parent / "no_coauthor.md").write_text("kept")
        (self.chat.parent / "author.json").write_text("kept")

    def test_takes_the_chats_and_no_logins(self):
        self.assertEqual(backup.make_history(self.sources, self.copies, "2026-12-26"), 7)
        copy = self.copies / "agents/2026-12-26"
        self.assertEqual((copy / "claude-projects/-code-game/abc.jsonl").read_text(), self.chat.read_text())
        self.assertEqual(sorted(item.name for item in (copy / "claude-projects/-code-game").iterdir()), ["abc.jsonl", "author.json", "no_coauthor.md"])
        self.assertEqual((self.copies / "agents").stat().st_mode & 0o777, 0o700)
        self.assertTrue((self.chat.parent / "auth.json").exists())

    def test_the_managed_account_is_never_in_it(self):
        self.assertFalse([path for path, _ in history.SOURCES.values() if ".claude-work" in str(path)])

    def test_only_the_newest_stays(self):
        backup.make_history(self.sources, self.copies, "2026-12-25")
        backup.make_history(self.sources, self.copies, "2026-12-26")
        self.assertEqual(backup.histories(self.copies), ["2026-12-26"])

    def test_once_a_day_with_the_database(self):
        self.assertEqual([self.run_once(0), self.run_once(1)], [0, 0])
        self.assertEqual((self.state / "backup.log").read_text().count("agents/"), 1)

    def test_a_missing_or_cut_file_is_bad_and_the_old_copy_stays(self):
        backup.make_history(self.sources, self.copies, "2026-12-25")
        copy = self.box / "cut"
        (copy / "-code-game").mkdir(parents=True)
        before = common.sizes(self.claude)
        with self.assertRaisesRegex(backup.Bad, "missing"):
            history.compare(self.claude, copy, before)
        for name in before:
            (copy / name).write_text("x")
        with self.assertRaisesRegex(backup.Bad, "cut short"):
            history.compare(self.claude, copy, before)
        with mock.patch.object(history, "compare", side_effect=backup.Bad("test")):
            self.assertEqual([self.run_once(0), self.run_once(1)], [1, 1])
        self.assertEqual(backup.histories(self.copies), ["2026-12-25"])
        self.assertEqual(len(backup.finished(self.copies)), 2)
        self.assertEqual(len(self.told), 1)

    def test_files_that_grow_or_go_meanwhile_are_fine(self):
        source, before = self.claude, common.sizes(self.claude)
        copy = self.box / "copy"
        subprocess.run(["/bin/cp", "-cRp", str(source), str(copy)], check=True)
        with self.chat.open("a") as file:
            file.write("more\n")
        (source / "-code-game/author.json").unlink()
        (copy / "-code-game/author.json").unlink()
        history.compare(source, copy, before)

    def test_goes_before_any_database_when_the_disk_is_low(self):
        self.run_once(0)
        self.run_once(1)
        room = iter([5.0, 20.0])
        self.assertEqual(backup.tidy(self.copies, "2026-12-26", lambda folder: next(room, 20.0), 0), [f"agents/{time.strftime('%Y-%m-%d')}"])
        self.assertEqual(len(backup.finished(self.copies)), 2)

    def test_is_not_made_while_the_disk_is_low(self):
        self.assertEqual(self.run_once(0, free=8.0), 0)
        self.assertEqual(backup.histories(self.copies), [])


class Antigravity(Case):
    def setUp(self):
        super().setUp()
        self.account = self.box / "antigravity/0a1b/antigravity-acp"
        for name in ("conversations", "brain/one", "annotations", "implicit", "cache", "log"):
            (self.account / name).mkdir(parents=True)
        for name in ("brain/one/plan.md", "annotations/a.pbtxt", "implicit/a.pb", "jetbox_summaries_proto.pb"):
            (self.account / name).write_text("chat")
        for name in ("antigravity-oauth-token", "cache/acp-auth-state.json", "log/acp-login-1.log", "settings.json", "new-login-of-tomorrow", "conversations-token"):
            (self.account / name).write_text("login")
        (self.account.parent / "config").mkdir()
        (self.account.parent / "config/mcp_config.json").write_text("login")
        self.chats = [self.database(name) for name in ("conversations/a.db", "conversation_summaries.db")]

    def database(self, name):
        db = sqlite3.connect(self.account / name, isolation_level=None)
        self.addCleanup(db.close)
        db.execute("pragma journal_mode = wal")
        db.execute("pragma wal_autocheckpoint = 0")
        db.execute("create table steps (text)")
        db.executemany("insert into steps values (?)", [("x" * 300,)] * 400)
        return db

    def make(self):
        backup.make_history(self.sources, self.copies, "2026-12-26")
        return self.copies / "agents/2026-12-26/antigravity"

    def steps(self, file):
        db = sqlite3.connect(file)
        try:
            return db.execute("select count(*) from steps").fetchone()[0]
        finally:
            db.close()

    def test_takes_six_names_and_nothing_beside_them(self):
        place = self.make()
        self.assertEqual([item.name for item in place.iterdir()], ["0a1b"])
        self.assertEqual(sorted(item.name for item in (place / "0a1b").iterdir()), sorted(history.ANTIGRAVITY))
        self.assertFalse([item for item in place.rglob("*") if item.is_file() and item.read_bytes() == b"login"])
        self.assertEqual((place / "0a1b/brain/one/plan.md").read_text(), "chat")

    def test_databases_come_with_what_is_only_in_their_log(self):
        place = self.make() / "0a1b"
        self.assertEqual(sorted(item.name for item in (place / "conversations").iterdir()), ["a.db"])
        self.assertEqual([self.steps(place / name) for name in ("conversations/a.db", "conversation_summaries.db")], [400, 400])

    def test_closed_databases_are_copied_and_left_alone(self):
        for db in self.chats:
            db.execute("pragma wal_checkpoint(truncate)")
            db.close()
        for left in self.account.rglob("*.db-*"):
            left.unlink()
        before = common.sizes(self.account)
        self.assertEqual(self.steps(self.make() / "0a1b/conversations/a.db"), 400)
        self.assertEqual(common.sizes(self.account), before)

    def test_a_chat_that_is_being_written_is_whole(self):
        stop = threading.Event()

        def write():
            db = sqlite3.connect(self.account / "conversations/a.db", isolation_level=None, timeout=20)
            db.execute("pragma wal_autocheckpoint = 5")
            while not stop.is_set():
                db.execute("insert into steps values (?)", ("y" * 3000,))
            db.close()

        writer = threading.Thread(target=write)
        writer.start()
        try:
            for _ in range(8):
                self.assertGreaterEqual(self.steps(self.make() / "0a1b/conversations/a.db"), 400)
        finally:
            stop.set()
            writer.join()

    def test_a_broken_database_is_bad_and_the_old_copy_stays(self):
        self.make()
        (self.account / "conversations/b.db").write_bytes(b"SQLite format 3\0" + b"\xff" * 9000)
        with self.assertRaisesRegex(backup.Bad, "b.db"):
            backup.make_history(self.sources, self.copies, "2026-12-27")
        self.assertEqual(backup.histories(self.copies), ["2026-12-26"])

    def test_a_db_file_that_is_no_database_is_just_a_file(self):
        (self.account / "brain/one/notes.db").write_text("chat")
        self.assertEqual((self.make() / "0a1b/brain/one/notes.db").read_text(), "chat")

    def test_a_link_to_a_login_is_not_followed(self):
        (self.account / "implicit/a.pb").unlink()
        (self.account / "implicit").rmdir()
        (self.account / "implicit").symlink_to(self.account / "cache")
        self.assertFalse((self.make() / "0a1b/implicit").exists())


class Drive(Case):
    def out(self, mount="/Volumes/Test", **about):
        folder = self.box / "drive"
        folder.mkdir(exist_ok=True)
        with mock.patch.object(backup, "disk_free", lambda folder: 80.0):
            return backup.copy_out(self.copies, folder, lambda folder: (Path(mount), {"Internal": False, **about}))

    def test_only_an_external_drive_will_do(self):
        backup.make(self.source, self.copies)
        for mount, inside in (("/", False), ("/Volumes/Test", True), ("/Users/x/Library/CloudStorage/Drive", False)):
            with self.assertRaisesRegex(backup.Bad, "external"):
                self.out(mount, Internal=inside)

    def test_copies_everything_and_compares(self):
        name = backup.make(self.source, self.copies)
        place, _ = self.out()
        self.assertEqual(backup.files(place), backup.files(self.copies / name))
        self.assertEqual(backup.finished(place.parent), [name])

    def test_a_difference_leaves_nothing_behind(self):
        backup.make(self.source, self.copies)
        with mock.patch.object(backup, "digest", side_effect=iter("abcdefgh")), self.assertRaisesRegex(backup.Bad, "differs"):
            self.out()
        self.assertEqual(list((self.box / "drive/T3 backup").iterdir()), [])


class Message(Case):
    def test_goes_to_the_receptionist(self):
        send = mock.Mock(return_value=mock.Mock(returncode=0))
        import guard
        with mock.patch.object(guard, "receiver", return_value="thread-1") as find, mock.patch.object(backup, "SOURCE", self.source):
            self.assertIsNone(backup.tell("It failed.", send))
        self.assertIsNone(find.call_args[0][1])
        self.assertEqual(send.call_args[0][0][1:4], ["thread", "send", "thread-1"])
        self.assertIn("not from the user", send.call_args[0][0][4])


class Limits(unittest.TestCase):
    def read(self, machine):
        code = "import json, sys; sys.path.insert(0, sys.argv[1]); import backup; print(json.dumps(backup.LIMITS))"
        env = {**{key: value for key, value in os.environ.items() if key != "MACHINE_LIMITS"}, "AGENT_MACHINE": machine}
        return json.loads(subprocess.run([sys.executable, "-B", "-c", code, str(SERVICE)], capture_output=True, text=True, env=env, check=True).stdout)

    def test_every_mac_has_its_own(self):
        self.assertEqual([self.read(name)["low_disk_gb"] for name in ("a298", "tanyawats-macbook-pro", "unknown")], [11, 7, 11])
        self.assertEqual([self.read(name)["tell"] for name in ("a298", "tanyawats-macbook-pro")], ["Receptionist", "MacBook harness guy"])


class Install(unittest.TestCase):
    def test_an_unknown_word_changes_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            done = subprocess.run([str(SERVICE / "install.sh"), "--what"], capture_output=True, text=True, env={**os.environ, "HOME": home})
            self.assertEqual((done.returncode, os.listdir(home)), (2, []))


if __name__ == "__main__":
    unittest.main()
