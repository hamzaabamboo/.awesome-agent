import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / name) for name in ("services/needs-you", "services/keep-going")]
import phone

os.environ["TZ"] = "Asia/Tokyo"
time.tzset()
NOW = datetime(2026, 12, 27, 2, 0, tzinfo=timezone(timedelta(hours=9)))


def ago(hours):
    return (NOW - timedelta(hours=hours)).isoformat()


def request(asked, state, **more):
    return {"asked": asked, "state": state, "when": ago(1), "who": "", "thread": "", "environment": "here", "result": "", "checked": "opened it myself", **more}


def session(thread, title, running=False, private=False):
    return {"thread": thread, "title": title, "running": running, "private": private}


def ask(thread, who, question="May I print it?", private=False):
    return {"thread": thread, "who": who, "question": question, "private": private, "link": f"https://app.t3.codes/threads/here/{thread}"}


class Phone(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.board = self.folder / "board.json"
        self.state, self.calls, self.online = {}, [], True
        patch = mock.patch.object(phone, "small", lambda path: Path(path).name)
        patch.start()
        self.addCleanup(patch.stop)

    def show(self, *items, sessions=(), asks=(), now=NOW, updated=None, without=()):
        self.board.write_text(json.dumps({"updated": updated or ago(0.1), "items": items}))

        def call(verb, content):
            if self.online:
                self.calls.append((verb, content))
            return self.online
        return phone.show(self.state, now, call, lambda _: None, {each["thread"]: each for each in sessions}, list(asks), "here", without, self.board)

    def text(self, title):
        return next((block["description"] for block in self.calls[-1][1]["embeds"] if block.get("title", "").startswith(title)), "")

    def test_the_sessions_on_this_mac_decide_who_works(self):
        self.show(request("New shop", "working", thread="a"), request("Old mail", "working", thread="b"), request("Far away", "working", thread="z", environment="there"),
                  request("Letters", "working", thread="c"), sessions=[session("a", "Shop guy", True), session("b", "Mail guy"), session("c", "Letter guy"), session("d", "PC guy", True)],
                  asks=[ask("c", "Letter guy")])
        self.assertEqual(self.text("Working now (3)"), "• **New shop**\n• **Far away**\n• **PC guy**")
        self.assertEqual(self.text("Not finished"), "• **Old mail**")
        self.assertIn("**[Letter guy](https://app.t3.codes/threads/here/c)** · May I print it?", self.text("Questions"))

    def test_done_since_yesterday_and_what_nobody_checked(self):
        self.show(request("Hat", "done", result="Print sheets are ready."), request("Bag", "done", checked=None, when=ago(2)), request("Long ago", "done", when=ago(60)))
        self.assertEqual(self.text("Done today and yesterday (2)"), "• **Hat** · Print sheets are ready\n• **Bag** · *not checked yet*")

    def test_errands_by_date_also_when_the_session_asks_something_else(self):
        self.show(request("Try it", "needs_you", thread="a"), request("Pay", "needs_you", due="2026-12-31"), request("Call", "needs_you", due="2026-12-27"), request("Bill", "needs_you", due="2026-12-20"), request("Post", "needs_you", thread="a", due="2026-12-28"),
                  sessions=[session("a", "Shop guy")], asks=[ask("a", "Shop guy")])
        self.assertEqual(self.text("Only you"), "• **Bill** · **overdue**\n• **Call** · **today**\n• **Post** · by 28 Dec\n• **Pay** · by 31 Dec")

    def test_a_company_session_leaves_only_its_name(self):
        firm = session("f", "Firm guy", True, private=True)
        self.show(request("Secret plan", "working", thread="f", result="Secret result"), request("Secret button", "needs_you", who="Firm guy", due="2026-12-28"),
                  sessions=[firm], asks=[ask("f", "Firm guy", "Secret question?", private=True)])
        self.assertNotIn("Secret", json.dumps(self.calls))
        self.assertEqual(self.text("Working now"), "• 🔒 **Firm guy**")

    def test_no_paths_and_only_public_links(self):
        for link, shown in {"https://x.jp/a": True, "http://x.jp": False, "http://pixel.lan/": False, "https://192.168.3.2/": False, "https://nas.local": False, "/Users/me/a.pdf": False, None: False}.items():
            self.show(request(f"Shop {link and len(link)}", "done", result="Saved as ~/.config/shop/key.txt and /Users/me/a.pdf.", link=link))
            self.assertEqual("](" in self.text("Done"), shown, link)
            self.assertIn("Saved as key.txt and a.pdf", self.text("Done"))

    def test_eight_lines_a_list_and_all_of_it_fits_one_message(self):
        many = [request(f"Request number {number} with a long name {'x' * 60}", state, result="word " * 80, link=f"https://x.jp/{'a' * 60}{number}", thread="", environment="there", when=ago(number / 10))
                for state in ("done", "working", "needs_you") for number in range(20)]
        self.show(*many, asks=[ask(str(number), "Guy", "why " * 90) for number in range(12)])
        blocks = self.calls[-1][1]["embeds"]
        self.assertLessEqual(sum(len(block.get("title", "")) + len(block.get("description", "")) + len(block.get("footer", {}).get("text", "")) for block in blocks), 6000)
        self.assertEqual(self.text("Done").count("•"), 8)
        self.assertTrue(self.text("Done").endswith("and 12 more"))

    def test_pictures_of_the_newest_four_without_company_and_the_named_sessions(self):
        def pictured(name, **more):
            path = self.folder / f"{name}.png"
            path.write_text(name)
            return request(name, "done", picture=str(path), **more)
        self.show(pictured("firm", thread="f"), pictured("photos", who="Photo guy"), *(pictured(f"p{number}", when=ago(2 + number)) for number in range(5)),
                  request("gone", "done", picture="/nowhere.png"), sessions=[session("f", "Firm guy", private=True)], without=["Photo guy"])
        self.assertEqual([file["data"] for file in self.calls[-1][1]["files"]], ["p0.png", "p1.png", "p2.png", "p3.png"])
        pictures = [block["image"]["url"] for block in self.calls[-1][1]["embeds"] if "image" in block]
        self.assertEqual(pictures, [f"attachment://{number}.jpg" for number in range(1, 5)])

    def test_it_is_sent_only_when_something_changed(self):
        self.assertEqual(self.show(request("Hat", "done")), "phone")
        self.assertIsNone(self.show(request("Hat", "done"), now=NOW + timedelta(minutes=30)))
        self.online = False
        self.assertEqual(self.show(request("Bag", "done")), "phone later")
        self.online = True
        self.assertEqual(self.show(request("Bag", "done")), "phone")
        self.assertEqual([verb for verb, _ in self.calls], ["board", "board"])

    def test_an_old_list_says_so_and_no_list_sends_nothing(self):
        self.show(request("Hat", "done"), sessions=[session("a", "Shop guy", True)], updated=ago(3))
        self.assertIn("from 23:00", self.calls[-1][1]["embeds"][0]["description"])
        self.board.unlink()
        self.assertIsNone(phone.show({}, NOW, None, None, {}, [], "here", (), self.board))


if __name__ == "__main__":
    unittest.main()
