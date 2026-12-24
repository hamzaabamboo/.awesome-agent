#!/usr/bin/env python3
"""PreToolUse gate that keeps GitHub work under ~/code on the owner's personal account."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from heavy_jobs import HEREDOC, MAX_DEPTH, script_text, segments, strip_prefixes, written_scripts

ACCOUNT = "hamzaabamboo"
SSH_HOST = "gh-personal"
CODE = Path.home() / "code"
TOKEN_FOR = re.compile(r"gh\s+auth\s+token\s+(?:-h\s+\S+\s+)?(?:-u|--user)[ =]?([\w-]+)")
TOKEN_SET = re.compile(r"\bGH_TOKEN=")
OVERRIDE = re.compile(r"\bGITHUB_ACCOUNT_OK=[\w-]+")
SUBSTITUTED = re.compile(r"(?:\$\(|`)\s*((?:[^\s\"'`()]*/)?gh(?:[ \t]+[^\s\"'`()|;&]+)+)")
REWRITE = re.compile(r"url\.git@" + SSH_HOST + r":\.(?:push)?insteadOf=", re.I)
SAVED_LOGIN = {"login", "logout", "refresh", "switch", "setup-git"}
READS_LOGIN = {"status", "token", "git-credential"}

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


def git(folder, *args):
    try:
        return subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, timeout=3).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def under_code(folder):
    places = [folder]
    if ".t3/worktrees" in folder:
        places.append(git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    return any(place and CODE in [Path(place), *Path(place).parents] for place in places)


def push_target(words, folder):
    rest, options = words[1:], []
    while rest and rest[0].startswith("-"):
        if rest[0] in {"-C", "-c"} and len(rest) > 1:
            folder = os.path.join(folder, os.path.expanduser(rest[1])) if rest[0] == "-C" else folder
            options.append(rest[1])
            rest = rest[2:]
        else:
            rest = rest[1:]
    if rest[:1] != ["push"] or any(map(REWRITE.search, options)):
        return folder, ""
    remote = next((word for word in rest[1:] if not word.startswith("-")), "origin")
    return folder, remote if re.search(r"[:/]", remote) else git(folder, "remote", "get-url", "--push", remote)


def gh_words(words):
    words = strip_prefixes(words)
    if words and os.path.basename(words[0]) == "xargs":
        words = next((words[i:] for i, word in enumerate(words) if os.path.basename(word) == "gh"), [])
    return words if words and os.path.basename(words[0]) == "gh" else []


def gh_problem(words, owned):
    verbs = [word for word in words[1:] if not word.startswith("-")]
    if not verbs or "--help" in words:
        return ""
    if verbs[0] == "auth" and set(verbs[1:2]) & SAVED_LOGIN:
        return "login"
    return "" if owned or verbs[0] == "auth" and set(verbs[1:2]) & READS_LOGIN else "gh"


def find_problem(command, folder, owned=False, depth=0):
    accounts = set(TOKEN_FOR.findall(command))
    owned = owned or bool(TOKEN_SET.search(command)) and accounts == {ACCOUNT}
    if OVERRIDE.search(command):
        return ""
    written = dict(written_scripts(command))
    try:
        parts = list(segments(command))
    except ValueError:
        return ""
    for words in parts:
        if len(words) == 2 and words[0] == "cd":
            folder = os.path.join(folder, os.path.expanduser(words[1]))
        gh, plain = gh_words(words), strip_prefixes(words)
        found = gh_problem(gh, owned) if gh and under_code(folder) else ""
        if found:
            return found
        if plain and os.path.basename(plain[0]) == "git" and "push" in plain:
            where, url = push_target(plain, folder)
            work_login = url.startswith(("git@github.com:", "ssh://git@github.com/"))
            if under_code(where) and (work_login or re.match(r"https://(?:[^/@]*@)?github\.com/", url) and not owned):
                return "push"
        if depth < MAX_DEPTH:
            script = script_text(words, folder, written)
            found = find_problem(script, folder, owned, depth + 1) if script else ""
            if found:
                return found
    quoted = re.sub(r"(?<![\w\"])'[^']*'", "", HEREDOC.sub(r"\3\n", command))
    inner = [gh_problem(call.split(), owned) for call in SUBSTITUTED.findall(quoted)]
    return next(filter(None, inner), "") if any(inner) and under_code(folder) else ""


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
