#!/usr/bin/env python3
"""Memory and code search: what is indexed, what is hidden, and who may ask."""
import http.client
import json
import os
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SERVICE = Path(__file__).resolve().parent.parent / "services/recall"
PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
sys.path.insert(0, str(SERVICE))
import common  # noqa: E402
SECRET = "ghp_" + "a1B2c3D4e5" * 4
BOT_TOKEN = ".".join(("MTIz" + "NDU2" * 5, "Gx-9_a", "madeUp0" * 5 + "abc"))


class Recall(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.home = Path(cls.temp.name).resolve()
        cls.env = {**os.environ, "RECALL_HOME": str(cls.home), "RECALL_ORIGINS": "http://127.0.0.1:5744"}
        cls.history = cls.home / ".claude/history.jsonl"
        cls.history.parent.mkdir(parents=True)
        now = time.time()
        cls.say("code/shop", "use green for the buy button", now - 90 * 86400)
        cls.say("code/shop", "no, the buy button is orange", now - 86400)
        cls.say("code/shop", f"the deploy token is {SECRET} for the buy button", now - 2 * 86400)
        cls.say("work/client", "the client wants a purple buy button", now)
        cls.say("code/shop", "Delegated task \"button\" [completed] buy button built", now)
        cls.file("code/shop/src/price.ts", "export function formatPrice(yen: number) {\n  return `${yen}`;\n}\n", owner="me")
        cls.file("code/shop/src/cart.ts", "import { formatPrice } from './price';\nformatPrice(3);\n")
        cls.file("code/shop/notes.md", "formatPrice rounds up, says the undo hold reply note\n")
        cls.file("code/shop/src/queue.ts", "const hold = 4;\nfunction undo() {}\nconst reply = hold;\n")
        cls.file("code/shop/src/env.ts", f"const apiKey = \"{SECRET}\"; // formatKey\n")
        cls.file("code/copy/src/price.ts", "export function formatPrice(yen: number) {\n  return `${yen}`;\n}\n", owner="me")
        cls.file("code/theirs/src/price.ts", "export function formatPrice() {}\n", owner="stranger")
        cls.file("work/client/src/price.ts", "export function formatPrice() {}\n")
        (cls.home / "fun").mkdir()
        (cls.home / "fun/linked").symlink_to(cls.home / "work/client")
        cls.file("code/forked/src/mine.ts", "export const ownWork = 1;\n", owner="upstream")
        (cls.home / "code/forked/.git/logs").mkdir()
        (cls.home / "code/forked/.git/logs/HEAD").write_text("0 1 Me <me@x> 1 +0900\tclone: from x\n1 2 Me <me@x> 2 +0900\tcommit: mine\n")
        tree = cls.home / "code/theirs/.git/worktrees/side"
        tree.mkdir(parents=True)
        (tree / "commondir").write_text("../..\n")
        cls.file("code/theirs-side/src/price.ts", "export function formatPrice() {}\n")
        (cls.home / "code/theirs-side/.git").write_text(f"gitdir: {tree}\n")
        cls.run_tool("find_code.py", "--refresh")
        (cls.home / ".config/recall").mkdir(parents=True)
        (cls.home / ".config/recall/token").write_text("the-key\n")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.port = probe.getsockname()[1]
        cls.server = subprocess.Popen([PYTHON, SERVICE / "server.py", "--listen", str(cls.port)], env=cls.env)
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", cls.port), 1).close()
                break
            except OSError:
                time.sleep(0.05)

    @classmethod
    def tearDownClass(cls):
        cls.server.terminate()
        cls.server.wait()
        cls.temp.cleanup()

    @classmethod
    def say(cls, project, text, at):
        with open(cls.history, "a") as file:
            file.write(json.dumps({"display": text, "timestamp": at * 1000, "project": str(cls.home / project)}) + "\n")

    @classmethod
    def file(cls, path, text, owner=None):
        target = cls.home / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)
        if owner:
            git = cls.home / Path(*Path(path).parts[:2]) / ".git"
            git.mkdir()
            (git / "config").write_text(f'[remote "origin"]\n\turl = git@host:{owner}/repo.git\n')

    @classmethod
    def run_tool(cls, name, *args):
        return subprocess.run([PYTHON, SERVICE / name, *args], env=cls.env, capture_output=True, text=True, check=True).stdout

    def past(self, query):
        return json.loads(self.run_tool("past.py", query, "--json", "-n", "10"))["hits"]

    def code(self, query, *args):
        found = json.loads(self.run_tool("find_code.py", query, "--json", *args))["projects"]
        return [(group["project"], file) for group in found for file in group["files"]]

    def ask(self, path, method="GET", **headers):
        web = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Authorization": "Bearer the-key", "Host": f"127.0.0.1:{self.port}", **{k.title(): v for k, v in headers.items()}}
        web.request(method, path, headers={k: v for k, v in headers.items() if v is not None})
        reply = web.getresponse()
        body = reply.read()
        web.close()
        return reply, json.loads(body) if body else None

    def test_newest_decision_comes_first(self):
        self.assertEqual(self.past("buy button colour orange green")[0]["text"], "no, the buy button is orange")

    def test_memory_leaves_out_work_and_messages_from_agents(self):
        texts = " ".join(hit["text"] for hit in self.past("buy button"))
        self.assertIn("green", texts)
        self.assertNotIn("purple", texts)
        self.assertNotIn("Delegated", texts)

    def test_memory_never_stores_a_secret(self):
        self.assertIn("[redacted]", " ".join(hit["text"] for hit in self.past("deploy token")))
        stored = b"".join(path.read_bytes() for path in (self.home / ".local/state/past").iterdir())
        self.assertNotIn(SECRET.encode(), stored)

    def test_secrets_in_every_common_form(self):
        from common import redact, redact_code
        secret = "hunter2horse"
        for text in ("the password is: {}", "the password is {}, ok?", "**Password:** {}", "SECRET_KEY={}", "PRIVATE_KEY={}", "redis://:{}@host",
                     "postgres://me:{}@db/x", "passwordは {}", "パスワードは「{}」です", "https://hooks.slack.com/services/T0/B0/{}", "GOCSPX-{}12",
                     "`token`: `{}`", "OPENAI_API_KEY = {}", "run it with --password {} now", "set -gx SECRET_KEY {}", "password: ${}", '{{"password": "{}"}}', "dbPassword={}", "login: me / pass: {}"):
            self.assertNotIn(secret, redact(text.format(secret)), text)
        for text, kind in (("password: {}", ".yaml"), ("export API_KEY={}", ".sh"), ('const apiKey = "{}"', ".ts"), ("password='{}'", ".py"),
                           ("set -gx API_TOKEN {}", ".fish"), ("// password: {}", ".ts"), ('const apiKey =\n  "{}";', ".ts")):
            self.assertNotIn(secret, redact_code(text.format(secret), kind), text)
        self.assertNotIn("0123abcdef", redact_code('const DEEPGRAM_KEY = "' + "0123abcdef" * 4 + '"', ".ts"))
        self.assertNotIn("battery", redact('the password is "correct horse battery"'))
        for text in ("TOKEN USAGE IS TOO HIGH", "max_tokens: 8000", "pin the thread", "passed: 12 of 14", "compass: north", "pinned: yes"):
            self.assertEqual(redact(text), text)
        for text, kind in (("  token: string;", ".ts"), ("password: ${DB_PASSWORD}", ".yml"), ("def f(token: str):", ".py")):
            self.assertEqual(redact_code(text, kind), text)

    def test_discord_bot_tokens(self):
        from common import redact, redact_code
        for first in (BOT_TOKEN, "NDU2" * 6 + "Mg" + BOT_TOKEN[24:], "ODk" * 9 + BOT_TOKEN[24:]):
            for text in ("/discord:configure {}", "the bot is {}, restart it", "DISCORD={}", "\"{}\""):
                self.assertNotIn("madeUp0", redact(text.format(first)), text)
                self.assertNotIn(first[:20], redact(text.format(first)), text)
            self.assertNotIn("madeUp0", redact_code(f"const bot = '{first}';", ".ts"))
        self.assertEqual(redact("/discord:configure walnut-1\nnext line"), "/discord:configure [redacted]\nnext line")
        for text in ("MyVeryLongComponentNameHere.render.anotherLongNameOfAThing.x", "run `/discord:configure` first", "example.com.au", "1.2.3"):
            self.assertEqual(redact(text), text)

    def test_messages_stored_before_a_new_rule_are_cleaned_once(self):
        with tempfile.TemporaryDirectory() as folder:
            env = {**os.environ, "RECALL_HOME": folder}
            tool = "import sys; sys.path.insert(0, sys.argv[1]); import past; "
            old = tool + ("past.redact = lambda text: text; past.REDACTION = 0; db = past.connect()\n"
                          "with db:\n past.add(db, 1, 'shop', 't3', 'a', 'walnut /discord:configure ' + sys.argv[2])\n"
                          " past.add(db, 2, 'shop', 't3', 'b', 'the buy button is orange')\n")
            new = tool + "db = past.connect(); print(db.execute('select id, ref, text from item order by id').fetchall(), [hit['ref'] for hit in past.search(db, 'walnut')])"
            run = lambda code: subprocess.run([PYTHON, "-c", code, str(SERVICE), BOT_TOKEN], env=env, capture_output=True, text=True, check=True).stdout
            stored = lambda: b"".join(path.read_bytes() for path in (Path(folder) / ".local/state/past").iterdir())
            run(old)
            self.assertIn(BOT_TOKEN.encode(), stored())
            expected = "[(1, 'a', 'walnut /discord:configure [redacted]'), (2, 'b', 'the buy button is orange')] ['a']\n"
            self.assertEqual(run(new), expected)
            for part in BOT_TOKEN.split("."):
                self.assertNotIn(part.lower().encode(), stored().lower())
            self.assertEqual(run(new), expected)

    def test_a_key_over_many_lines_is_hidden_and_line_numbers_stay(self):
        self.file("code/shop/src/pem.ts", "const walnutKey = `-----BEGIN PRIVATE KEY-----\nMIIEwalnutsecret\n-----END PRIVATE KEY-----`;\nconst walnut = 2;\n")
        self.run_tool("find_code.py", "--refresh")
        lines = {line["line"]: line["text"] for line in self.code("walnut")[0][1]["lines"]}
        self.assertNotIn("MIIE", json.dumps(lines))
        self.assertEqual(lines[4], "const walnut = 2;")

    def test_cleaning_only_the_lines_shown_hides_the_same(self):
        key = "-----BEGIN RSA PRIVATE KEY-----"
        texts = ["password:\n\n\n  hunter2hunter2\nnext = 1\n", "password\nis\nhunter2hunter2\n", "set -g\n-x\nAPI_KEY\nhunter2hunter2\n",
                 f"a\n{key}\n" + "MIIEabcdef\n" * 40 + "-----END RSA PRIVATE KEY-----\nb = 2\n", f"a\r\n{key}\r\n" + "MIIEabcdef\r\n" * 40,
                 "const token =\n\n  // the one for tests\n  'abcdefgh12345678'\n", f"x = 1\nAuthorization: Bearer\n  {SECRET}\n"]
        for text in texts:
            for kind in (".ts", ".md", ".yaml"):
                whole = common.redact_code(text, kind).splitlines()
                for number in range(1, len(whole) + 1):
                    self.assertEqual(common.redact_lines(text, kind, [number]), {number: whole[number - 1]})
                self.assertEqual(list(common.redact_lines(text, kind, range(1, len(whole) + 1)).values()), whole)

    def test_a_huge_paste_does_not_stall_the_filter(self):
        from common import redact
        started = time.time()
        for text in ("a_b-c" * 12_000, "x" * 60_000, "token_" * 10_000, "pass " * 12_000):
            redact(text)
        self.assertLess(time.time() - started, 5)

    def test_short_messages_and_the_end_of_long_ones_are_found(self):
        self.say("code/shop", "use bun", time.time())
        self.say("code/shop", "log line " * 900 + "and call the shelf Quokka", time.time())
        self.say("code/shop", "ok", time.time())
        self.assertEqual(self.past("bun")[0]["text"], "use bun")
        found = self.past("shelf quokka")[0]["text"]
        self.assertIn("Quokka", found)
        self.assertLess(len(found), 800)
        self.assertEqual([hit["cut"] for hit in self.past("shelf quokka")[:1] + self.past("bun")[:1]], [True, False])
        self.assertEqual(self.past("ok"), [])

    def test_two_messages_that_start_alike_both_show_newest_first(self):
        start = "for the summer landing page please use the colour that we picked together last week, "
        self.say("code/shop", start + "which is lavender green", time.time() - 5 * 86400)
        self.say("code/shop", start + "which is lavender orange", time.time())
        self.assertEqual([hit["text"].split()[-1] for hit in self.past("lavender green")][:2], ["orange", "green"])

    def test_a_rewritten_history_loses_nothing(self):
        before = self.history.read_text()
        try:
            self.past("anything")
            self.history.write_text("")
            self.say("code/shop", "the gate is called Tapir", time.time())
            self.assertEqual(len(self.past("tapir")), 1)
        finally:
            self.history.write_text(before)

    def test_a_deleted_t3_thread_is_forgotten(self):
        data = self.home / ".t3/userdata"
        data.mkdir(parents=True)
        t3 = sqlite3.connect(data / "statev2.sqlite")
        t3.executescript("""create table projection_projects(project_id text, workspace_root text);
            create table orchestration_v2_projection_threads(thread_id text, project_id text, deleted_at text);
            create table orchestration_v2_projection_messages(thread_id text, message_id text, created_at text, role text, search_text text, payload_json text);
            insert into orchestration_v2_projection_threads values('t1', 'p1', null);
            insert into orchestration_v2_projection_messages values('t1', 'm1', '2026-12-01T10:00:00.000Z', 'user', 'the roof is Narwhal', '{"createdBy": "user"}');
            insert into orchestration_v2_projection_messages values('t1', 'm2', '2026-12-01T10:01:00.000Z', 'user', 'narwhal told by an agent', '{"createdBy": "agent"}');""")
        with t3:
            t3.execute("insert into projection_projects values('p1', ?)", (str(self.home / "code/shop"),))
        self.assertEqual([(hit["ref"], hit["thread"]) for hit in self.past("narwhal")], [("m1", "t1")])
        with t3:
            t3.execute("update orchestration_v2_projection_threads set deleted_at = '2026-12-02'")
        self.assertEqual(self.past("narwhal"), [])
        t3.close()

    def test_a_program_that_may_not_write_can_still_search(self):
        self.past("buy button")
        folder = self.home / ".local/state/past"
        with tempfile.TemporaryDirectory() as temp:
            os.chmod(folder / "index.sqlite", 0o400)
            os.chmod(folder, 0o500)
            try:
                done = subprocess.run([PYTHON, SERVICE / "past.py", "buy button", "--json"], env={**self.env, "TMPDIR": temp},
                                      capture_output=True, text=True, check=True)
            finally:
                os.chmod(folder, 0o700)
                os.chmod(folder / "index.sqlite", 0o600)
            self.assertTrue(json.loads(done.stdout)["hits"])
            self.assertEqual(os.listdir(temp), [])

    def test_a_damaged_line_does_not_stop_the_rest(self):
        with open(self.history, "a") as file:
            file.write('{"display": "no time given", "project": "x"}\nnull\n{"broken\n{"display": 5, "timestamp": 1, "project": null}\n')
        self.say("code/shop", "the walkway is called Pangolin", time.time())
        result = json.loads(self.run_tool("past.py", "pangolin", "--json"))
        self.assertEqual((len(result["hits"]), result["not_refreshed"]), (1, []))

    def test_codex_waits_for_a_session_it_does_not_know_yet(self):
        codex = self.home / ".codex"
        codex.mkdir()
        db = sqlite3.connect(codex / "state_5.sqlite")
        db.executescript("pragma journal_mode=wal; create table threads(id text, cwd text);")
        (codex / "history.jsonl").write_text(json.dumps({"session_id": "s1", "ts": time.time(), "text": "the lamp is Capybara"}) + "\n")
        self.assertEqual(self.past("capybara"), [])
        with db:
            db.execute("insert into threads values('s1', ?)", (str(self.home / "code/shop"),))
        self.assertEqual(len(self.past("capybara")), 1)
        db.close()

    def test_a_deleted_note_is_forgotten_and_one_from_elsewhere_never_stored(self):
        def note(folder, text):
            path = self.home / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(self.home / folder)) / "memory/fact.md"
            path.parent.mkdir(parents=True)
            path.write_text(text)
            return path
        kept, private = note("code/shop", "the door is Ocelot"), note("code-private/client", "the client is Ocelot")
        self.assertEqual([hit["ref"] for hit in self.past("ocelot")], [str(kept)])
        kept.unlink()
        private.unlink()
        self.assertEqual(self.past("ocelot"), [])

    def test_new_messages_are_found_at_once(self):
        self.assertEqual(self.past("zebra crossing"), [])
        self.say("code/shop", "add a zebra crossing icon", time.time())
        self.assertEqual(len(self.past("zebra crossing")), 1)

    def test_definition_comes_first_and_same_file_is_shown_once(self):
        first, *rest = self.code("formatPrice")
        self.assertTrue(first[1]["defines"])
        self.assertEqual(first[1]["path"], "src/price.ts")
        self.assertEqual(len(first[1]["also"]), 1)
        self.assertEqual([file["path"] for _, file in rest], ["src/cart.ts", "notes.md"])

    def test_start_of_a_name_finds_it(self):
        self.assertTrue(self.code("formatPri")[0][1]["defines"])

    def test_code_leaves_out_work_strangers_and_links(self):
        self.assertEqual({project for project, _ in self.code("formatPrice")} - {"shop", "copy"}, set())

    def test_words_with_signs_in_them(self):
        self.file("code/shop/src/buy-button.ts", "export const label = 'Buy';\n")
        self.run_tool("find_code.py", "--refresh")
        self.assertIn("src/price.ts", [file["path"] for _, file in self.code("price.ts")])
        self.assertIn("src/buy-button.ts", [file["path"] for _, file in self.code("buy-button")])

    def test_a_call_is_not_a_definition(self):
        folder = self.home / "fun/calls"
        folder.mkdir()
        (folder / "helper.ts").write_text("export function withLock(run: () => void) {\n  run();\n}\n")
        os.utime(folder / "helper.ts", (1, 1))
        for index in range(8):
            (folder / f"use{index}.ts").write_text(f"withLock(() => {{\n  go({index});\n}});\nconst mock = {{\n  withLock: (run) => run(),\n}};\n")
        self.run_tool("find_code.py", "--refresh")
        self.assertEqual([file["path"] for _, file in self.code("withLock") if file["defines"]], ["helper.ts"])

    def test_code_includes_a_fork_someone_worked_in(self):
        self.assertEqual([project for project, _ in self.code("ownWork")], ["forked"])

    def test_a_definition_is_found_behind_hundreds_of_newer_uses(self):
        folder = self.home / "fun/many"
        folder.mkdir()
        (folder / "define.ts").write_text("export const useThing = 1;\n")
        os.utime(folder / "define.ts", (1, 1))
        for index in range(300):
            (folder / f"use{index}.ts").write_text(f"useThing({index});\n")
        self.run_tool("find_code.py", "--refresh")
        self.assertEqual(self.code("useThing")[0][1]["path"], "define.ts")

    def test_the_exact_name_is_found_behind_hundreds_of_longer_ones(self):
        folder = self.home / "fun/longer"
        folder.mkdir()
        (folder / "exact.ts").write_text("export const panel = 1;\n")
        os.utime(folder / "exact.ts", (1, 1))
        for index in range(300):
            (folder / f"part{index}.ts").write_text(f"export const panelPart{index} = {index};\n")
        self.run_tool("find_code.py", "--refresh")
        self.assertEqual(self.code("panel")[0][1]["path"], "exact.ts")

    def test_saved_web_pages_are_not_code(self):
        folder = self.home / "fun/saved"
        folder.mkdir()
        (folder / "read.py").write_text("platypus = 1\n")
        for index in range(501):
            (folder / f"page{index}.html").write_text("<p>platypus</p>")
        self.file("code/shop/index.html", "<p>platypus</p>\n")
        self.run_tool("find_code.py", "--refresh")
        self.assertEqual({file["path"] for _, file in self.code("platypus")}, {"read.py", "index.html"})

    def test_an_old_index_says_so_and_catches_up(self):
        (self.home / "code/shop/src/late.ts").write_text("const armadillo = 1;\n")
        with sqlite3.connect(self.home / ".local/state/past/code.sqlite") as db:
            db.execute("update state set value = value - 7000 where key = 'refreshed'")
        self.assertIn("read in now", self.run_tool("find_code.py", "armadillo"))
        for _ in range(100):
            if self.code("armadillo"):
                break
            time.sleep(0.1)
        self.assertEqual(len(self.code("armadillo")), 1)

    def test_code_ranks_above_notes(self):
        self.assertEqual([file["path"] for _, file in self.code("undo hold reply")], ["src/queue.ts", "notes.md"])

    def test_code_hides_secrets(self):
        lines = json.dumps(self.code("formatKey"))
        self.assertIn("redacted", lines)
        self.assertNotIn(SECRET, lines)

    def test_refresh_follows_changes(self):
        target = self.home / "code/shop/src/temporary.ts"
        target.write_text("const walrus = 1;\n")
        self.run_tool("find_code.py", "--refresh")
        self.assertEqual(len(self.code("walrus")), 1)
        target.unlink()
        self.run_tool("find_code.py", "--refresh")
        self.assertEqual(self.code("walrus"), [])

    def test_agents_can_use_both_tools(self):
        asked = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
                 {"jsonrpc": "2.0", "method": "notifications/initialized"},
                 {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
                 {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "recall", "arguments": {"query": "buy button"}}},
                 {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "find_code", "arguments": {"query": "formatPrice"}}},
                 {"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "find_code", "arguments": {}}},
                 {"jsonrpc": "2.0", "id": 6, "method": "resources/list"}]
        done = subprocess.run([PYTHON, SERVICE / "server.py"], env=self.env, capture_output=True, text=True, check=True,
                              input="\n".join(map(json.dumps, asked)) + "\nnot json\n")
        replies = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([reply["id"] for reply in replies], [1, 2, 3, 4, 5, 6, None])
        self.assertEqual(replies[0]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual([tool["name"] for tool in replies[1]["result"]["tools"]], ["recall", "find_code"])
        self.assertIn("orange", replies[2]["result"]["content"][0]["text"])
        self.assertIn("src/price.ts (defines it)", replies[3]["result"]["content"][0]["text"])
        self.assertEqual([reply["error"]["code"] for reply in replies[4:]], [-32602, -32601, -32700])

    def test_the_page_gets_answers(self):
        reply, found = self.ask("/recall?q=buy%20button", origin="t3code://app")
        self.assertEqual((reply.status, reply.headers["Access-Control-Allow-Origin"]), (200, "t3code://app"))
        self.assertTrue(found["hits"])
        self.assertEqual(self.ask("/code?q=formatPrice")[1]["files_found"], 4)
        self.assertEqual(self.ask("/code?q=")[0].status, 400)
        self.assertEqual(self.ask("/else?q=a")[0].status, 404)

    def test_the_page_reads_the_list_of_requests(self):
        self.assertEqual(self.ask("/board")[0].status, 404)
        path = Path(self.env["RECALL_HOME"]) / ".local/state/receptionist/board.json"
        path.parent.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, path.parent)
        path.write_text('{"updated": "2026-12-27T00:50:05+09:00", "items": [{"asked": "Shop", "link": null, "due": ""}]}')
        self.assertEqual(self.ask("/board")[1]["items"], [{"asked": "Shop", "due": ""}])
        self.assertEqual(self.ask("/board", authorization=None)[0].status, 401)

    def test_the_packaged_app_sends_no_origin_and_still_may_read(self):
        for method, status in (("GET", 200), ("OPTIONS", 204)):
            reply, _ = self.ask("/recall?q=buy", method)
            self.assertEqual((reply.status, reply.headers["Access-Control-Allow-Origin"]), (status, "t3code://app"))

    def test_the_browser_check_before_a_request(self):
        reply, _ = self.ask("/recall", "OPTIONS", origin="t3code://app", authorization=None)
        self.assertEqual((reply.status, reply.headers["Access-Control-Allow-Headers"]), (204, "authorization"))

    def test_nobody_else_gets_answers(self):
        for status, headers in ((401, {"authorization": None}), (401, {"authorization": "Bearer wrong"}),
                                (401, {"authorization": None, "origin": "t3code://app"}), (403, {"origin": "https://evil.example"}),
                                (403, {"origin": "null"}), (403, {"host": "evil.example"})):
            reply, body = self.ask("/recall?q=buy", **headers)
            self.assertEqual((reply.status, body), (status, None), headers)
            foreign = headers.get("origin") not in (None, "t3code://app")
            self.assertEqual(reply.headers["Access-Control-Allow-Origin"], None if foreign else "t3code://app")
        self.assertEqual(self.ask("/recall?q=buy", "POST")[0].status, 405)

    def test_one_request_per_process(self):
        request = b"GET /recall?q=buy HTTP/1.1\r\nHost: 127.0.0.1:5746\r\nAuthorization: Bearer the-key\r\n\r\n"
        done = subprocess.run([PYTHON, SERVICE / "server.py", "--once"], env=self.env, capture_output=True, input=request, check=True)
        self.assertTrue(done.stdout.startswith(b"HTTP/1.1 200 OK\r\n"))
        self.assertEqual(done.stderr, b"")


if __name__ == "__main__":
    unittest.main()
