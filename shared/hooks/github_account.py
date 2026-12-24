#!/usr/bin/env python3
"""PreToolUse gate that keeps GitHub work under ~/code on the owner's personal account."""
import functools
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from heavy_jobs import ASSIGNMENT, HEREDOC, MAX_DEPTH, script_text, segments, skip_options, strip_prefixes, written_scripts

ACCOUNT = "hamzaabamboo"
SSH_HOST = "gh-personal"
CODE = Path.home() / "code"
TOKEN_FOR = re.compile(r"gh\s+auth\s+token\b[^;&|()`\n]*?\s(?:-u|--user)[ =]?([\w-]+)")
TOKEN_SET = re.compile(r"\bGH_TOKEN=")
TOKEN_KEPT = re.compile(r"\bexport\s+(?:\w+=\S*\s+)*GH_TOKEN\b")
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
OVERRIDE = re.compile(r"\bGITHUB_ACCOUNT_OK=[\w-]+")
SUBSTITUTED = re.compile(r"(?<!\\)(?:\$\(|`)\s*((?:[^\s\"'`()]*/)?gh(?:[ \t]+[^\s\"'`()|;&]+)+)")
WORK_URL = re.compile(r"(?:ssh://)?git@github\.com[:/]|https://(?:[^/@]*@)?github\.com/", re.I)
PUSH_VALUES = {"-o", "--push-option", "--receive-pack", "--exec", "--repo"}
GIT_VALUES = {"--git-dir", "--work-tree", "--namespace", "--exec-path"}
SAVED_LOGIN = {"login", "logout", "refresh", "switch", "setup-git"}
READS_LOGIN = {"status", "token", "git-credential"}
OFFLINE = {"version", "help", "completion"}

TAIL = " If the user named another account this turn, put GITHUB_ACCOUNT_OK=<account> in front instead."
REASONS = {
    "gh": f"On this Mac gh acts as the work account by default, and GitHub work under ~/code belongs to {ACCOUNT}. Start the "
          f"command with: export GH_TOKEN=$(gh auth token -u {ACCOUNT} 2>/dev/null);" + TAIL,
    "login": "This changes the saved GitHub logins that every session on this Mac shares, even with another GH_CONFIG_DIR, and "
             f"has already deleted one. To act as {ACCOUNT}, use: export GH_TOKEN=$(gh auth token -u {ACCOUNT} 2>/dev/null); "
             "A new permission needs the user to run the login themselves." + TAIL,
    "push": f"This push would go to GitHub as the work account, and GitHub work under ~/code belongs to {ACCOUNT}. Push with: "
            f"git -c url.git@{SSH_HOST}:.insteadOf=git@github.com: -c url.git@{SSH_HOST}:.insteadOf=https://github.com/ "
            "push <the same arguments>." + TAIL,
}


@functools.lru_cache(maxsize=None)
def git(folder, *args):
    try:
        return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def under_code(folder):
    folder = os.path.normpath(folder)
    if CODE in [Path(folder), *Path(folder).parents]:
        return True
    shared = git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    return bool(shared) and CODE in Path(shared).parents


def default_remote(folder):
    branch = git(folder, "branch", "--show-current")
    keys = [f"branch.{branch}.pushRemote", "remote.pushDefault", f"branch.{branch}.remote"]
    return next(filter(None, (git(folder, "config", "--get", key) for key in keys)), "origin")


def enter(folder, path):
    unknown = path == "-" or "$" in path or "`" in path
    return folder if unknown else os.path.join(folder, os.path.expanduser(path))


def new_remote(words):
    rest = words[words.index("remote") + 1:] if "remote" in words else []
    named = [word for word in rest[1:] if not word.startswith("-")]
    return {named[0]: named[1]} if rest[:1] in (["add"], ["set-url"]) and len(named) > 1 else {}


def is_work_push(words, folder, owned, remotes):
    rest, rewrites, helpers = words[1:], [], []
    while rest and rest[0].startswith("-"):
        if rest[0] == "-C" and len(rest) > 1:
            folder = enter(folder, rest[1])
        elif rest[0] == "-c" and len(rest) > 1:
            rewrites += ["-c", rest[1]] if rest[1].lower().startswith("url.") else []
            helpers += [rest[1]] if rest[1].lower().startswith("credential.") else []
        rest = rest[2 if rest[0] in {"-C", "-c"} | GIT_VALUES else 1:]
    if rest[:1] != ["push"] or not under_code(folder):
        return False
    named = next((word.split("=", 1)[1] for word in rest if word.startswith("--repo=")), "")
    arguments, remote = rest[1:], ""
    while arguments := skip_options(arguments, PUSH_VALUES):
        remote = arguments[0]
        break
    remote = remote or named or default_remote(folder)
    remote = remotes.get(remote, remote)
    if re.search(r"[:/]", remote):
        url = git(folder, *rewrites, "ls-remote", "--get-url", remote) or remote
    else:
        url = git(folder, *rewrites, "remote", "get-url", "--push", remote)
    if not WORK_URL.match(url):
        return False
    personal = owned or any(TOKEN_FOR.findall(helper) == [ACCOUNT] for helper in helpers)
    return not (url.lower().startswith("https:") and personal)


def gh_words(words):
    words = strip_prefixes(words)
    if words and os.path.basename(words[0]) == "xargs":
        words = next((words[i:] for i, word in enumerate(words) if os.path.basename(word) == "gh"), [])
    return words if words and os.path.basename(words[0]) == "gh" else []


def gh_problem(words, owned):
    verbs = [word for word in words[1:] if not word.startswith("-")]
    if not verbs or "--help" in words or verbs[0] in OFFLINE:
        return ""
    if verbs[0] == "auth" and set(verbs[1:2]) & SAVED_LOGIN:
        return "login"
    return "" if owned or verbs[0] == "auth" and set(verbs[1:2]) & READS_LOGIN else "gh"


def expand(word, values):
    return VARIABLE.sub(lambda match: values.get(match[1] or match[2], match[0]), word)


def find_problem(command, folder, owned=False, depth=0):
    accounts = set(TOKEN_FOR.findall(command))
    assigned = bool(TOKEN_SET.search(command)) and accounts == {ACCOUNT}
    kept = owned or assigned and bool(TOKEN_KEPT.search(command))
    single_use = len(TOKEN_SET.findall(command)) if assigned and not kept else 0
    owned = kept or assigned
    if OVERRIDE.search(command):
        return ""
    written = dict(written_scripts(command))
    try:
        parts = list(segments(command))
    except ValueError:
        return ""
    values, folders, remotes = {"HOME": str(Path.home())}, [folder], {}
    for words in parts:
        folders = folders[:words.depth + 1] + [folders[-1]] * (words.depth + 1 - len(folders))
        words = [expand(word, values) for word in words]
        values.update(word.split("=", 1) for word in words if ASSIGNMENT.match(word) and "$" not in word)
        if len(words) == 2 and words[0] in {"cd", "pushd"}:
            folders[-1] = enter(folders[-1], words[1])
        folder, gh, plain = folders[-1], gh_words(words), strip_prefixes(words)
        found = gh_problem(gh, owned) if gh else ""
        if not found and gh and single_use and gh_problem(gh, False):
            single_use -= 1
            owned = kept or single_use > 0
        if found == "login" or found and under_code(folder):
            return found
        if plain and os.path.basename(plain[0]) == "git":
            remotes.update(new_remote(plain))
            if "push" in plain and is_work_push(plain, folder, owned, remotes):
                return "push"
        if depth < MAX_DEPTH:
            script = script_text(words, folder, written)
            found = find_problem(script, folder, owned, depth + 1) if script else ""
            if found:
                return found
    quoted = re.sub(r"(?<![\w\"])'[^']*'", "", HEREDOC.sub(r"\3\n", command))
    inner = [gh_problem(call.split(), kept or assigned) for call in SUBSTITUTED.findall(quoted)]
    found = next(filter(None, inner), "")
    return found if found == "login" or found and under_code(folder) else ""


def main():
    try:
        payload = json.load(sys.stdin)
        found = find_problem(payload["tool_input"]["command"], payload.get("cwd") or os.getcwd())
    except (ValueError, KeyError, TypeError, AttributeError):
        return
    if found:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": REASONS[found],
        }}))


if __name__ == "__main__":
    main()
