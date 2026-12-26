import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / "services/receptionist/board.py"


class Board(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.file, self.picture = self.folder / "board.json", self.folder / "page.png"
        self.picture.write_bytes(b"x")

    def set(self, *arguments):
        done = subprocess.run([sys.executable, "-B", TOOL, "set", *arguments], capture_output=True, text=True, env={**os.environ, "RECEPTIONIST_BOARD": str(self.file)})
        return done.returncode, done.stderr

    def items(self):
        return json.loads(self.file.read_text())["items"]

    def test_done_needs_an_own_look(self):
        self.assertEqual(self.set("Voice pack", "state=working", "result=Being made.")[0], 0)
        for checked in ((), ("checked=yes",), ("checked=The session reported that all 54 sounds are ready",)):
            code, words = self.set("Voice pack", "state=done", "result=54 sounds are ready.", *checked)
            self.assertEqual((code, self.items()[0]["state"]), (1, "working"), checked)
            self.assertIn("done needs checked", words)
        self.assertEqual(self.set("Voice pack", "state=done", "result=Ready.", "checked=Played all 54 sounds from the ZIP")[0], 0)

    def test_a_question_for_a_yes_shows_its_content(self):
        self.assertIn("needs shows", self.set("Fixes for six projects", "state=needs_you", "result=Publish them?")[1])
        self.assertEqual(self.set("Fixes for six projects", "state=needs_you", "result=Publish them?", f"shows={self.picture}")[0], 0)
        self.assertEqual(self.set("Pay the December bill", "state=needs_you", "result=Due on the 31st.")[0], 0)

    def test_reopened_work_loses_its_check(self):
        self.set("Detection", "state=done", "result=Works.", "checked=Opened the page and pressed both buttons")
        self.set("Detection", "state=working", "result=Fails in the replay.")
        self.assertNotIn("checked", self.items()[0])
        self.assertEqual(self.set("Detection", "state=done", "result=Works.")[0], 1)

    def test_one_line_for_each_request(self):
        for result in ("Started.", "Half way."):
            self.set("Home page", "state=working", f"result={result}")
        self.assertEqual([item["result"] for item in self.items()], ["Half way."])


if __name__ == "__main__":
    unittest.main()
