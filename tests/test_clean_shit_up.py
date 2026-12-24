import contextlib
import importlib.util
import io
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parent.parent / "shared/local-skills/clean-shit-up/scripts/cleanup.py"
sys.path.insert(0, str(SCRIPT.parent))
SPEC = importlib.util.spec_from_file_location("cleanup", SCRIPT)
CLEANUP = importlib.util.module_from_spec(SPEC)
sys.modules["cleanup"] = CLEANUP
SPEC.loader.exec_module(CLEANUP)
NOW = time.time
DAY = 86400


class CleanupTest(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(dir="/tmp")).resolve()
        self.addCleanup(shutil.rmtree, self.base, ignore_errors=True)
        self.home, self.temp, self.repo = (self.base / n for n in ("home", "temp", "repo"))
        for folder in (self.home, self.temp, self.repo):
            folder.mkdir()
        env = {"HOME": str(self.home), "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "CLEANUP_TEMP_ROOTS": str(self.temp),
               "XDG_STATE_HOME": str(self.home / "state"), "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "t",
               "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        for item in (patch.dict(os.environ, env, clear=True), patch.object(CLEANUP, "HOME", self.home)):
            item.start()
            self.addCleanup(item.stop)

    def make(self, path, text="x"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def clean(self, *args, only="temp", days=5, yes=True, whole_mac=True):
        argv = ["cleanup.py", "clean", *(["--whole-mac"] if whole_mac else []), "--repo", str(self.repo), "--only", only, *(["--yes"] if yes else []), *map(str, args)]
        output = io.StringIO()
        with patch.object(sys, "argv", argv), patch.object(CLEANUP.time, "time", lambda: NOW() + days * DAY), \
                contextlib.redirect_stdout(output):
            code = CLEANUP.main()
        return code, output.getvalue()

    def git(self, *args, cwd=None):
        subprocess.run(["git", *map(str, args)], cwd=cwd or self.repo, check=True, capture_output=True)

    def start_repo(self, ignore):
        self.git("init", "-q", "--bare", self.base / "remote.git", cwd=self.base)
        self.git("init", "-q")
        self.make(self.repo / ".gitignore", ignore)
        self.make(self.repo / "main.py")
        self.make(self.repo / ".env.example")
        self.git("add", ".")
        self.git("commit", "-qm", "a")
        self.git("remote", "add", "origin", self.base / "remote.git")
        self.git("push", "-q", "origin", "HEAD:main")

    def test_removes_only_junk_and_only_with_yes(self):
        junk = self.make(self.temp / "probe/a.tmp")
        kept = [self.make(self.temp / n) for n in (
            "w/main.py", "s/chat.jsonl", "server.log", ".netrc", "a.tar.xz", "App.app/x", "id_rsa.tmp", ".env.swp",
            "venv/analysis.py", "j/node_modules/lib/index.js", "server.pid", "app.lock")]
        self.clean(yes=False)
        self.assertTrue(junk.exists())
        code, output = self.clean()
        self.assertEqual(code, 0, output)
        self.assertFalse(junk.parent.exists())
        self.assertTrue(all(p.exists() for p in kept))
        self.assertIn("temp/probe", (self.home / "state/clean-shit-up/removed.jsonl").read_text())

    def test_fresh_files_with_old_dates_stay(self):
        with tarfile.open(self.base / "old.tar", "w") as tar:
            info = tarfile.TarInfo("unpacked/a.tmp")
            info.mtime = 1
            tar.addfile(info)
        with tarfile.open(self.base / "old.tar") as tar:
            tar.extractall(self.temp)
        self.clean(days=0)
        self.assertTrue((self.temp / "unpacked/a.tmp").exists())

    def test_flags_waive_one_gate_each(self):
        notes = self.make(self.temp / "job/notes.md")
        self.assertEqual(self.clean("--mine", notes.parent, days=0)[0], 1)
        self.assertEqual(self.clean("--looked", notes.parent, days=0)[0], 1)
        self.assertTrue(notes.exists())
        code, output = self.clean("--mine", notes.parent, "--looked", self.temp / "x", "--looked", notes.parent, days=0)
        self.assertFalse(notes.exists(), output)

    def test_only_this_sessions_things_without_whole_mac(self):
        mine = self.make(self.temp / "claude-502/-repo/abc-123/scratchpad/a.tmp")
        other = self.make(self.temp / "claude-502/-repo/def-456/scratchpad/a.tmp")
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="abc-123"):
            for only in ("temp", "cache"):
                with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                    self.clean(only=only, whole_mac=False)
            output = self.clean(only="session,worktree", whole_mac=False)[1]
            self.assertIn("abc-123", output)
            self.assertNotIn("def-456", output)
            code, output = self.clean("--looked", other, only="named", whole_mac=False)
            self.assertEqual(code, 1)
            self.assertIn("not marked --mine", output)
            self.clean("--mine", mine, "--looked", mine, only="named", whole_mac=False)
        self.assertEqual([mine.exists(), other.exists()], [False, True])

    def test_open_files_and_live_sockets_stay(self):
        for name in ("open.tmp", "資料.tmp"):
            path = self.make(self.temp / name)
            with path.open():
                self.clean("--mine", path)
            self.assertTrue(path.exists(), name)
        (self.temp / "live").mkdir()
        (self.temp / "dead").mkdir()
        with socket.socket(socket.AF_UNIX) as live, socket.socket(socket.AF_UNIX) as dead:
            live.bind(str(self.temp / "live/s"))
            dead.bind(str(self.temp / "dead/d"))
            dead.close()
            self.clean()
        self.assertEqual([(self.temp / n).exists() for n in ("live", "dead")], [True, False])

    def test_symlinks_never_reach_their_target(self):
        target = self.make(self.home / "Documents/a.tmp")
        for name in ("link", "claude-502"):
            (self.temp / name).symlink_to(target.parent)
        self.clean()
        self.assertTrue(target.exists())
        self.assertFalse((self.temp / "link").is_symlink())

    def test_current_session_folder_stays(self):
        path = self.make(self.temp / "claude-502/-repo/abc-123/scratchpad/a.tmp")
        with patch.dict(os.environ, CLAUDE_CODE_SESSION_ID="abc-123"):
            self.clean()
            self.clean(only="temp")
            with patch.dict(os.environ, CLEANUP_TEMP_ROOTS=str(self.temp / "claude-502")):
                self.clean()
        self.assertTrue(path.exists())
        self.clean()
        self.assertFalse(path.exists())

    def test_only_exact_tool_cache_names_count(self):
        cache = self.make(self.temp / "metro-cache/a.js")
        lookalikes = [self.make(self.temp / n) for n in ("metro-app/main.py", "jest_notes/findings.md")]
        self.clean(only="temp,cache", days=0)
        self.assertTrue(cache.exists())
        self.clean(only="temp,cache")
        self.assertFalse(cache.exists())
        self.assertTrue(all(p.exists() for p in lookalikes))

    def test_unreadable_and_read_only_folders(self):
        locked, read_only = self.make(self.temp / "claude-501/x/a.tmp").parent.parent, self.make(self.temp / "ro/d/a.tmp")
        locked.chmod(0)
        self.addCleanup(locked.chmod, 0o700)
        read_only.parent.chmod(0o500)
        code, output = self.clean()
        self.assertFalse((self.temp / "ro").exists(), output)
        self.assertTrue(locked.exists())

    def test_repositories_need_their_own_flag(self):
        clone = self.temp / "clone"
        self.git("init", "-q", clone, cwd=self.base)
        self.git("commit", "-q", "--allow-empty", "-m", "a", cwd=clone)
        self.assertIn("git repository clone", self.clean()[1])
        code, output = self.clean("--mine", clone, "--looked", clone)
        self.assertEqual((code, clone.exists()), (1, True), output)
        self.clean("--mine", clone, "--looked", clone, "--throwaway-git", clone)
        self.assertFalse(clone.exists())

    def test_git_work_around_a_named_path_is_protected(self):
        self.start_repo("")
        clone, outside, inside = self.temp / "clone", self.base / "outside", self.temp / "clone/src"
        self.git("clone", "-q", self.base / "remote.git", clone, "-b", "main", cwd=self.base)
        self.make(inside / "work.py")
        code, output = self.clean("--mine", inside, "--looked", inside, only="named")
        self.assertTrue(inside.exists(), output)
        shutil.rmtree(inside)
        self.git("worktree", "add", "-q", "-b", "side", outside, cwd=clone)
        code, output = self.clean("--mine", clone, "--looked", clone, "--throwaway-git", clone, only="named")
        self.assertIn("main copy for the worktree", output)
        self.git("worktree", "remove", outside, cwd=clone)
        self.git("branch", "-D", "side", cwd=clone)
        code, output = self.clean("--mine", clone, clone / "main.py", "--looked", clone, only="named")
        self.assertEqual((code, clone.exists()), (0, False), output)

    def test_unknown_process_list_keeps_tool_caches(self):
        with patch.object(CLEANUP, "run", lambda *a, **k: subprocess.CompletedProcess(a, 124, "", "")):
            self.assertIn("cannot list", CLEANUP.installing("npm", "npm"))

    def test_wrong_case_name_resolves_to_the_real_file(self):
        first = self.make(self.temp / "Report.tmp")
        os.link(first, self.temp / "another.tmp")
        self.assertEqual(CLEANUP.real(self.temp / "report.tmp"), first)

    def test_named_paths_outside_scope_are_refused(self):
        self.start_repo("build/\n.env\nnode_modules/\n")
        secret, build, package = (self.make(self.repo / n) for n in (".env", "build/out.js", "node_modules/a.js"))
        document = self.make(self.home / "Documents/a.tmp")
        refused = [self.repo / "main.py", secret, package.parent, document, self.temp, self.repo, self.home, self.temp / "missing"]
        for path in refused:
            code, output = self.clean("--mine", path, "--looked", path, only="named", days=0)
            self.assertEqual((code, output.count("REFUSED")), (1, 1), output)
        self.assertTrue(all(p.exists() for p in refused[:-1]))
        code, output = self.clean("--mine", build.parent, "--looked", build.parent, only="named", days=0)
        self.assertFalse(build.parent.exists(), output)

    def test_worktrees(self):
        self.start_repo(".env\nnode_modules/\ndist/\n")
        trees = {n: self.base / n for n in ("done", "built", "dirty", "hidden", "secret", "detached")}
        for name, tree in trees.items():
            self.git("worktree", "add", "-q", "-b", name, tree)
            self.make(tree / "node_modules/a.js")
        self.make(trees["built"] / "dist/site.html")
        self.make(trees["dirty"] / "draft.txt")
        self.git("config", "status.showUntrackedFiles", "no")
        self.git("update-index", "--skip-worktree", "main.py", cwd=trees["hidden"])
        self.make(trees["hidden"] / "main.py", "edited")
        self.make(trees["secret"] / ".env")
        self.git("commit", "-q", "--allow-empty", "-m", "b", cwd=trees["done"])
        self.git("checkout", "-q", "--detach", cwd=trees["detached"])
        self.git("commit", "-q", "--allow-empty", "-m", "b", cwd=trees["detached"])
        self.clean(only="worktree")
        self.assertTrue(all(t.exists() for t in trees.values()))
        code, output = self.clean("--mine", *trees.values(), only="named")
        self.assertEqual([n for n, t in trees.items() if t.exists()], ["built", "dirty", "hidden", "secret", "detached"], output)
        code, output = self.clean("--mine", *trees.values(), "--looked", *trees.values(), only="named")
        self.assertEqual([n for n, t in trees.items() if t.exists()], ["dirty", "hidden", "secret", "detached"], output)
        self.git("rev-parse", "--verify", "done")


if __name__ == "__main__":
    unittest.main()
