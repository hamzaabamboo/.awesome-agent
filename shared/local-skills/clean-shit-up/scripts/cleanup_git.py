import os
from pathlib import Path
import time

from cleanup_system import git, real

DEPENDENCIES = {"node_modules", ".venv", "venv"}
REBUILDABLE = DEPENDENCIES | {"__pycache__", "site-packages", ".next", ".turbo", ".pytest_cache", ".ruff_cache", ".mypy_cache"}
JUNK_NAMES = {".DS_Store", "Thumbs.db"}


def hidden_edits(folder):
    flags = git(folder, "ls-files", "-v", "-z")
    marked = [l for l in flags.stdout.split("\0") if l and (l[0].islower() or l[0] == "S" and os.path.lexists(folder / l[2:]))]
    return bool(flags.returncode or marked)


def linked_problem(folder, item):
    for block in git(folder, "worktree", "list", "--porcelain").stdout.strip().split("\n\n"):
        lines = block.splitlines() or [""]
        tree = real(lines[0].partition(" ")[2] or folder)
        if tree == real(folder) and any(l.startswith("locked") for l in lines):
            return f"is a locked worktree: {folder}"
        if not (folder / ".git").is_file() and tree.is_dir() and item.path not in [tree, *tree.parents]:
            return f"is the main copy for the worktree {tree}"
    return ""


def repo_problem(folder):
    linked = (folder / ".git").is_file()
    if git(folder, "rev-parse", "--is-bare-repository").stdout.strip() != "true":
        status = git(folder, "status", "--porcelain")
        if status.returncode or status.stdout.strip() or hidden_edits(folder):
            return f"has uncommitted work in {folder}"
    if linked and git(folder, "symbolic-ref", "-q", "HEAD").returncode == 0:
        return ""
    if not linked and git(folder, "stash", "list").stdout.strip():
        return f"has stashes in {folder}"
    tips = ["HEAD"] if git(folder, "rev-parse", "-q", "--verify", "HEAD").returncode == 0 else []
    if not linked:
        tips += git(folder, "for-each-ref", "--format=%(refname)", "refs/heads", "refs/tags").stdout.split()
    if tips and git(folder, "rev-list", "--count", *tips, "--not", "--remotes").stdout.strip() != "0":
        return f"has commits that are not pushed in {folder}"
    return ""


def enclosing_problem(item, repo):
    top = git(item.path.parent, "rev-parse", "--show-toplevel").stdout.strip()
    if top and real(top) != repo and git(item.path.parent, "status", "--porcelain", "--", str(item.path)).stdout.strip():
        return f"has uncommitted work of {top}"
    return ""


def git_problem(item, nested, claims, repo):
    problems = [linked_problem(r, item) for r in nested]
    if item.path not in claims.throwaway:
        problems += [repo_problem(r) for r in nested]
        problems += [enclosing_problem(item, repo)] if item.kind in ("temp", "repo") else []
    return next(filter(None, problems), "")


def untracked_secrets(item):
    if item.kind != "worktree":
        return item.secrets
    tracked = set(git(item.path, "ls-files", "-z").stdout.split("\0"))
    return [s for s in item.secrets if s.partition("/")[2] not in tracked]


def project_idle(repo):
    names = git(repo, "ls-files", "-coz", "--exclude-standard").stdout.split("\0")
    times = [os.lstat(repo / n).st_mtime for n in names if n and os.path.lexists(repo / n)]
    return time.time() - max(times, default=time.time())


def worktree_problem(path, locked, claims):
    if locked:
        return "locked"
    status = git(path, "status", "--porcelain", "--ignored=matching")
    lines = status.stdout.splitlines()
    ignored = [l[3:].strip('"') for l in lines if l.startswith("!!")]
    ignored = [n for n in ignored if not (REBUILDABLE | JUNK_NAMES).intersection(Path(n).parts)]
    if status.returncode or any(not l.startswith("!!") for l in lines) or hidden_edits(path):
        return "has uncommitted work"
    on_branch = git(path, "symbolic-ref", "-q", "HEAD").returncode == 0
    if not on_branch and not git(path, "branch", "-r", "--contains", "HEAD").stdout.strip():
        return "has commits on no branch and no remote"
    if ignored and path not in claims.looked:
        return f"has ignored files to look at: {', '.join(ignored[:3])}"
    return ""
