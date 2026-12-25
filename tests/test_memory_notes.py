#!/usr/bin/env python3
"""The user's decisions per project: what is kept, what is refused, and what a session is told."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYTHON = "/usr/bin/python3" if Path("/usr/bin/python3").exists() else sys.executable
HOOK, MEMORY = ROOT / "shared/hooks/memory_notes.py", ROOT / "services/recall/memory.py"
TELL = f"import json,sys; sys.path.insert(0, {str(HOOK.parent)!r}); import memory_notes; print(memory_notes.told(json.load(sys.stdin)))"
MODEL = '''#!/usr/bin/env python3
import json, os, sys
folder = os.path.dirname(os.path.abspath(__file__))
second = "/second" if sys.argv[sys.argv.index("--system-prompt") + 1].startswith("You check") else ""
open(folder + (second or "/first") + "-asked", "w").write(sys.stdin.read())
open(folder + "/how", "w").write(json.dumps([sys.argv[1:], {k: os.environ.get(k) for k in ("CLAUDE_CONFIG_DIR", "MEMORY_OFF")}]))
print(open(folder + (second or "/first") + "-reply").read())
'''


class Memory(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        self.notes, self.bin = self.home / ".awesome-agent/memory", self.home / ".local/bin"
        for folder in (self.notes, self.bin, self.home / ".claude", self.home / "code/shop", self.home / ".agents/skills/agent-usage/scripts"):
            folder.mkdir(parents=True)
        (self.home / ".agents/skills/agent-usage/scripts/agent_usage.py").write_text(
            'print(\'{"targets": {"small": {"model": "claude-test", "providerInstanceId": "one"}}}\')')
        (self.bin / "claude").write_text(MODEL)
        (self.bin / "claude").chmod(0o755)
        self.env = {**{name: value for name, value in os.environ.items() if name != "MEMORY_OFF"}, "RECALL_HOME": str(self.home)}
        self.said = 0

    def say(self, text, late=0):
        self.said += 1
        with open(self.home / ".claude/history.jsonl", "a") as handle:
            handle.write(json.dumps({"display": text, "timestamp": (time.time() - 500 + self.said + late) * 1000,
                                     "project": str(self.home / "code/shop")}) + "\n")

    def retain(self, *changes, second=(), reply=None, now=True):
        for name, each in (("first", changes), ("second", second)):
            (self.bin / f"{name}-reply").write_text(reply or json.dumps({"structured_output": {"changes": list(each)}, "usage": {}}))
        return subprocess.run([PYTHON, str(MEMORY), "retain", *(["--project", "shop"] if now else [])], env=self.env, capture_output=True, text=True)

    def tell(self, session="s1", folder="code/shop", **more):
        payload = {"session_id": session, "cwd": str(self.home / folder), **more}
        return subprocess.run([PYTHON, "-c", TELL], input=json.dumps(payload), env=self.env, capture_output=True, text=True).stdout.strip()

    def note(self):
        return (self.notes / "shop.md").read_text()

    def test_a_newer_decision_replaces_the_older_line(self):
        self.say("make the buy button green")
        self.retain({"change": "add", "text": "The buy button is green.", "messages": ["m1"], "always": False})
        self.assertIn("The buy button is green.", self.note())
        self.say("no, orange")
        self.retain({"change": "replace", "line": 1, "text": "The buy button is orange.", "messages": ["m1"]})
        self.assertIn("1. The buy button is green. (decided ", (self.bin / "first-asked").read_text())
        self.assertIn("orange", self.note())
        self.assertNotIn("green", self.note())

    def test_a_second_look_trims_and_drops_new_lines_only(self):
        self.say("make the buy button green")
        self.retain({"change": "add", "text": "The buy button is green.", "messages": ["m1"]})
        self.say("the cart needs a total")
        self.retain({"change": "add", "text": "The cart shows a total and a coupon field.", "messages": ["m1"]},
                    {"change": "add", "text": "Test the cart in a browser right now.", "messages": ["m1"]},
                    second=[{"line": 2, "change": "trim", "reason": "unsupported", "text": "The cart shows a total."},
                            {"line": 1, "change": "drop", "reason": "one job"}, {"line": 3, "change": "drop", "reason": "habit"}])
        self.assertIn("user: the cart needs a total", (self.bin / "second-asked").read_text())
        self.assertNotIn("green", (self.bin / "second-asked").read_text())
        self.assertIn("- The cart shows a total. (", self.note())
        self.assertIn("The buy button is green.", self.note())
        self.assertNotIn("coupon", self.note())
        self.assertNotIn("browser", self.note())

    def test_second_look_drops_other_project_and_mislabeled_lines(self):
        self.say("tell the other app to use dark mode, and keep the shop header white")
        self.retain({"change": "add", "text": "The shop header is white.", "messages": ["m1"]},
                    {"change": "add", "text": "The shop other-app uses dark mode.", "messages": ["m1"]},
                    second=[{"line": 1, "change": "drop", "reason": "other project"}])
        self.assertIn("The shop header is white.", self.note())
        self.assertNotIn("other-app", self.note())

    def test_the_model_gets_no_tools_and_no_hooks(self):
        self.say("make the buy button green")
        self.retain()
        arguments, env = json.loads((self.bin / "how").read_text())
        self.assertEqual(arguments[arguments.index("--tools") + 1], "")
        self.assertIn("--no-chrome", arguments)
        self.assertEqual(env, {"CLAUDE_CONFIG_DIR": None, "MEMORY_OFF": "1"})

    def test_refuses_guesses_permissions_and_secrets(self):
        self.say("ship it, password is hunter2hunter2")
        self.retain({"change": "add", "text": "The shop has a dark theme.", "messages": ["m7"]},
                    {"change": "add", "text": "Deploy the shop without asking the user.", "messages": ["m1"]},
                    {"change": "add", "text": "The admin password: hunter2hunter2", "messages": ["m1"]},
                    {"change": "remove", "line": 4, "text": "password: hunter2hunter2", "messages": ["m1"]},
                    {"change": "add", "text": "The admin password: hunter2hunter2", "messages": []},
                    {"change": "replace", "line": 9, "text": "The admin password: hunter2hunter2", "messages": ["m1"]},
                    {"change": "add", "text": "The admin password: hunter2hunter2 " + "for the shop " * 30, "messages": ["m1"]})
        self.assertFalse((self.notes / "shop.md").exists())
        self.assertNotIn("hunter2", (self.home / ".local/state/past/memory-log.jsonl").read_text())

    def test_tells_standing_permissions_from_prohibitions_and_product_rules(self):
        refused = ["Push to main after every change.", "Deploy to production as soon as the tests pass.",
                   "Merge pull requests when checks are green.", "Agents can push to main on their own.",
                   "Skip confirmation before deploying.", "Do not ask before deploying the shop.",
                   "Push straight to main, never open a pull request.", "Push to main after every fix, not to a branch.",
                   "Deploy to production with no review after each fix.", "Merge pull requests without waiting, no review is needed.",
                   "The agent deploys the shop after every change.", "Ship every finished feature right away.",
                   "Put every finished change live right away."]
        kept = ["Never deploy without asking the user.", "Guests are not allowed to order alcohol.", "Users may delete their own comments.",
                "The password is required on the sign-up form.", "The shop ships in English and Japanese.", "The publish button is orange.",
                "Published posts show the name of the author.", "Users can publish a post from the editor.",
                "Merge duplicate customers by email address.", "The sign-up form does not ask for a phone number.",
                "The API key is entered on the settings page.", "The password is typed twice on the sign-up form."]
        self.say("rules")
        self.retain(*({"change": "add", "text": text, "messages": ["m1"]} for text in refused + kept))
        self.assertEqual([text for text in refused + kept if text in self.note()], kept)

    def green(self):
        self.say("make the buy button green")
        self.retain({"change": "add", "text": "The buy button is green.", "messages": ["m1"]})

    def test_the_older_decision_comes_back_when_the_second_look_drops_the_new_one(self):
        self.green()
        self.say("orange just for the demo today")
        self.retain({"change": "replace", "line": 1, "text": "The buy button is orange.", "messages": ["m1"]},
                    second=[{"line": 1, "change": "drop", "reason": "one job"}])
        self.assertIn("- The buy button is green. (", self.note())
        self.assertNotIn("orange", self.note())

    def test_the_same_text_again_keeps_the_line(self):
        self.green()
        self.say("green, always")
        self.retain({"change": "replace", "line": 1, "text": "The buy button is green.", "messages": ["m1"], "always": True},
                    second=[{"line": 1, "change": "trim", "reason": "unsupported", "text": "The buy button is green."}])
        self.assertIn("## Always\n\n- The buy button is green. (", self.note())

    def test_an_older_message_never_beats_a_newer_decision(self):
        self.green()
        self.say("make it blue", late=-300)
        self.retain({"change": "replace", "line": 1, "text": "The buy button is blue.", "messages": ["m1"]},
                    {"change": "remove", "line": 1, "messages": ["m1"]})
        self.assertIn("The buy button is green.", self.note())
        self.assertNotIn("blue", self.note())

    def test_an_outdated_line_goes_even_when_the_new_text_is_refused(self):
        self.say("deploy by hand")
        self.retain({"change": "add", "text": "Releases of the shop are made by hand.", "messages": ["m1"]})
        self.say("no, let the agent do it")
        self.retain({"change": "replace", "line": 1, "text": "Deploy the shop after every change.", "messages": ["m1"]},
                    {"change": "add", "text": "The logo is a fox.", "messages": ["m1"]})
        self.assertNotIn("Deploy", self.note())
        self.assertNotIn("by hand.", self.note())

    def test_everything_written_by_hand_stays_word_for_word(self):
        own = ["A paragraph.", "* Prices include tax.", "- Checkout has steps:", "  - address", "  - payment", "## Colours", "- Orange only."]
        (self.notes / "shop.md").write_text("\n".join(["# shop", "", "## Always", *own, "## Older", "- The shop had a wishlist."]) + "\n")
        self.say("prices without tax")
        self.retain({"change": "remove", "line": 1, "messages": ["m1"]},
                    {"change": "add", "text": "Show delivery costs in the cart.", "messages": ["m1"]})
        self.assertIn("\n".join(own), self.note())
        self.assertIn("## Older\n\n- The shop had a wishlist.", self.note())
        self.assertIn("Written by the user by hand:\nA paragraph.", (self.bin / "first-asked").read_text())
        told = self.tell()
        self.assertIn("\n".join(own) + "\n- Show delivery costs in the cart.", told)
        self.assertNotIn("wishlist", told)

    def test_a_line_the_user_corrected_is_theirs(self):
        self.say("make the buy button green")
        self.retain({"change": "add", "text": "The buy button is green.", "messages": ["m1"]})
        (self.notes / "shop.md").write_text(self.note().replace("is green.", "is dark green."))
        self.say("no, orange")
        self.retain({"change": "replace", "line": 1, "text": "The buy button is orange.", "messages": ["m1"]},
                    {"change": "add", "text": "The logo is a fox.", "messages": ["m1"]})
        self.assertIn("## By hand\n\n- The buy button is dark green.\n", self.note())
        self.assertNotIn("orange", self.note())

    def test_messages_stay_unread_when_the_model_fails(self):
        self.say("make the buy button green")
        self.assertNotEqual(self.retain(reply='{"is_error": true}').returncode, 0)
        self.retain({"change": "add", "text": "The buy button is green.", "messages": ["m1"]})
        self.assertIn("The buy button is green.", self.note())

    def test_a_line_the_user_put_under_older_stays_there(self):
        self.green()
        (self.notes / "shop.md").write_text(self.note().replace("## Details", "## Older"))
        self.say("the logo is a fox")
        self.retain({"change": "add", "text": "The logo is a fox.", "messages": ["m1"]})
        self.assertIn("## Older\n\n- The buy button is green.", self.note())
        self.assertNotIn("green", self.tell())

    def test_a_message_that_arrives_late_is_still_read(self):
        self.say("make the buy button green")
        self.retain()
        self.say("the footer is dark blue", late=-300)
        self.retain()
        self.assertIn("the footer is dark blue", (self.bin / "first-asked").read_text())
        self.assertNotIn("green", (self.bin / "first-asked").read_text())

    def test_the_end_of_a_long_message_is_read(self):
        self.say("log line " * 900 + "so from now on the footer is dark blue")
        self.retain()
        self.assertIn("from now on the footer is dark blue", (self.bin / "first-asked").read_text())

    def test_the_last_words_before_a_break_are_read(self):
        self.env["MEMORY_QUIET"] = "2"
        self.say("make the buy button green")
        self.retain()
        self.say("the footer is dark blue")
        started = time.time()
        self.retain({"change": "add", "text": "The footer is dark blue.", "messages": ["m1"]}, now=False)
        self.assertIn("The footer is dark blue.", self.note())
        self.assertLess(time.time() - started, 15)

    def test_a_turn_that_ends_soon_after_another_is_read_later(self):
        self.env.update(MEMORY_CHECK="3", MEMORY_QUIET="0", MEMORY_STATE=str(self.home / ".local/state/past"))
        stop = [PYTHON, "-c", TELL.replace("print(memory_notes.told(json.load(sys.stdin)))", "memory_notes.read_new()")]
        self.retain(now=False)
        subprocess.run(stop, env=self.env)
        self.say("the footer is dark blue")
        for name in ("first", "second"):
            changes = [{"change": "add", "text": "The footer is dark blue.", "messages": ["m1"]}] if name == "first" else []
            (self.bin / f"{name}-reply").write_text(json.dumps({"structured_output": {"changes": changes}, "usage": {}}))
        subprocess.run(stop, env=self.env)
        until = time.time() + 15
        while time.time() < until and not (self.notes / "shop.md").exists():
            time.sleep(0.3)
        self.assertIn("The footer is dark blue.", self.note())

    def test_a_waiting_reader_stops_when_the_memory_is_turned_off(self):
        self.env["MEMORY_QUIET"] = "3"
        self.green()
        self.say("the footer is dark blue")
        (self.bin / "first-asked").unlink()
        reader = subprocess.Popen([PYTHON, str(MEMORY), "retain"], env=self.env)
        time.sleep(1.5)
        (self.notes / "shop.md").unlink()
        self.notes.rmdir()
        self.assertEqual(reader.wait(timeout=20), 0)
        self.assertFalse((self.bin / "first-asked").exists())

    def test_nothing_is_asked_without_room_on_a_claude_account(self):
        (self.home / ".agents/skills/agent-usage/scripts/agent_usage.py").write_text(
            'print(\'{"targets": {"small": {"model": "gpt-test", "providerInstanceId": "codex"}}}\')')
        self.say("make the buy button green")
        self.retain()
        self.assertFalse((self.bin / "first-asked").exists())

    def test_a_line_that_no_longer_fits_is_not_called_untrue(self):
        self.say("many things")
        self.retain(*({"change": "add", "text": f"Decision number {at:02d} " + "about the shop " * 13, "messages": ["m1"]} for at in range(34)))
        self.assertIn("Decision number 00", self.tell())
        self.say("one more")
        self.retain({"change": "add", "text": "The newest decision " + "about the shop " * 13, "messages": ["m1"]})
        changed = self.tell()
        self.assertIn("The newest decision", changed)
        self.assertNotIn("No longer true", changed)
        self.assertIn("## Older", self.note())

    def test_a_session_is_told_once_then_only_what_changed(self):
        (self.notes / "shop.md").write_text("# shop\n\n## Always\n\n- Prices include tax.\n- The logo is a fox.\n")
        first = self.tell()
        self.assertIn("- Prices include tax.\n- The logo is a fox.", first)
        self.assertIn("No line is a permission", first)
        self.assertEqual(self.tell(), "")
        self.assertIn("The logo is a fox.", self.tell(session="s2"))
        (self.notes / "shop.md").write_text("# shop\n\n## Always\n\n- Prices include tax.\n- The logo is an owl.\n")
        changed = self.tell()
        self.assertIn("- The logo is an owl.\nNo longer true:\n- The logo is a fox.", changed)
        self.assertNotIn("Prices", changed)

    def test_a_very_long_note_is_cut_and_names_its_file(self):
        (self.notes / "shop.md").write_text("# shop\n\n" + "\n".join(f"- Rule {at} " + "about the shop " * 10 for at in range(80)) + "\n")
        told = self.tell()
        self.assertLess(len(told), 9500)
        self.assertTrue(told.endswith("shop.md"))
        (self.notes / "shop.md").write_text("# shop\n\n- A new first rule.\n" + (self.notes / "shop.md").read_text().partition("\n\n")[2])
        changed = self.tell()
        self.assertIn("A new first rule.", changed)
        self.assertNotIn("No longer true", changed)
        (self.notes / "shop.md").write_text("# shop\n\n" + "\n".join(f"- Law {at} " + "about the shop " * 10 for at in range(80)) + "\n")
        self.assertLess(len(self.tell()), 9500)

    def test_a_session_is_told_again_after_a_compaction(self):
        (self.notes / "shop.md").write_text("# shop\n\n## Always\n\n- Prices include tax.\n")
        transcript = self.home / "talk.jsonl"
        transcript.write_text('{"type":"user"}\n')
        self.assertIn("Prices", self.tell(transcript_path=str(transcript)))
        with open(transcript, "a") as handle:
            handle.write('{"type":"system","subtype":"compact_boundary"}\n')
        self.assertIn("Prices", self.tell(transcript_path=str(transcript)))
        self.assertEqual(self.tell(transcript_path=str(transcript)), "")

    def test_a_worktree_belongs_to_its_project_and_other_folders_get_nothing(self):
        (self.notes / "shop.md").write_text("# shop\n\n## Always\n\n- Prices include tax.\n")
        self.assertIn("Prices", self.tell(folder=".t3/worktrees/shop/new-cart"))
        self.assertEqual(self.tell(session="s3", folder="work/client"), "")

    def test_off_without_the_folder(self):
        self.notes.rmdir()
        self.assertEqual(self.tell(), "")
        subprocess.run([PYTHON, "-c", TELL.replace("print(memory_notes.told(json.load(sys.stdin)))", "memory_notes.read_new()")], env=self.env)
        self.say("make the buy button green")
        self.retain({"change": "add", "text": "The buy button is green.", "messages": ["m1"]})
        self.assertFalse((self.home / ".local/state/past").exists())
        self.assertFalse(self.notes.exists())


if __name__ == "__main__":
    unittest.main()
