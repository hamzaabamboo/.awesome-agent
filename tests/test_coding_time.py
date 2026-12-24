#!/usr/bin/env python3
"""When a finished turn sends working time, how often, and where it must never go."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

GATES = Path(__file__).resolve().parent.parent / "shared/hooks/agent_gates.py"
CLI = '#!/bin/sh\necho "$CLAUDE_CONFIG_DIR $*" >> "$HOME/sent"\n'


class CodingTime(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name).resolve()
        for folder in (".wakatime", ".claude", ".claude-two"):
            (self.home / folder).mkdir()
        (self.home / ".wakatime/wakatime-cli").write_text(CLI)
        (self.home / ".wakatime/wakatime-cli").chmod(0o755)
        self.server("https://time.example.org/api")
        self.env = {**{k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}, "HOME": str(self.home), "MEMORY_OFF": "1",
                    "AGENT_GATES_STATE": str(self.home / "state"), "CODING_TIME_SETTLE": "0"}

    def server(self, url):
        (self.home / ".wakatime.cfg").write_text(f"[settings]\n{f'api_url = {url}' if url else ''}\napi_key = made-up\n")

    def finish(self, mode="stop", **env):
        payload = {"session_id": "s", "hookEventName": "Stop", "last_assistant_message": "Done."}
        return subprocess.run([sys.executable, str(GATES), mode], input=json.dumps(payload), env={**self.env, **env}, capture_output=True, text=True)

    def sent(self, expected=1):
        log, end = self.home / "sent", time.time() + (5 if expected else 0.6)
        while time.time() < end and not (expected and log.exists() and len(log.read_text().splitlines()) >= expected):
            time.sleep(0.05)
        return log.read_text().splitlines() if log.exists() else []

    def test_every_agent_sends_when_a_turn_ends(self):
        for count, mode in enumerate(("stop", "agy"), 1):
            self.assertEqual(self.finish(mode, CODING_TIME_EVERY="0").stderr, "")
            lines = self.sent(count)
            self.assertEqual(len(lines), count)
            self.assertEqual(lines[-1], f"{self.home}/.claude --sync-ai-activity --plugin claude-wakatime/1.0 --heartbeat-rate-limit-seconds 0")

    def test_turns_close_together_share_one_later_run(self):
        self.finish()
        self.assertEqual(len(self.sent()), 1)
        for _ in range(3):
            self.finish(CODING_TIME_EVERY="2")
        self.assertEqual(len(self.sent(2)), 2)
        self.assertEqual(len(self.sent(0)), 2)

    def test_a_second_claude_login_is_left_out(self):
        self.finish(CLAUDE_CONFIG_DIR=str(self.home / ".claude-two"))
        self.assertEqual(self.sent(0), [])

    def test_nothing_goes_to_wakatime_com(self):
        for url in ("", "https://wakatime.com/api/v1", "https://api.wakatime.com/api/v1"):
            self.server(url)
            self.finish()
        self.assertEqual(self.sent(0), [])

    def test_a_computer_without_the_tracker_stays_quiet(self):
        (self.home / ".wakatime/wakatime-cli").unlink()
        result = self.finish()
        self.assertEqual((result.stdout, result.stderr, self.sent(0)), ("", "", []))


if __name__ == "__main__":
    unittest.main()
