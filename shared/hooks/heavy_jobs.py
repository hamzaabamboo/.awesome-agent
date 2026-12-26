#!/usr/bin/env python3
"""PreToolUse gate that sends builds, type checks and test suites through meta/heavy, one at a time per machine."""
import json
import os
import re
import shlex
import sys
from pathlib import Path

HEAVY = Path(__file__).resolve().parents[2] / "meta/heavy"
HEREDOC = re.compile(r"(?<!<)<<-?[ \t]*\\?(['\"]?)([\w.-]+)\1([^\n]*)\n(?:.*?\n)??[ \t]*\2(?=\n|$)", re.S)
TOKEN = re.compile(
    r"'(?P<single>[^']*)'|\"(?P<double>(?:\\.|[^\"\\])*)\"|\\(?P<escaped>.)|(?P<separator>[;&|()\n])"
    r"|[ \t\r]+|(?P<plain>[^\s;&|()'\"\\<>]+|[<>](?=\())|(?P<stray>.)", re.S)
REDIRECT = re.compile(r"(?:\d+|&)?(?:<<<|<>|>>|>\||[<>]&?)(?!\()[ \t]*")
ARRAY = re.compile(r"\w+\+?=")
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")
SHELL_WORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "time", "command", "exec", "nohup"}
ENV_VALUES = {"-u", "--unset", "-C", "--chdir", "-S"}
SHELLS = {"bash", "sh", "zsh", "source", "."}
PROJECT_QUEUE = "heavy.sh"
SCRIPT_BYTES = 256_000
MAX_DEPTH = 3
RUNNERS = {"npx", "bunx", "pnpx", "node"}
MANAGERS = {"npm", "pnpm", "yarn", "bun"}
ALWAYS = {"tsc", "vue-tsc", "tsgo", "vitest", "jest", "xcodebuild"}
WITH_VERB = {
    "vite": {"build"}, "vike": {"build"}, "vp": {"build", "test", "check"}, "next": {"build"}, "nuxt": {"build"},
    "astro": {"build", "check"}, "ng": {"build", "test"}, "playwright": {"test"},
    "cargo": {"build", "test", "check", "clippy"}, "webpack": {"build"},
}
SCRIPT = re.compile(r"(?:build|test|tests|typecheck|type-check|types|tsc|vitest|jest|e2e)(?::(?!watch|ui|dev)[\w:-]+)?$")
LIGHT = {
    "--version", "-version", "-v", "--help", "-h", "--watch", "-w", "--watchAll", "--ui", "--init", "--showConfig", "--list",
    "--listTests", "-list", "-showsdks",
}
TASK_RUNNERS = {"turbo", "nx"}
TARGETS = re.compile(r"(?:-t|--targets?)=(.+)")
RUNNER_VALUES = {"-p", "--package", "-r", "--require", "--import"}
MANAGER_VALUES = {"-C", "--dir", "--prefix", "--filter", "-F", "--cwd", "-w", "--workspace"}
TOOL_VALUES = {"-c", "--config", "-m", "--mode"}
TASK_VALUES = {"--filter", "-F", "-p", "--projects", "--project", "-c", "--configuration", "--exclude", "--parallel", "--base", "--head"}

REASON = (
    "Builds, type checks and test suites run one at a time on this Mac, across all sessions: side by side they fill its "
    "memory and hold up the user's messages. Run it as `{} <command>`, for example `cd app && {} {}`. It waits for its "
    "turn, so give it a long timeout or run it in the background and carry on. To run parts of one suite together, use "
    "at most 3 workers inside a single call. When a script starts the job, put meta/heavy in front of it inside the "
    "script, so the rest of the script does not hold the turn. A project's own queue stays in front: "
    "`heavy.sh {} <command>`."
)


class Words(list):
    depth = 0
    end = ""


def segments(command):
    text = HEREDOC.sub(r"\3\n", command).replace("\\\n", " ")
    words, word, position, depth, array = Words(), None, 0, 0, False
    target = False
    while position < len(text):
        redirect = REDIRECT.match(text, position) if word is None or text[position] in "<>&" else None
        if redirect:
            if word is not None and not target and not array:
                words.append(word)
            word, target, position = None, True, redirect.end()
            continue
        match = TOKEN.match(text, position)
        if word is None and match["plain"] and match["plain"].startswith("#"):
            position = text.find("\n", position)
            if position < 0:
                break
            continue
        position = match.end()
        if match["stray"]:
            raise ValueError("unclosed quote")
        piece = next((match[name] for name in ("single", "double", "escaped", "plain") if match[name] is not None), None)
        if piece is not None:
            word = (word or "") + piece
            continue
        separator = match["separator"]
        if separator == "(" and word and ARRAY.fullmatch(word):
            array = True
        elif word is not None and not array and not target:
            words.append(word)
        target = target and word is None and not separator
        word = None
        if array:
            array = separator != ")"
        elif separator:
            words.depth, words.end = depth, separator
            depth += (separator == "(") - (separator == ")")
            if depth >= 0:
                yield words
            words, depth = Words(), max(depth, 0)
    if word is not None and not target:
        words.append(word)
    words.depth = depth
    yield words


def strip_prefixes(words):
    while words:
        head = os.path.basename(words[0])
        if head == "env":
            words = skip_options(words[1:], ENV_VALUES)
        elif ASSIGNMENT.match(words[0]) or head in SHELL_WORDS:
            words = words[1:]
        elif head == PROJECT_QUEUE:
            words = skip_options(words[1:])
        elif head in {"nice", "timeout", "gtimeout", "taskpolicy", "caffeinate"}:
            words = words[1:]
            while words and re.match(r"-|\d", words[0]):
                words = words[1:]
        else:
            return words
    return words


def skip_options(words, with_value=frozenset()):
    while words and words[0].startswith("-"):
        words = words[2 if words[0] in with_value else 1:]
    return words


def tasks(words):
    words = words[:words.index("--")] if "--" in words else words
    while words := skip_options_until_target(words):
        named = TARGETS.fullmatch(words[0])
        for task in (named[1] if named else words[0]).split(","):
            yield task
            yield from task.split(":")[1:2]
        words = words[1:]


def skip_options_until_target(words):
    while words and words[0].startswith("-") and not TARGETS.fullmatch(words[0]):
        words = words[2 if words[0] in TASK_VALUES else 1:]
    return words


def is_light(name, words):
    if name in MANAGERS and "--" not in words:
        words = [word for word in words if word != "-w"]
    if name in {"jest", "cargo"}:
        words = [word for word in words if word != "-w"]
    return any(word.removesuffix("=true") in LIGHT for word in words) or (name == "vitest" and "list" in words[:1])


def is_heavy(words):
    words = strip_prefixes(words)
    if not words:
        return False
    name, rest = re.sub(r"\.(?:js|mjs|cjs)$", "", os.path.basename(words[0])), words[1:]
    if name in RUNNERS:
        rest = skip_options(rest, RUNNER_VALUES)
        return bool(rest) and os.path.basename(rest[0]) not in RUNNERS and is_heavy(rest)
    if is_light(name, rest):
        return False
    if name in TASK_RUNNERS:
        return any(map(SCRIPT.match, tasks(rest)))
    if name in MANAGERS:
        values = MANAGER_VALUES - {"-w"} if name == "pnpm" else MANAGER_VALUES
        rest = skip_options(rest, values)
        if rest and rest[0] in {"exec", "dlx", "x"}:
            return is_heavy(skip_options(rest[1:], RUNNER_VALUES))
        if rest and rest[0] in {"run", "run-script"}:
            rest = skip_options(rest[1:], values)
        return bool(rest) and (bool(SCRIPT.match(rest[0])) or is_heavy(rest))
    verb = skip_options(rest, TOOL_VALUES)[:1]
    return name in ALWAYS or bool(WITH_VERB.get(name, set()) & set(verb))


def written_scripts(command):
    for match in HEREDOC.finditer(command):
        line = command[command.rfind("\n", 0, match.start()) + 1:match.start()] + match[3]
        target = re.search(r">\s*[\"']?([^\s\"'>;&|]+)", line)
        if target:
            yield os.path.basename(target[1]), match[0].split("\n", 1)[1]


def script_text(words, folder, written):
    words = strip_prefixes(words)
    if not words:
        return None
    if os.path.basename(words[0]) in SHELLS:
        flags = [word for word in words[1:3] if re.match(r"-[a-z]*c$", word)]
        words = words[words.index(flags[0]) + 1:] if flags else skip_options(words[1:])
        if flags:
            return words[0] if words else None
    elif not words[0].endswith(".sh"):
        return None
    if not words:
        return None
    if os.path.basename(words[0]) in written:
        return written[os.path.basename(words[0])]
    path = Path(folder, os.path.expanduser(words[0]))
    try:
        return path.read_text(errors="replace") if path.is_file() and path.stat().st_size <= SCRIPT_BYTES else None
    except OSError:
        return None


def find_heavy(command, folder, depth=0):
    written = dict(written_scripts(command))
    try:
        parts = list(segments(command))
    except ValueError:
        return None
    for words in parts:
        if is_heavy(words):
            return strip_prefixes(words)
        if len(words) == 2 and words[0] == "cd":
            folder = os.path.join(folder, os.path.expanduser(words[1]))
        text = script_text(words, folder, written) if depth < MAX_DEPTH else None
        found = find_heavy(text, folder, depth + 1) if text else None
        if found:
            return found
    return None


def main():
    try:
        payload = json.load(sys.stdin)
        found = find_heavy(payload["tool_input"]["command"], payload.get("cwd") or os.getcwd())
    except (ValueError, KeyError, TypeError, AttributeError):
        return
    if found:
        reason = REASON.format(HEAVY, HEAVY, shlex.join(found)[:160], HEAVY)
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason,
        }}))


if __name__ == "__main__":
    main()
