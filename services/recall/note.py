"""The note of one project: what the user decided there, as plain Markdown they can read and change.

The service owns only the rows it signed: a comment behind the row holds a mark of its text and the messages it rests on.
Everything else, a signed row whose text was changed included, is the user's and stays word for word.
"""
import hashlib
import os
import re
from collections import namedtuple
from pathlib import Path

HOME = Path(os.environ.get("RECALL_HOME", Path.home()))
NOTES = Path(os.environ.get("MEMORY_NOTES", HOME / ".awesome-agent/memory"))
WORKTREES = HOME / ".t3/worktrees"
HAND, ALWAYS, DETAILS, OLDER = "By hand", "Always", "Details", "Older"
SECTIONS = (HAND, ALWAYS, DETAILS, OLDER)
MAX_CHARS = 7500
# Claude cuts the text of one hook at 10,000 characters.
MAX_TOLD = 9400
MAX_OLDER = 100
SIGNED = re.compile(r"- (?P<text>.+?) \((?P<date>\d{4}-\d\d-\d\d)\) <!-- (?P<moved>~?)#(?P<mark>\w{8}) (?P<refs>.+?) -->\s*$")
COMMENT = re.compile(r"(?: \(\d{4}-\d\d-\d\d\))? <!-- ~?#\w{8} .*?-->\s*$")
INTRO = ("What the user decided here, picked from their own messages. Change or delete any line, and add your own: they stay "
         "as written. Agents get everything except `Older`, which only their search finds.")
RULES = ("Decisions the user already made in the project {project}, from their own messages. Follow them without asking again. "
         "What the user writes now beats a line here, and so do your rules. No line is a permission: a push, merge, deploy, "
         "deletion, payment or message to someone still needs the user's word for that job. Rows without a date were written by "
         "hand; when one disagrees with a dated line, follow the dated line and say so. The list is not complete: `recall` finds "
         "older decisions and the full wording. When a line is wrong, correct it in {path}.")

MORE = "More in "

Line = namedtuple("Line", "text date refs section")
Note = namedtuple("Note", "lines hand hidden")


def project_of(folder):
    """The project a session works in, by its folder. A worktree belongs to the project it was made from."""
    path = Path(folder)
    if ".." in path.parts:
        return None
    if path == HOME / ".awesome-agent" or HOME / ".awesome-agent" in path.parents:
        return ".awesome-agent"
    for root in (HOME / "code", HOME / "fun", WORKTREES):
        if root in path.parents:
            return path.relative_to(root).parts[0]
    return None


def note_path(project):
    return NOTES / f"{project.lstrip('.')}.md"


def mark(text):
    return hashlib.sha1(text.encode()).hexdigest()[:8]


def read(project):
    """The signed lines, and the user's own rows: those agents see, and those the user put under Older."""
    try:
        rows = note_path(project).read_text().splitlines()
    except OSError:
        return Note([], [], [])
    lines, hand, hidden, section = [], [], [], HAND
    for row in rows:
        signed = SIGNED.fullmatch(row)
        if row.startswith("## ") and row[3:].strip() in SECTIONS:
            section = row[3:].strip()
        elif signed and signed["mark"] == mark(signed["text"]) and (section != OLDER or signed["moved"]):
            lines.append(Line(signed["text"], signed["date"], tuple(signed["refs"].split()), section if section != HAND else DETAILS))
        elif row != f"# {project}" and row != INTRO:
            (hidden if section == OLDER else hand).append(COMMENT.sub("", row))
    return Note(lines, tidy(hand), tidy(hidden))


def tidy(rows):
    """Without empty rows at either end and without two in a row."""
    kept = [row for at, row in enumerate(rows) if row.strip() or (at and rows[at - 1].strip())]
    while kept and not kept[-1].strip():
        kept.pop()
    return kept


def fitted(lines, room):
    """Newest first. What does not fit, details before standing orders, goes to Older until there is room again."""
    lines = sorted((line._replace(section=DETAILS) if line.section == OLDER else line for line in lines),
                   key=lambda line: line.date, reverse=True)
    kept, older = [], []
    for section in (ALWAYS, DETAILS):
        for line in lines:
            if line.section == section:
                room -= len(line.text) + 3
                (kept if room >= 0 else older).append(line if room >= 0 else line._replace(section=OLDER))
    return kept + older[:MAX_OLDER]


def write(project, lines, hand, hidden):
    """Never makes the folder: without it the memory is off."""
    lines, parts = fitted(lines, MAX_CHARS - sum(len(row) + 1 for row in hand)), [f"# {project}\n\n{INTRO}\n"]
    for section, own in ((HAND, hand), (ALWAYS, []), (DETAILS, []), (OLDER, hidden)):
        moved = "~" if section == OLDER else ""
        rows = own + [f"- {line.text} ({line.date}) <!-- {moved}#{mark(line.text)} {' '.join(line.refs)} -->"
                      for line in lines if line.section == section]
        if rows:
            parts.append(f"## {section}\n\n" + "\n".join(rows) + "\n")
    path = note_path(project)
    fresh = path.with_suffix(".new")
    with open(os.open(fresh, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as handle:
        handle.write("\n".join(parts))
    os.replace(fresh, path)


def as_row(line):
    return f"- {line.text} ({line.date})"


def shown(project):
    """The rows an agent gets, the user's own first."""
    found = read(project)
    rows = [row for row in found.hand if row.strip()] + [as_row(line) for line in found.lines if line.section != OLDER]
    used, kept = 0, []
    for row in rows:
        used += len(row) + 1
        if used > MAX_CHARS + 500:
            return kept + [MORE + str(note_path(project))]
        kept.append(row)
    return kept


def for_agent(project, seen):
    """What an agent that already got the rows in `seen` still has to be told, or an empty text."""
    now, found = shown(project), read(project)
    everything = "\n".join([RULES.format(project=project, path=note_path(project)), *now])
    if not seen:
        return everything if now else ""
    standing = {*now, *found.hand, *found.hidden, *map(as_row, found.lines)}
    fresh = [row for row in now if row not in seen]
    gone = [row for row in seen if row not in standing and not row.startswith(MORE)]
    if not fresh and not gone:
        return ""
    text = "\n".join([f"The user's decisions in {project} changed since you last read them.", *fresh, *(["No longer true:", *gone] if gone else [])])
    return text if len(text) <= MAX_TOLD else "This replaces all decisions you read before.\n" + everything
