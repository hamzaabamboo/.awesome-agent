#!/usr/bin/env python3
"""Find and remove what this session left behind, after every safety gate passes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import time

from cleanup_git import (DEPENDENCIES, JUNK_NAMES, REBUILDABLE, git_problem, project_idle, untracked_secrets,
                         worktree_problem)
from cleanup_system import OpenFiles, free_bytes, git, is_folder, real, run, temp_roots

HOUR = 3600
GIB = 1024 ** 3
MIB = 1024 ** 2
SCAN_SECONDS = 45
TEMP_IDLE = 48 * HOUR
DEPENDENCY_IDLE = 72 * HOUR
HOME = Path.home()
JUNK_SUFFIXES = {".tmp", ".temp", ".pyc", ".pyo", ".o", ".swp", ".tsbuildinfo"}
SECRET = re.compile(r"^(\.env.*|\.netrc|\.npmrc|\.pypirc|id_(rsa|ed25519|ecdsa).*|credentials.*|service[-_]account.*"
                    r"|.*\.(pem|p12|pfx|key|keychain|keychain-db))$", re.I)
SYSTEM_TEMP = re.compile(r"^(com\.apple\..*|\.X11-unix|powerlog|TemporaryItems)$")
TOOL_CACHES = [
    ("npm", ["npm", "config", "get", "cache"], "_cacache", ["npm", "cache", "clean", "--force"], r"\bnpm\b.*\s(i|ci|install|update|create)\b"),
    ("pnpm", ["pnpm", "store", "path"], "", ["pnpm", "store", "prune"], r"\bpnpm\b.*\s(i|add|install|update|dlx)\b"),
    ("uv", ["uv", "cache", "dir"], "", ["uv", "cache", "prune"], r"\buv\b.*\s(sync|add|lock|install)\b"),
    ("pip", ["pip3", "cache", "dir"], "", ["pip3", "cache", "purge"], r"\bpip3?\b.*\s(install|download|wheel)\b"),
]


@dataclass
class Item:
    kind: str
    path: Path
    idle_needed: float = 0
    restore: str = ""
    command: list = field(default_factory=list)
    busy: object = None
    size: int = 0
    newest: float = 0
    holds: list = field(default_factory=list)
    secrets: list = field(default_factory=list)
    repos: list = field(default_factory=list)
    sockets: list = field(default_factory=list)
    dependencies: bool = False
    session: bool = False
    problem: str = ""
    verdict: str = "keep"
    reason: str = ""


@dataclass
class Claims:
    mine: set
    looked: set
    throwaway: set
    whole_mac: bool = False

    @property
    def named(self):
        paths = self.mine | self.looked | self.throwaway
        return {p for p in paths if not paths.intersection(p.parents)}


def current_session():
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or os.environ.get("CODEX_THREAD_ID") or ""


def measure(item, deadline):
    item.size, item.newest, item.dependencies, item.session, item.problem = 0, 0, False, False, ""
    item.holds, item.secrets, item.repos, item.sockets = [], [], [], []
    seen, session = set(), current_session()

    def visit(path, name, rebuildable):
        info = os.lstat(path)
        if info.st_uid != os.getuid():
            item.problem = "has files owned by another user"
        if info.st_dev != device:
            item.problem = "has another disk mounted inside"
        if info.st_ino not in seen:
            seen.add(info.st_ino)
            item.size += info.st_blocks * 512
        item.newest = max(item.newest, info.st_mtime, info.st_ctime)
        item.session |= bool(session) and name == session
        item.dependencies |= name in DEPENDENCIES
        if name == ".git":
            item.repos.append(Path(path).parent)
        if stat.S_ISSOCK(info.st_mode):
            item.sockets.append(name)
        if stat.S_ISREG(info.st_mode) and not rebuildable:
            shown = os.path.relpath(path, item.path.parent)
            if SECRET.match(name):
                item.secrets.append(shown)
                item.holds.append(shown)
            elif info.st_size and name not in JUNK_NAMES and Path(name).suffix.lower() not in JUNK_SUFFIXES:
                item.holds.append(shown)

    def fail(error):
        item.problem = f"cannot read {error.filename}"

    try:
        device = os.lstat(item.path.parent).st_dev
        visit(item.path, item.path.name, False)
        if item.path.is_dir() and not item.path.is_symlink():
            for folder, dirs, files in os.walk(item.path, onerror=fail):
                if time.time() > deadline:
                    item.problem = "not fully checked in time"
                if item.problem:
                    break
                parts = {item.path.name, *Path(os.path.relpath(folder, item.path)).parts}
                if "HEAD" in files and {"objects", "refs"} <= set(dirs) and ".git" not in parts:
                    item.repos.append(Path(folder))
                for name in dirs + files:
                    visit(os.path.join(folder, name), name, item.kind != "temp" and bool(REBUILDABLE & parts))
    except FileNotFoundError:
        item.problem = "is missing or changed while being checked"
    except OSError as error:
        item.problem = f"cannot read {error.filename}"
    return item


def judge(item, open_files, claims, repo):
    idle, named = time.time() - item.newest, item.path in claims.named
    checked, mine = item.path in claims.looked, item.path in claims.mine
    holder = open_files.holder(item)
    nested = [r for r in item.repos if not (item.kind == "worktree" and r == item.path)]
    item.verdict = "keep"
    item.reason = item.problem or (item.busy() if item.busy else "")
    if item.reason:
        return item
    if holder:
        item.reason = f"in use by {holder}"
    elif named and not mine and not claims.whole_mac:
        item.reason = "not marked --mine; this session removes only what it made"
    elif not mine and (item.session or current_session() and current_session() in item.path.parts):
        item.reason = "this session's folder"
    elif not mine and idle < item.idle_needed:
        item.reason = f"changed {idle / HOUR:.0f}h ago, needs {item.idle_needed / HOUR:.0f}h idle"
    elif item.kind in ("repo", "worktree") and untracked_secrets(item):
        item.reason = f"holds credentials: {', '.join(untracked_secrets(item)[:3])}"
    elif item.kind == "repo" and item.dependencies and project_idle(repo) < DEPENDENCY_IDLE:
        item.reason = "dependencies stay until the project is idle for 72h"
    elif named and git_problem(item, nested, claims, repo):
        item.reason = git_problem(item, nested, claims, repo)
    elif item.kind == "worktree" and not named:
        item.verdict, item.reason = "look", "nothing uncommitted; name it once its owner is finished with it"
    elif item.kind != "cache" and not checked and (nested or item.kind != "worktree" and item.holds):
        found = [f"git repository {r.name}" for r in nested] + item.holds
        item.verdict, item.reason = "look", f"{len(found)} to look at: {', '.join(found[:3])}"
    else:
        item.verdict, item.reason = "clean", f"idle {idle / HOUR:.0f}h"
    return item


def base36(number):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    return (base36(number // 36) if number >= 36 else "") + digits[number % 36]


def temp_caches():
    return {f"jest_{base36(os.getuid())}": "Jest", "metro-cache": "Metro", "node-compile-cache": "Node"}


def children(folder):
    try:
        return sorted(folder.iterdir()) if is_folder(folder) else []
    except OSError:
        return []


def temp_items():
    for root in temp_roots():
        for child in children(root):
            if SYSTEM_TEMP.match(child.name) or child.name in temp_caches():
                continue
            projects = children(child) if re.fullmatch(r"claude-\d+", child.name) else []
            for project in projects:
                sessions = children(project) if project.name.startswith("-") else []
                yield from (Item("temp", p, TEMP_IDLE) for p in sessions or [project])
            if not projects:
                yield Item("temp", child, TEMP_IDLE)


def session_items():
    return (item for item in temp_items() if current_session() and current_session() in item.path.parts)


def installing(name, pattern):
    processes = run(["ps", "-axo", "args="]).stdout
    if not processes:
        return "cannot list running programs"
    return f"{name} is installing something" if re.search(pattern, processes) else ""


def cache_items():
    for name, locate, sub, command, pattern in TOOL_CACHES:
        found = run(locate).stdout.strip().splitlines() if shutil.which(command[0]) else []
        if found and found[-1].startswith("/") and is_folder(Path(found[-1]) / sub):
            yield Item("cache", real(Path(found[-1]) / sub), 0, f"{name} downloads it again; size is the most it can free",
                       command, lambda name=name, pattern=pattern: installing(name, pattern))
    folders = [(root / name, HOUR, tool) for root in temp_roots() for name, tool in temp_caches().items()]
    folders += [(p, TEMP_IDLE, "Xcode") for p in children(HOME / "Library/Developer/Xcode/DerivedData")]
    folders += [(HOME / "Library/Caches/node-gyp", HOUR, "npm"), (HOME / ".gradle/caches", TEMP_IDLE, "Gradle")]
    for path, idle, tool in folders:
        if is_folder(path):
            yield Item("cache", real(path), idle, f"{tool} rebuilds it")


def worktree_items(repo, claims):
    if not repo:
        return
    for block in git(repo, "worktree", "list", "--porcelain").stdout.strip().split("\n\n")[1:]:
        lines = block.splitlines()
        path, locked = real(lines[0].split(" ", 1)[1]), any(l.startswith("locked") for l in lines)
        if path.is_dir():
            command = ["git", "-c", "status.showUntrackedFiles=all", "-C", str(repo), "worktree", "remove", str(path)]
            yield Item("worktree", path, TEMP_IDLE, "its branch stays", command,
                       lambda path=path, locked=locked: worktree_problem(path, locked, claims))


def named_item(path, repo, claims):
    if path in {HOME, repo, Path.cwd(), *temp_roots(), *Path.cwd().parents, *HOME.parents}:
        return Item("named", path, busy=lambda: "is a protected folder")
    for item in worktree_items(repo, claims):
        if item.path == path:
            return item
    if any(root in path.parents for root in temp_roots()):
        return Item("temp", path, TEMP_IDLE)
    if repo and repo in path.parents and git(repo, "check-ignore", "-q", "--", str(path)).returncode == 0 \
            and not git(repo, "ls-files", "--", str(path)).stdout.strip():
        return Item("repo", path, TEMP_IDLE)
    return Item("named", path, busy=lambda: "is not a temp file, git-ignored file or worktree of this repository")


def collect(repo, only, claims):
    deadline = time.time() + SCAN_SECONDS
    sources = {"cache": cache_items, "worktree": lambda: worktree_items(repo, claims), "temp": temp_items,
               "session": session_items}
    items = {path: named_item(path, repo, claims) for path in sorted(claims.named)}
    for kind in (k for k in sources if k in only):
        for item in sources[kind]():
            if not claims.named.intersection([item.path, *item.path.parents]):
                items.setdefault(item.path, item)
    with ThreadPoolExecutor(4) as pool:
        measured = list(pool.map(lambda i: i if i.kind == "named" else measure(i, deadline), items.values()))
    open_files = OpenFiles()
    return [judge(item, open_files, claims, repo) for item in measured], open_files


def remove(item):
    if item.command:
        result = run(item.command, timeout=300)
        return "" if result.returncode == 0 else (result.stderr or result.stdout).strip()[-300:]

    def unlock_and_retry(function, path, _):
        for locked in (Path(path).parent, Path(path)):
            if item.path in [locked, *locked.parents] and not locked.is_symlink():
                locked.chmod(0o700)
        function(path)

    try:
        if is_folder(item.path):
            shutil.rmtree(item.path, onerror=unlock_and_retry)
        else:
            item.path.unlink()
    except OSError as error:
        return str(error)
    return ""


def record(item, error):
    log = Path(os.environ.get("XDG_STATE_HOME", HOME / ".local/state")) / "clean-shit-up/removed.jsonl"
    entry = {"time": datetime.now().isoformat(timespec="seconds"), "path": str(item.path), "kind": item.kind,
             "bytes": item.size, "command": item.command, "error": error}
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("a") as stream:
            stream.write(json.dumps(entry) + "\n")
    except OSError as problem:
        print(f"  not logged ({problem}): {item.path}")


def clean(items, open_files, claims, repo):
    before, size, removed, failed, stopped = free_bytes(), 0, 0, 0, ""
    for item in [i for i in items if i.verdict == "clean"]:
        try:
            open_files.refresh()
        except RuntimeError as error:
            stopped = f"Stopped early: {error}. "
            break
        judge(measure(item, time.time() + SCAN_SECONDS), open_files, claims, repo)
        if item.verdict != "clean":
            print(f"  kept {item.path}: {item.reason}")
            continue
        error, total = remove(item), item.size
        if item.command and item.path.exists():
            total = max(0, total - measure(item, time.time() + SCAN_SECONDS).size)
        elif error and item.path.exists():
            total = 0
        item.size = total
        size, removed, failed = size + total, removed + (not error), failed + bool(error)
        if error:
            print(f"  FAILED, may be partly removed: {item.path}: {error}")
        record(item, error)
    refused = [i for i in items if i.path in claims.named and i.verdict != "clean"]
    for item in refused:
        print(f"  REFUSED {item.path}: {item.reason}")
    print(f"\n{stopped}Removed {removed} items, {size / GIB:.2f} GiB. Failed {failed}, refused {len(refused)}. "
          f"Disk free {before / GIB:.2f} -> {free_bytes() / GIB:.2f} GiB, including what other programs wrote.")
    return 1 if failed or refused or stopped else 0


def show(items, title, verdict, limit=25):
    chosen = sorted((i for i in items if i.verdict == verdict), key=lambda i: -i.size)
    print(f"\n{title}: {len(chosen)} items, {sum(i.size for i in chosen) / GIB:.2f} GiB")
    for item in chosen[:limit]:
        restore = f"; {item.restore}" if item.restore else ""
        print(f"  {item.size / MIB:9.1f} MiB  {item.kind:8} {item.path}  ({item.reason}{restore})")
    if len(chosen) > limit:
        print(f"  ... {len(chosen) - limit} smaller; scan --json lists all")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["scan", "clean"])
    parser.add_argument("--repo", default=".", help="repository whose worktrees and ignored files are in scope")
    parser.add_argument("--only", default="session,worktree",
                        help="comma list of session and worktree, or 'named' for just the given paths")
    for flag, text in (("--mine", "made in this task: waives the idle time"),
                       ("--looked", "contents checked and saved: waives the content check"),
                       ("--throwaway-git", "repositories inside are disposable, unpushed commits included")):
        parser.add_argument(flag, nargs="*", action="extend", default=[], metavar="PATH", help=text)
    parser.add_argument("--whole-mac", action="store_true",
                        help="allow temp, cache and other sessions' paths; only when the user asked to clean the whole Mac")
    parser.add_argument("--yes", action="store_true", help="delete; without it clean only prints the plan")
    parser.add_argument("--json", action="store_true", help="list every item found by scan")
    args = parser.parse_args()
    only = [k for k in args.only.split(",") if k != "named"]
    if set(only) - {"temp", "cache", "worktree", "session"}:
        parser.error("--only takes session, worktree, named, and with --whole-mac temp and cache")
    if {"temp", "cache"} & set(only) and not args.whole_mac:
        parser.error("temp and cache belong to every session on this Mac; they need --whole-mac")
    if args.json and args.action == "clean":
        parser.error("--json works with scan only")
    top = git(Path(args.repo).resolve(), "rev-parse", "--show-toplevel").stdout.strip()
    repo = real(top) if top else None
    claims = Claims(*({real(p) for p in paths} for paths in (args.mine, args.looked, args.throwaway_git)), args.whole_mac)
    try:
        items, open_files = collect(repo, only, claims)
    except RuntimeError as error:
        sys.exit(f"Stopped before removing anything: {error}")
    if args.json:
        print(json.dumps([{"kind": i.kind, "path": str(i.path), "bytes": i.size, "verdict": i.verdict, "reason": i.reason,
                           "holds": i.holds[:20]} for i in items], indent=1))
        return 0
    print(f"Free: {free_bytes() / GIB:.2f} GiB")
    show(items, "Safe to remove", "clean")
    show(items, "Look inside first", "look")
    show(items, "Kept", "keep", 12)
    return clean(items, open_files, claims, repo) if args.action == "clean" and args.yes else 0


if __name__ == "__main__":
    sys.exit(main())
