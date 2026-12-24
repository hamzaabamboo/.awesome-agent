import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parents[1] / "shared/hooks/github_account.py"
spec = importlib.util.spec_from_file_location("github_account", HOOK)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

MINE = "export GH_TOKEN=$(gh auth token -u hamzaabamboo 2>/dev/null); "
REWRITE = "git -c url.git@gh-personal:.insteadOf=git@github.com: "
REMOTES = {
    "personal": "git@gh-personal:hamzaabamboo/a.git", "work-ssh": "git@github.com:hamproductions/a.git",
    "https": "https://github.com/hamzaabamboo/a.git", "gitlab": "git@gitlab.com:hamzaabamboo/a.git",
}
CASES = {
    "gh": [
        "gh run rerun 1 --failed", "cd /tmp; cd CODE/personal && gh api user", 'echo "$(gh api user)"', "x=$(gh pr list | head -1)",
        "printf '%s' 'a b'; echo \"runs: $(gh run list --commit \"$(git rev-parse main)\" --json id)\"", 'echo "`gh api user`"',
        "GH_TOKEN=$(gh auth token -u Tanyawat-Arsaga) gh api user", "cat a.txt | xargs -I{} gh run view {}", "bash -c 'gh pr create'",
        "bash wait.sh", "until gh run view 1; do sleep 3; done", "/opt/homebrew/bin/gh repo view", "gh secret set A --org b < f",
    ],
    "login": [
        "gh auth refresh -h github.com -s admin:org", "gh auth switch -u x", MINE + "gh auth logout",
        "GH_CONFIG_DIR=/tmp/x gh auth login --web --insecure-storage",
    ],
    "push": [
        "cd CODE/work-ssh && git push origin HEAD:main", "git -C CODE/work-ssh push", "git -C CODE/https push origin main",
        "git push git@github.com:a/b.git main", MINE + "git -C CODE/work-ssh push",
    ],
    "": [
        MINE + "gh api user", 'T=$(gh auth token -u hamzaabamboo); GH_TOKEN="$T" gh api user', MINE + "bash wait.sh", "gh auth status",
        "gh auth token -u hamzaabamboo | wc -c", "gh --version", "gh pr --help", "git push origin main", "git -C CODE/gitlab push",
        MINE + "git -C CODE/https push origin main", REWRITE + "-C CODE/work-ssh push origin main", "git commit -m 'gh api push'",
        'git commit -m "use gh api here"', "grep -rn 'gh run' .", "echo 'run $(gh api user) later'", "cat > a.md <<'X'\n$(gh api user)\nX", "cat > a.md <<'X'\ngh api user\nX", "ls ~/.config/gh",
        "cd /tmp && gh api user", "GITHUB_ACCOUNT_OK=Tanyawat-Arsaga gh pr list", "git stash push -m x", "ssh host 'uptime'",
    ],
}


class GitHubAccount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        gate.CODE = Path(cls.folder.name).resolve()
        for name, url in REMOTES.items():
            subprocess.run(["git", "init", "-q", gate.CODE / name], check=True)
            subprocess.run(["git", "-C", gate.CODE / name, "remote", "add", "origin", url], check=True)
        (gate.CODE / "personal/wait.sh").write_text("while :; do gh run list; done\n")

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def test_cases(self):
        for expected, commands in CASES.items():
            for command in commands:
                with self.subTest(command=command):
                    command = command.replace("CODE/", f"{gate.CODE}/")
                    self.assertEqual(gate.find_problem(command, str(gate.CODE / "personal")), expected)

    def test_outside_code_is_free(self):
        self.assertEqual(gate.find_problem("gh api user", "/tmp"), "")

    def test_bad_input_never_blocks(self):
        for text in ("", "{}", "[]", '{"tool_input": {"command": 3}}', json.dumps({"tool_input": {"command": "echo 'gh api"}})):
            run = subprocess.run([sys.executable, "-B", HOOK], input=text, capture_output=True, text=True)
            self.assertEqual((run.returncode, run.stdout), (0, ""), text)

    def test_denial_names_the_fix(self):
        payload = {"tool_input": {"command": "gh api user"}, "cwd": str(Path.home() / "code")}
        run = subprocess.run([sys.executable, "-B", HOOK], input=json.dumps(payload), capture_output=True, text=True)
        answer = json.loads(run.stdout)["hookSpecificOutput"]
        self.assertEqual(answer["permissionDecision"], "deny")
        self.assertIn("gh auth token -u hamzaabamboo", answer["permissionDecisionReason"])


if __name__ == "__main__":
    unittest.main()
