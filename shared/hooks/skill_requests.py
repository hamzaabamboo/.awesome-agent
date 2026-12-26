"""Skills the user names in a message: finding them, handing them over and checking that the reply reports each one."""
import re
from pathlib import Path

HOME = Path.home()
SKILL_ROOTS = [HOME / ".claude/skills", HOME / ".agents/skills", HOME / ".codex/skills"]
INJECT_BYTES = 45000
SKILL_TOKEN = re.compile(r"(?:^|[\s(\[{\"'])[$/]([a-z][a-z0-9:_-]{1,63})(?=$|[\s)\]}\"'`.,;:!?])", re.MULTILINE)
EXPANDED = re.compile(r"<command-name>/([a-z0-9:_-]+)</command-name>")
HANDOFF_ITEM = re.compile(r"^\[Historical (\w+);[^\n]*\]\n", re.M)
HANDOFF_RUN = re.compile(r"\brun=run:\S*?:ordinal:(\d+)")
NOT_USER_ITEM = re.compile(r"^\[T3 Code: [^\]]*not the user")


def user_words(text):
    """The user's own latest words in a prompt that carries the history of a moved session."""
    items = list(HANDOFF_ITEM.finditer(text))
    if not items:
        return text
    kept, run = {}, None
    for item, following in zip(items, items[1:] + [None]):
        started = HANDOFF_RUN.search(item.group(0))
        run = started.group(1) if started else run
        body = text[item.end():following.start() if following else len(text)]
        if item.group(1) != "user":
            body = body.partition("\nUser message:\n")[2]
        if body and not NOT_USER_ITEM.match(body):
            kept.setdefault(run, []).append(body)
    return "\n".join([text[:items[0].start()]] + kept.get(run, []))


def skill_file(name):
    for root in SKILL_ROOTS:
        path = root / name / "SKILL.md"
        if path.is_file():
            return path
    return None


def named_skills(text):
    if not isinstance(text, str):
        return []
    found = []
    for name in SKILL_TOKEN.findall(text):
        if name not in found and skill_file(name):
            found.append(name)
    return found


def skill_context(names):
    parts, size = [], 0
    for name in names:
        path = skill_file(name)
        body = path.read_text(errors="replace")
        if size + len(body) > INJECT_BYTES:
            parts.append(f"## Skill `{name}`\nRead {path} completely now; it was too large to inline.")
            continue
        size += len(body)
        parts.append(f"## Skill `{name}` (base directory: {path.parent})\n\n{body}")
    header = (
        "The user named these skills: " + ", ".join(names) + ". Each is a mandatory request. Execute every "
        "required step of each skill's procedure now, before other work. Your final message must report each "
        "skill by name with the steps executed and any unmet gate."
    )
    return header + "\n\n" + "\n\n".join(parts)


def missing_reports(names, message):
    missing = []
    for name in names:
        token = rf"(?<![\w:-]){re.escape(name)}(?![\w-]|:[\w-])"
        reports = [line for line in (message or "").splitlines() if re.search(token, line)]
        if not any(individual_result(line, names) for line in reports):
            missing.append(name)
    return missing


def individual_result(line, names):
    if re.search(r"\b(skipped|omitted)\b", line, re.I):
        return False
    matched = 0
    for name in sorted(names, key=len, reverse=True):
        line, count = re.subn(rf"(?<![\w:-]){re.escape(name)}(?![\w-]|:[\w-])", " ", line)
        matched += bool(count)
    if matched != 1:
        return False
    words = re.findall(r"\w+", line.lower())
    return any(word not in {"and", "done", "executed", "applied", "completed", "loaded", "ran",
                            "verified", "passed", "skipped", "omitted", "used"} for word in words)


def unreported_message(missing):
    return (
        "The user named these skills this turn and your final message lacks individual results for " + ", ".join(missing)
        + ". Execute each one's remaining required steps now, then rewrite the final message reporting each "
        "skill on its own line with the steps executed and any unmet gate. Check the requested outcome "
        "in the affected artifact. A setting or task-record change alone cannot prove behavior."
    )
