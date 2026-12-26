#!/usr/bin/env python3
"""PreToolUse gate for Claude, Codex and Antigravity: finds pkill, killall and pgrep calls that would stop too much, also inside
ssh commands, here-documents, piped text and scripts, where shared/guards/stop does not see the processes."""
import getopt
import json
import os
import re
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "guards"), str(ROOT / "hooks")]
import heavy_jobs
import limits  # loads ctypes without the text that one Python here prints, before stop_guard needs it
import stop_guard

TOOLS = {"pkill", "killall", "pgrep"}
SHELLS = {"bash", "sh", "zsh", "fish", "dash", "ksh"}
SSH_VALUES = "BbcDEeFIiJLlmOopQRSWw"
MAX_DEPTH = 5
SUBSTITUTED = re.compile(r"\$\(((?:[^()]|\([^()]*\))*)\)")
BACKTICKS = re.compile(r"`([^`\n]*)`")
ESCAPED = re.compile(r"\\([\"$`\\])")
FROM_FILE = re.compile(r"(?<![<\d&])<\s*([^\s<>&|;()]+)")
HERE, UNGUARDED, REMOTE, OWN_MACHINE = "here", "unguarded", "remote", "own machine"

REFUSED = (
    "Refused, nothing was stopped: `{}`. {} This has closed the user's apps before. Stop processes by number instead: run "
    "`pgrep -fl '<text>'` by itself, on the other machine too, read the list, then `kill <pid>` only for what you started. "
    "When you write pkill, every option comes before the text: `pkill -u <user> -f '<text>'`."
)
TOO_WIDE = "`-f` matches the whole command line of every process, and nothing here limits it to what this session started."


class Found(Exception):
    pass


def file_text(name, folder):
    path = Path(folder, os.path.expanduser(name))
    try:
        return path.read_text(errors="replace") if path.is_file() and path.stat().st_size <= heavy_jobs.SCRIPT_BYTES else ""
    except OSError:
        return ""


def split_ssh(words):
    """The words before the machine's name, and the command for the other machine."""
    place = 0
    while place < len(words) and words[place].startswith("-") and len(words[place]) > 1:
        letters = words[place][1:]
        value = next((at for at, letter in enumerate(letters) if letter in SSH_VALUES), None)
        place += 2 if value == len(letters) - 1 else 1
    return words[:place + 1], ESCAPED.sub(r"\1", " ".join(words[place + 1:]))


def program(text):
    words = heavy_jobs.strip_prefixes(text.split())
    return os.path.basename(words[0]) if words else ""


def reads_commands(name, rest):
    """Whether a shell takes its commands from what is piped into it."""
    return name in SHELLS and (any(re.match(r"-[a-z]*s", word) for word in rest) or all(word.startswith("-") for word in rest)
                               and not any(re.match(r"-[a-z]*c$", word) for word in rest))


class Reader:
    def __init__(self, own=()):
        self.own = [text for text in own if text]

    def limited(self, options, names):
        if any(flag in {"-g", "-F", "-t", "-s"} or flag == "-P" and value not in {"0", "1"} for flag, value in options):
            return True
        return bool(names) and all(any(mark in name for mark in self.own) for name in names)

    def check(self, tool, words, place, feeds_kill=False):
        shown = shlex.join([tool, *words])[:160]
        try:
            options, names = stop_guard.split_call(tool, words)
        except stop_guard.Refusal as refusal:
            raise Found(REFUSED.format(shown, refusal))
        except getopt.GetoptError:
            return
        flags = {flag for flag, _ in options}
        wide = "-m" in flags if tool == "killall" else "-f" in flags
        if tool == "killall" and flags & stop_guard.HARMLESS or tool == "pgrep" and not feeds_kill:
            return
        if wide and place != OWN_MACHINE and (feeds_kill or place != HERE) and not self.limited(options, names):
            raise Found(REFUSED.format(shown, TOO_WIDE))

    def read(self, text, place, folder, depth=0):
        if depth > MAX_DEPTH or not text:
            return
        text = BACKTICKS.sub(r"$(\1)", text)
        written = dict(heavy_jobs.written_scripts(text))
        for match in heavy_jobs.HEREDOC.finditer(text):
            line = text[text.rfind("\n", 0, match.start()) + 1:match.start()] + match[3]
            target = self.stdin_target(line, place)
            if target:
                self.read(match[0].split("\n", 1)[1].rsplit("\n", 1)[0], target, folder, depth + 1)
        try:
            parts = list(heavy_jobs.segments(text))
        except ValueError:
            plain = heavy_jobs.HEREDOC.sub("\n", text)
            parts = [heavy_jobs.Words(re.sub(r"[\"'()]", " ", piece).split()) for piece in re.split(r"[;&|\n]+", plain)]
        files = "".join(file_text(name, folder) for name in FROM_FILE.findall(heavy_jobs.HEREDOC.sub("\n", text)))
        literal = {match["single"] for match in heavy_jobs.TOKEN.finditer(heavy_jobs.HEREDOC.sub("\n", text)) if match["single"]}
        self.read_parts(parts, place, folder, written, files, literal, depth)

    def stdin_target(self, line, place):
        """Where a here-document goes, when a shell reads it: this machine or another one."""
        try:
            parts = list(heavy_jobs.segments(line))
        except ValueError:
            return None
        for words in parts:
            words, here = self.bare(words, place)
            name = os.path.basename(words[0]) if words else ""
            if name == "ssh":
                before, command = split_ssh(words[1:])
                first = program(command)
                return self.machine(before, place) if not command or reads_commands(first, command.split()[1:]) else None
            if reads_commands(name, words[1:]):
                return here
        return None

    @staticmethod
    def machine(before, place):
        return OWN_MACHINE if place == OWN_MACHINE or any("colab" in word for word in before) else REMOTE

    @staticmethod
    def bare(words, place):
        words = heavy_jobs.strip_prefixes(list(words))
        while words and os.path.basename(words[0]) in {"sudo", "doas"}:
            words = heavy_jobs.strip_prefixes(heavy_jobs.skip_options(words[1:], {"-u", "-g"}))
            place = UNGUARDED if place == HERE else place
        return words, place

    def read_parts(self, parts, place, folder, written, files, literal, depth):
        fed, piped, wide = set(), "", []
        for at, original in enumerate(parts):
            before = parts[at - 1] if at else heavy_jobs.Words()
            joined = before.end == "|" and bool(before)
            if not joined:
                piped, wide = "", []
            for word in (word for word in original if word not in literal):
                self.read_substitutions(word, original, place, folder, fed, depth)
            words, here = self.bare(original, place)
            if not words:
                continue
            if words[0] == "xargs" and any(os.path.basename(word) == "kill" for word in words):
                for call in wide:
                    self.check("pgrep", call, here, True)
            if joined and "read" in words[:2] and wide:
                fed.update((name, tuple(wide[0])) for name in words if re.fullmatch(r"\w+", name))
            words = heavy_jobs.skip_options(words[1:], {"-n", "-I", "-P", "-L"}) if words[0] == "xargs" else words
            if not words:
                continue
            name, rest = os.path.basename(words[0]), words[1:]
            if name in TOOLS:
                self.check(name, rest, UNGUARDED if here == HERE and "/" in words[0] else here)
                if name == "pgrep":
                    wide.append(rest)
                    self.taint(before, rest, here, fed)
            elif name == "kill":
                self.check_kill(rest, here, fed)
            elif name == "ssh":
                target, command = split_ssh(rest)
                machine = self.machine(target, here)
                self.read(command, machine, folder, depth + 1)
                if not command or reads_commands(program(command), command.split()[1:]):
                    self.read(piped + "\n" + files, machine, folder, depth + 1)
            elif name == "eval":
                self.read(" ".join(rest), here, folder, depth + 1)
            elif name in SHELLS or name in {"source", "."} or name.endswith(".sh"):
                login = any(re.match(r"-[a-z]*l", word) for word in rest if word.startswith("-"))
                script = heavy_jobs.script_text(words, folder, written) or ""
                script = ESCAPED.sub(r"\1", script) if any(re.match(r"-[a-z]*c$", word) for word in rest) else script
                self.read(script, UNGUARDED if login and here == HERE else here, folder, depth + 1)
                if reads_commands(name, rest):
                    self.read(piped + "\n" + files, here, folder, depth + 1)
            elif name in {"echo", "printf"}:
                piped = " ".join(rest).replace("\\n", "\n")
            elif name == "cat":
                piped = "\n".join(written.get(os.path.basename(word)) or file_text(word, folder) for word in rest if not word.startswith("-"))
            elif name == "cd" and len(words) == 2:
                folder = os.path.join(folder, os.path.expanduser(words[1]))

    def is_kill(self, words, place):
        known = self.bare(words, place)[0]
        return bool(known) and os.path.basename(known[0]) == "kill" and "-0" not in known[1:2]

    def taint(self, before, call, place, fed):
        """Remembers which variable holds the numbers that a wide search found, or stops a kill that takes them at once."""
        if not before or not before[-1].endswith("$") or before.end != "(":
            return
        if self.is_kill(before, place):
            self.check("pgrep", call, place, True)
        elif before[0] == "for" and len(before) > 1:
            fed.add((before[1], tuple(call)))
        elif heavy_jobs.ASSIGNMENT.match(before[-1]):
            fed.add((before[-1].split("=", 1)[0], tuple(call)))

    def read_substitutions(self, word, words, place, folder, fed, depth):
        for match in SUBSTITUTED.finditer(word):
            inner = match[1]
            self.read(inner, place, folder, depth + 1)
            try:
                calls = [list(call[1:]) for call in heavy_jobs.segments(inner) if call and os.path.basename(call[0]) == "pgrep"]
            except ValueError:
                calls = []
            for call in calls:
                if self.is_kill(words, place):
                    self.check("pgrep", call, place, True)
                elif words[0] == "for" and len(words) > 1:
                    fed.add((words[1], tuple(call)))
                elif heavy_jobs.ASSIGNMENT.match(word):
                    fed.add((word.split("=", 1)[0], tuple(call)))

    def check_kill(self, rest, place, fed):
        if rest[:1] == ["-0"]:
            return
        used = {name for word in rest for name in re.findall(r"\$\{?(\w+)", word)}
        for name, call in fed:
            if name in used:
                self.check("pgrep", list(call), place, True)


def refusal(command, folder, session=""):
    if not re.search(r"\b(?:pkill|killall|pgrep)\b|\bssh\b|\b(?:ba|z|da|k|fi)?sh\b|\.sh\b", command):
        return None
    own = ["$PWD", "$(pwd)", session if len(session) > 20 else "", folder if len(Path(folder).parts) > 4 else ""]
    try:
        Reader(own).read(command, HERE, folder)
    except Found as found:
        return str(found)
    return None


def main():
    try:
        payload = json.load(sys.stdin)
        call = payload.get("toolCall")
        arguments = call["args"] if call else payload["tool_input"]
        folder = arguments.get("Cwd") or payload.get("cwd") or os.getcwd()
        reason = refusal(arguments["CommandLine" if call else "command"], folder, str(payload.get("session_id") or ""))
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        print(f"stop_calls: {error!r}", file=sys.stderr)
        return
    if reason and call:
        print(json.dumps({"decision": "deny", "reason": reason}))
    elif reason:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}}))


if __name__ == "__main__":
    main()
