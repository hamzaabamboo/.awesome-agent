#!/usr/bin/env python3
"""PreToolUse gate that sends builds, type checks and test suites through meta/heavy, one at a time per machine."""
import json
import os
import re
import shlex
import sys
from pathlib import Path

HEAVY = Path(__file__).resolve().parents[2] / "meta/heavy"
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([\w.-]+)\1([^\n]*)\n.*?\n\s*\2(?=\n|$)", re.S)
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")
SEPARATORS = set(";&|()\n")
SHELL_WORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "time", "command", "exec", "env", "nohup"}
RUNNERS = {"npx", "bunx", "pnpx", "node"}
MANAGERS = {"npm", "pnpm", "yarn", "bun"}
ALWAYS = {"tsc", "vue-tsc", "tsgo", "vitest", "jest", "xcodebuild"}
WITH_VERB = {
    "vite": {"build"}, "vike": {"build"}, "vp": {"build", "test", "check"}, "next": {"build"}, "nuxt": {"build"},
    "astro": {"build", "check"}, "ng": {"build", "test"}, "nx": {"build", "test", "run-many"}, "playwright": {"test"},
    "turbo": {"build", "test", "run"}, "cargo": {"build", "test", "check", "clippy"}, "webpack": {"build"},
}
SCRIPT = re.compile(r"(?:build|test|tests|typecheck|type-check|types|tsc|vitest|jest|e2e)(?::(?!watch|ui|dev)[\w:-]+)?$")
LIGHT = {"--version", "-v", "--help", "-h", "--watch", "-w", "--watchAll", "--ui", "--init", "--showConfig", "list"}

REASON = (
    "Builds, type checks and test suites run one at a time on this Mac, across all sessions: side by side they fill its "
    "memory and hold up the user's messages. Run it as `{} <command>`, for example `cd app && {} {}`. It waits for its "
    "turn, so give it a long timeout or run it in the background and carry on. To run parts of one suite together, use "
    "at most 3 workers inside a single call."
)


def segments(command):
    lexer = shlex.shlex(HEREDOC.sub(r"\3\n", command), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace = " \t\r"
    lexer.whitespace_split = True
    lexer.commenters = ""
    words = []
    for token in lexer:
        if set(token) <= SEPARATORS:
            yield words
            words = []
        else:
            words.append(token)
    yield words


def strip_prefixes(words):
    while words:
        head = os.path.basename(words[0])
        if ASSIGNMENT.match(words[0]) or head in SHELL_WORDS:
            words = words[1:]
        elif head in {"nice", "timeout", "gtimeout", "taskpolicy", "caffeinate"}:
            words = words[1:]
            while words and re.match(r"-|\d", words[0]):
                words = words[1:]
        else:
            return words
    return words


def skip_options(words):
    while words and words[0].startswith("-"):
        words = words[1:]
    return words


def is_heavy(words):
    words = strip_prefixes(words)
    if not words or LIGHT & set(words):
        return False
    name, rest = os.path.basename(words[0]), words[1:]
    if name in RUNNERS:
        rest = skip_options(rest)
        return bool(rest) and os.path.basename(rest[0]) not in RUNNERS and is_heavy(rest)
    if name in MANAGERS:
        while len(rest) > 1 and rest[0] in {"-C", "--dir", "--prefix", "--filter", "-F", "--cwd", "-w"}:
            rest = rest[2:]
        rest = skip_options(rest)
        if not rest:
            return False
        if rest[0] in {"exec", "dlx", "x"}:
            return is_heavy(skip_options(rest[1:]))
        if rest[0] in {"run", "run-script"}:
            rest = skip_options(rest[1:])
        return bool(rest) and (bool(SCRIPT.match(rest[0])) or is_heavy(rest))
    name = re.sub(r"\.(?:js|mjs|cjs)$", "", name)
    return name in ALWAYS or bool(WITH_VERB.get(name, set()) & set(rest[:3]))


def main():
    try:
        command = json.load(sys.stdin)["tool_input"]["command"]
        found = next((words for words in segments(command) if is_heavy(words)), None)
    except (ValueError, KeyError, TypeError, AttributeError):
        return
    if found:
        reason = REASON.format(HEAVY, HEAVY, shlex.join(strip_prefixes(found))[:160])
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason,
        }}))


if __name__ == "__main__":
    main()
