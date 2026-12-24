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

ONCE = "GH_TOKEN=$(gh auth token -u hamzaabamboo) "
HELPER = "git -c credential.https://github.com.helper='!f() { echo \"password=$(gh auth token -u hamzaabamboo)\"; }; f' "
MINE = "export GH_TOKEN=$(gh auth token -u hamzaabamboo 2>/dev/null); "
REWRITE = "git -c url.git@gh-personal:.insteadOf=git@github.com: "
REMOTES = {
    "personal": "git@gh-personal:hamzaabamboo/a.git", "work-ssh": "git@github.com:hamproductions/a.git",
    "https": "https://github.com/hamzaabamboo/a.git", "gitlab": "git@gitlab.com:hamzaabamboo/a.git",
}
CASES = {
    "gh": [
        "gh run rerun 1 --failed", "cd /tmp; cd CODE/personal && gh api user", 'echo "$(gh api user)"', "x=$(gh pr list | head -1)", "diff <(gh api a) b", "gh pr list 2>&1 | tail -1", "cat < a.txt | gh api -",
        "printf '%s' 'a b'; echo \"runs: $(gh run list --commit \"$(git rev-parse main)\" --json id)\"", 'echo "`gh api user`"',
        "GH_TOKEN=$(gh auth token -u Tanyawat-Arsaga) gh api user", "cat a.txt | xargs -I{} gh run view {}", "bash -c 'gh pr create'",
        "bash wait.sh", "until gh run view 1; do sleep 3; done", "/opt/homebrew/bin/gh repo view", "gh secret set A --org b < f",
        "(cd /tmp && ls); gh pr create", ONCE + "gh api a; gh pr create", 'cd /tmp; R=CODE/personal; cd "$R" && gh pr list',
        "env -u X gh pr list",
    ],
    "login": [
        "gh auth refresh -h github.com -s admin:org", "gh auth switch -u x", MINE + "gh auth logout",
        "GH_CONFIG_DIR=/tmp/x gh auth login --web --insecure-storage", "cd /tmp && gh auth switch",
    ],
    "push": [
        "cd CODE/work-ssh && git push origin HEAD:main", "git -C CODE/work-ssh push", "git -C CODE/https push origin main",
        "git push git@github.com:a/b.git main", MINE + "git -C CODE/work-ssh push",
        "git -C CODE/work-ssh push -o ci.skip origin main", "git -C CODE/fork push", "git -C CODE/outside push",
        REWRITE + "-C CODE/https push", "git -C ../work-ssh push",
        *(f"cd CODE/work-ssh && {push}" for push in (
            "git push 2>&1 | tail -3", "git push -q 2>&1", "git push --force-with-lease 2>&1 | tail -2", "git push >/dev/null 2>&1",
            "git push > /tmp/log 2>&1", "git push 2>/dev/null", "git push &>/dev/null", "git push>/tmp/log", "2>&1 git push",
            "git add -A && git commit -m x && git push 2>&1 | tail -5", 'cd "$(git rev-parse --show-toplevel)" && git push origin main',
            "cd $(git rev-parse --show-toplevel) && git push", "git push origin main 2>&1")),
        "cd CODE/work-ssh 2>/dev/null && git push origin main", "pushd CODE/work-ssh >/dev/null; git push",
        "git remote add new git@github.com:a/b.git && git push -u new main",
    ],
    "": [
        MINE + "gh api user", 'T=$(gh auth token -u hamzaabamboo); GH_TOKEN="$T" gh api user', MINE + "bash wait.sh", "gh auth status",
        "gh auth token -u hamzaabamboo | wc -c", "gh --version", "gh pr --help", "git push origin main", "git -C CODE/gitlab push",
        MINE + "git -C CODE/https push origin main", REWRITE + "-C CODE/work-ssh push origin main", "git commit -m 'gh api push'",
        'git commit -m "use gh api here"', "grep -rn 'gh run' .", "echo 'run $(gh api user) later'", "cat > a.md <<'X'\n$(gh api user)\nX", "cat > a.md <<'X'\ngh api user\nX", "ls ~/.config/gh",
        "cd /tmp && gh api user", "GITHUB_ACCOUNT_OK=Tanyawat-Arsaga gh pr list", "git stash push -m x", "ssh host 'uptime'",
        "cd CODE/../elsewhere; gh pr list", "cd /tmp; (cd CODE/personal && ls); gh api user", "gh version", "gh help pr", "git push 2>&1 | tail -3", "git push origin main > /tmp/log 2>&1",
        'git commit -m "use \\`gh pr create\\` here"', 'git commit -m "run \\`gh auth login --web\\` and \\$(gh api user)"',
        "cd CODE/work-ssh; git remote set-url origin git@gh-personal:a/b.git && git push origin main 2>&1",
        "export GH_TOKEN=$(gh auth token --hostname github.com --user hamzaabamboo); gh api user", "echo 'a > b'; diff <(cat a) <(cat b)", HELPER + "-C CODE/https push",
        "git push gh-personal:a/b.git", REWRITE + "push git@github.com:a/b.git main", "for r in a b; do " + ONCE + "gh api $r; done",
        "gp() { " + ONCE + 'gh "$@"; }; gp api a; gp api b', "git log --grep push",
    ],
}


class GitHubAccount(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        gate.CODE = Path(cls.folder.name).resolve() / "code"
        (gate.CODE.parent / "elsewhere").mkdir()
        for name, url in REMOTES.items():
            subprocess.run(["git", "init", "-q", gate.CODE / name], check=True)
            subprocess.run(["git", "-C", gate.CODE / name, "remote", "add", "origin", url], check=True)
        def git(name, *args):
            subprocess.run(["git", "-C", gate.CODE / name, "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

        git("personal", "remote", "add", "up", REMOTES["work-ssh"])
        git("personal", "config", "branch.fork.pushRemote", "up")
        git("personal", "commit", "--allow-empty", "-m", "a")
        git("personal", "worktree", "add", "-b", "fork", gate.CODE / "fork")
        git("work-ssh", "commit", "--allow-empty", "-m", "a")
        outside = gate.CODE.parent / "outside"
        git("work-ssh", "worktree", "add", "-b", "outside", outside)
        (gate.CODE / "outside").symlink_to(outside)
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
