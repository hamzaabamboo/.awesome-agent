#!/usr/bin/python3
"""Keeps the note of each project up to date from the user's own messages.

memory.py retain                        reads the new messages of every project that is due; --wait N first waits N seconds
memory.py retain --project NAME         reads them now; --days N starts that many days back
memory.py show NAME                     what an agent gets when it starts in that project

Retain picks out decisions, reflect lets a newer one replace the older line, and a second look compares every new line with
the messages behind it. A line without a message behind it is refused.
"""
import argparse
import fcntl
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import note
import past
from common import HIDDEN, redact

FOLDER = past.DB.parent
STATE, LOG = FOLDER / "memory.json", FOLDER / "memory-log.jsonl"
USAGE = past.HOME / ".agents/skills/agent-usage/scripts/agent_usage.py"
ACCOUNTS = past.HOME / ".config/agent-usage/accounts.json"
QUIET_SECONDS = int(os.environ.get("MEMORY_QUIET", "600"))
ROUNDS = 20
FIRST_DAYS = 14
SOURCES = "('claude', 'codex', 't3')"
BATCH = 60
PROJECTS_PER_RUN = 3
MESSAGE_START, MESSAGE_END, BEFORE_START, BEFORE_END = 1000, 600, 250, 650
MOST_REFS = 8
SHORTEST, LONGEST = 12, 240
# A yes to one job must never turn into a standing permission, so an order to an agent to put something live or to ask less is
# refused, unless it forbids that or leaves it to the user. A line about what users or the product do is no such order.
AGENT = r"(?:agents?|you|claude|codex)"
PRODUCT = re.compile(rf"(?!(?:the |an? |each |every |all )?(?:coding )?{AGENT}\b)(?:the|an?|each|every|all|any|users?|guests?|customers?|visitors?|members?"
                     r"|people|anyone|everyone|admins?|fans?|players?)\b", re.I)
LIVE = (r"(?:deploy(?:s|ing)?|(?:push|merg)(?:es|e|ing|s)?\b(?=.*\b(?:main|master|branch|branches|git|github|commits?|changes?|production|prod|pull requests?|prs?|remote)\b)"
        r"|(?:publish|ship|releas)(?:es|e|ing|s|ping)?\b(?=.*\b(?:features?|versions?|changes?|builds?|fix(?:es)?|updates?|app|site|package|production|live|main|npm|right away)\b)"
        r"|(?:put|bring|roll)s?\b(?=.*\b(?:live|out|online)\b))")
ASK_LESS = (r"(?:(?:do not|don't|never|stop|not) ask(?:ing)?\b|no need to ask|need(?:s)? no (?:approval|permission|confirmation)|skip(?:ping)? (?:the )?(?:approval|confirmation|review|question)"
            r"|without (?:asking|approval|permission|confirmation|waiting|review)|on (?:their|its|your) own\b|pre-?approved|(?:has|have|standing|full) permission|(?:allowed|free) to\b)")
ORDER = re.compile(rf"\b{LIVE}|{ASK_LESS}", re.I)
TO_AGENT = re.compile(rf"\b{AGENT}\s+(?:\w+\s+){{0,4}}?(?:{LIVE}|{ASK_LESS})", re.I)
FORBIDS = re.compile(r"\b(?:never|do not|don't|does not|must not|may not|should not|cannot|not allowed to|only)\s+(?:\w+\s+){0,3}$", re.I)
ASKS = re.compile(r"\b(?:only (?:when|after|if|once) the user|unless the user|until the user|(?<!not )(?<!n't )(?<!never )ask(?:s|ing)? the user (?:first|before))", re.I)
PLAIN_VALUE = re.compile(r"(?:(?:required|optional|visible|not|never|only|sent|kept|set|reset|a|an|the|in|on|at|by|for|with|and|or)\b|[a-z]{3,}(?:ed|en|own)\b(?= [a-z]))", re.I)
SCHEMA = {"type": "object", "required": ["changes"], "properties": {"changes": {"type": "array", "items": {
    "type": "object", "required": ["change", "messages"], "properties": {
        "change": {"enum": ["add", "replace", "remove"]},
        "line": {"type": "integer", "description": "Number of the line to replace or remove."},
        "text": {"type": "string", "description": "The new line."},
        "always": {"type": "boolean", "description": "True when nearly every job in this project needs it."},
        "messages": {"type": "array", "items": {"type": "string"}, "description": "Ids of the user's messages that say it."}}}}}}
ORDERS = """You keep the memory of one project for the AI agents who work in it. Agents forget everything between sessions. You get the lines that stand in the memory now, and the user's new messages, oldest first. Under a message, "before" is the end of what the agent had just said: it explains what a short answer such as "A" or "yes, do that" is about, but it is not the user's word. Rows the user wrote into the memory by hand stand above the numbered lines: never repeat or change them.

Write down only what an agent in a later session would get wrong without it:
- what the user decided about the product: names, wording, looks, behaviour, scope, order, data;
- what the user rejected or does not want;
- how the user wants work done in this project from now on, and which tools, places or services to use;
- a correction the user had to give more than once.

Leave out:
- every permission or approval, such as "go", "ship it", "merge", "just do it", "I'm the only user". It counts for that one job only;
- orders that are finished once carried out, bug reports, status, questions, moods and complaints;
- limits meant for one job, such as "no review now" or "stop";
- which AI model, effort or account to use: a router decides that;
- how agents should behave in every project, such as how to talk, ask, test, commit, delegate or clean up: their rules file covers that. Keep an order about work only when it is about this project in particular;
- decisions about a different project or product mentioned in passing: keep only decisions about the Project named at the top, and never invent or combine project names the user did not write;
- what only the agent said, unless the user's answer accepts it;
- passwords, keys, addresses, phone numbers, health, money and private matters of people;
- anything you are not sure about. Most messages hold nothing to keep.

A newer message beats an older one, and beats a line decided before it; compare the times. When it changes a decision, replace that line; do not add a second one. When it takes a decision back, remove the line. When a message confirms a line that already stands, change nothing. Merge lines about the same thing.

Each line is one plain English sentence of at most 160 characters that an agent understands without the conversation. Name the page, part or feature it is about. State it as an instruction or a fact, without swearing, quotes, dates or reasons you guess. Keep product names, Japanese terms and ids exactly as written. Give the ids of the messages it rests on."""


CHECK_SCHEMA = {"type": "object", "required": ["changes"], "properties": {"changes": {"type": "array", "items": {
    "type": "object", "required": ["line", "change", "reason"], "properties": {
        "line": {"type": "integer"},
        "change": {"enum": ["drop", "trim"]},
        "reason": {"enum": ["unsupported", "one job", "habit", "permission", "model", "done", "private", "other project"]},
        "text": {"type": "string", "description": "For trim: the line with only what the messages say."}}}}}}
CHECK = """You check new lines for the memory of one project. AI agents follow each line without asking again, so a wrong line does damage. For each numbered line you get the user's messages it rests on; "before" is the end of what the agent had just said, for context.

Trim a line that says more than the messages do: return it with only what the user said or clearly accepted. Drop a line when nothing useful is left, or when:
- "one job": the order was about the job at hand, such as how to carry it out right now, and says nothing about later work;
- "habit": it tells agents how to behave in every project, such as talking, asking, testing, commits, delegating, cleaning up or using skills, and nothing about this project in particular;
- "permission": it can be read as leave to do something, or to reach some computer or account, without asking;
- "model": it picks an AI model, effort or account;
- "done": it describes a finished step, a state or a bug, not a lasting decision;
- "private": it holds something private about a person that agents do not need.
- "other project": it is about a different project than the one named at the top, or invents or combines a project label the user did not write.
What the product is, does, looks like or is called stays when the messages support it, also when it was said as an order or a complaint. Short, rude or sloppy messages are normal. Leave out every line that is fine."""


def load(path, empty):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return empty


def save_state(state):
    fresh = STATE.with_suffix(".new")
    fresh.write_text(json.dumps(state, indent=1))
    os.replace(fresh, STATE)


def record(entry):
    with open(LOG, "a") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def ends(text, start, end):
    """A long text without its middle: a decision often stands behind a long paste."""
    return text if len(text) <= start + end else f"{text[:start]} … {text[-end:]}"


def words_before(t3, thread, message):
    """The end of the last thing the agent said before this message."""
    row = t3 and t3.execute("""select coalesce(m.search_text, json_extract(m.payload_json,'$.text')) from orchestration_v2_projection_messages m
        where m.thread_id = ? and m.role = 'assistant' and m.created_at <
            (select created_at from orchestration_v2_projection_messages where message_id = ?)
        order by m.created_at desc limit 1""", (thread, message)).fetchone()
    return ends(" ".join(redact(row[0] or "").split()), BEFORE_START, BEFORE_END) if row else ""


def place(db, mine):
    """How far a project was read: the number of the last message, or a time after the index was rebuilt with new numbers."""
    if "id" not in mine:
        return mine
    row = db.execute("select source || ':' || ref from item where id = ?", (mine["id"],)).fetchone()
    top = db.execute("select coalesce(max(id), 0) from item").fetchone()[0]
    same = row[0] == mine["ref"] if row else top >= mine["id"]
    return mine if same else {"since": [mine["ts"], 0], "tried": mine.get("tried", 0)}


def new_messages(db, project, mine, limit=BATCH):
    """The next messages by time. By number, a message that reached the index late is still new."""
    return db.execute(f"""select ts, source, ref, text, thread, id from item where project = ? and source in {SOURCES}
        and id > ? and id <= ? and (ts, id) > (?, ?) order by ts, id limit ?""",
                      (project, mine.get("id", 0), mine.get("upto") or sys.maxsize, *mine.get("since", (0, 0)), limit)).fetchall()


def said_at(db, refs):
    """The time of the newest message behind a line."""
    times = [db.execute("select ts from item where source = ? and ref = ?", tuple(ref.split(":", 1))).fetchone() for ref in refs]
    return max((row[0] for row in times if row), default=0)


def clock(ts):
    return f"{datetime.fromtimestamp(ts):%Y-%m-%d %H:%M}"


def question(db, project, now, messages, t3):
    parts, last = [f"Project: {project}"], None
    if now.hand:
        parts += ["\nWritten by the user by hand:", redact("\n".join(now.hand))]
    parts.append("\nThe memory now:")
    parts += [f"{number}. {line.text} (decided {clock(said_at(db, line.refs)) if said_at(db, line.refs) else line.date})"
              for number, line in enumerate(now.lines, 1)] or ["(empty)"]
    parts.append("\nThe user's new messages:")
    for number, (ts, source, ref, text, thread, _) in enumerate(messages, 1):
        parts.append(f"\n[m{number}] {clock(ts)}\n{ends(text, MESSAGE_START, MESSAGE_END)}")
        before = words_before(t3, thread, ref) if source == "t3" else ""
        if before and before != last:
            parts.append(f"before: {before}")
        last = before or last
    return "\n".join(parts)


def route():
    """The model and the account folder; none for the account Claude uses by itself."""
    found = subprocess.run([sys.executable, str(USAGE), "--route-only", "--json"], capture_output=True, timeout=20)
    target = json.loads(found.stdout)["targets"]["small"]
    if not target["model"].startswith("claude"):
        raise ValueError("no Claude account has room now")
    return target["model"], past.HOME / ".claude-work" if target["providerInstanceId"] == load(ACCOUNTS, {}).get("managed") else None


def ask(text, orders, schema):
    """The model's changes. It gets no tools, no rules file and no hooks, and leaves no session behind."""
    if not note.NOTES.is_dir():
        raise ValueError("the memory was turned off")
    model, account = route()
    command = ["claude", "-p", "--model", model, "--effort", "medium", "--safe-mode", "--tools", "", "--no-chrome", "--strict-mcp-config",
               "--setting-sources", "", "--no-session-persistence", "--system-prompt", orders, "--json-schema", json.dumps(schema),
               "--output-format", "json"]
    path = f"{past.HOME}/.local/bin:/opt/homebrew/bin:{os.environ.get('PATH', '')}"
    env = {**{name: value for name, value in os.environ.items() if not name.startswith(("CLAUDE", "ANTHROPIC"))},
           "PATH": path, "MEMORY_OFF": "1", "DO_NOT_TRACK": "1", **({"CLAUDE_CONFIG_DIR": str(account)} if account else {})}
    done = subprocess.run(command, input=text, capture_output=True, text=True, timeout=240, env=env, cwd=FOLDER)
    reply = json.loads(done.stdout)
    if reply.get("is_error") or not isinstance(reply.get("structured_output"), dict):
        raise ValueError("no usable answer")
    return reply["structured_output"]["changes"], reply["usage"]


def is_secret(text):
    clean = redact(text)
    if clean == text:
        return False
    start = next(at for at, (left, right) in enumerate(zip(text + " ", clean + " ")) if left != right)
    return clean.count(HIDDEN) != 1 or not PLAIN_VALUE.match(text[start:])


def is_permission(text):
    """Whether an agent could read this as standing leave to put something live or to ask less."""
    if ASKS.search(text):
        return False
    found = (TO_AGENT if PRODUCT.match(text) else ORDER).finditer(text)
    return any(re.match(r"(?:do not|don't|never|stop|not) ask", hit[0], re.I) or not FORBIDS.search(text[:hit.start()]) for hit in found)


def refusal(text, others):
    """Why this text may not stand in a note, or an empty text."""
    return ("secret" if "<!--" in text or is_secret(text)
            else "length" if not SHORTEST <= len(text) <= LONGEST
            else "permission" if is_permission(text)
            else "known" if any(line and line.text == text for line in others) else "")


def apply(db, lines, changes, messages):
    """The memory after the changes, newest first, which line each new one replaced, and what happened to each change. A line
    whose new text is refused goes: it is out of date."""
    lines, fresh, replaced, log = list(lines), [], {}, []
    for change in changes:
        text, kind = " ".join(str(change.get("text") or "").split()), change.get("change")
        numbers = [int(ref[1:]) for ref in change.get("messages", []) if re.fullmatch(r"m\d+", str(ref))]
        rest_on = [messages[number - 1] for number in numbers if 0 < number <= len(messages)]
        place = change.get("line") or 0
        old = lines[place - 1] if kind != "add" and 0 < place <= len(lines) else None
        said = max((row[0] for row in rest_on), default=0)
        unfounded = ("no message behind it" if not rest_on else "no such line" if kind != "add" and old is None
                     else "older than the line" if old and said < said_at(db, old.refs) else "")
        others = [line for line in lines + fresh if line is not old]
        refused = unfounded or ("" if kind == "remove" else refusal(text, others))
        log.append({"change": kind, "text": "" if is_secret(text) else text, "was": old.text if old else "", "refused": refused})
        if unfounded or (refused and kind == "add"):
            continue
        if old:
            lines[place - 1] = None
        if refused or kind == "remove":
            continue
        refs = tuple(dict.fromkeys((old.refs if old else ()) + tuple(f"{row[1]}:{row[2]}" for row in rest_on)))
        fresh.insert(0, note.Line(text, f"{datetime.fromtimestamp(said):%Y-%m-%d}", refs[-MOST_REFS:],
                                  note.ALWAYS if change.get("always") else note.DETAILS))
        if old:
            replaced[text] = old
    return [line for line in fresh + lines if line], replaced, log


def evidence(db, t3, project, lines):
    parts = [f"Project: {project}"]
    for number, line in enumerate(lines, 1):
        parts.append(f"\n{number}. {line.text}")
        for source, _, ref in (each.partition(":") for each in line.refs):
            row = db.execute("select text, thread from item where source = ? and ref = ?", (source, ref)).fetchone()
            if row:
                before = words_before(t3, row[1], ref) if source == "t3" else ""
                parts.append(f"   user: {ends(row[0], MESSAGE_START, MESSAGE_END)}" + (f"\n   before: {before[-BEFORE_END:]}" if before else ""))
    return "\n".join(parts)


def second_look(db, t3, project, before, after, replaced):
    """The memory with every new line cut back to what the messages say, and what was changed. A dropped line gives its place
    back to the one it replaced."""
    new = [line for line in after if line not in before]
    if not new:
        return after, [], {}
    found, usage = ask(evidence(db, t3, project, new), CHECK, CHECK_SCHEMA)
    log = []
    for each in found:
        place = each.get("line") or 0
        if not 0 < place <= len(new) or new[place - 1] not in after:
            continue
        line, text = new[place - 1], " ".join(str(each.get("text") or "").split())
        trimmed = each.get("change") == "trim" and not refusal(text, [other for other in after if other != line])
        spot, back = after.index(line), replaced.get(line.text)
        instead = [line._replace(text=text)] if trimmed else [back] if back else []
        after = after[:spot] + instead + after[spot + 1:]
        log.append({"change": "trim" if trimmed else "drop", "text": text if trimmed else "", "was": line.text, "refused": "",
                    "why": each.get("reason")})
    return after, log, usage


def stamp(path):
    return path.stat().st_mtime_ns if path.exists() else 0


def retain(db, t3, project, state):
    """Reads one batch of new messages. True when more are waiting."""
    mine = state[project] = place(db, state.get(project) or beginning(FIRST_DAYS))
    mine.setdefault("upto", db.execute("select coalesce(max(id), 0) from item").fetchone()[0])
    messages = new_messages(db, project, mine)
    if messages:
        mine["tried"] = time.time()
        save_state(state)
        path, now = note.note_path(project), note.read(project)
        before = stamp(path)
        changes, usage = ask(question(db, project, now, messages, t3), ORDERS, SCHEMA)
        after, replaced, log = apply(db, now.lines, changes, messages)
        after, checked, more = second_look(db, t3, project, now.lines, after, replaced)
        if stamp(path) != before or not note.NOTES.is_dir():
            return False
        if after != now.lines:
            note.write(project, after, now.hand, now.hidden)
        read = sum(each.get(name) or 0 for each in (usage, more)
                   for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
        record({"at": time.time(), "project": project, "messages": len(messages), "changes": log + checked,
                "tokens": [read, sum(each.get("output_tokens") or 0 for each in (usage, more))]})
    if len(messages) == BATCH:
        mine["since"] = [messages[-1][0], messages[-1][5]]
    else:
        ref, ts = db.execute("select source || ':' || ref, ts from item where id = ?", (mine["upto"],)).fetchone() or ("", time.time())
        state[project] = {"id": mine["upto"], "ref": ref, "ts": ts, "tried": mine.get("tried", 0)}
    save_state(state)
    return len(messages) == BATCH


def beginning(days):
    return {"since": [time.time() - days * 86400, 0]}


def waiting(db, state):
    """Projects with a message nobody has read, and the seconds until each may be read, the soonest first."""
    found = []
    for project, in db.execute(f"select distinct project from item where source in {SOURCES}").fetchall():
        mine = place(db, state.get(project) or beginning(FIRST_DAYS))
        if new_messages(db, project, mine, 1):
            found.append((max(0, mine.get("tried", 0) + QUIET_SECONDS - time.time()), project))
    return sorted(found)


def locked(name, wait=False):
    """The open lock file, or None when another process holds it."""
    handle = open(FOLDER / name, "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        return handle
    except BlockingIOError:
        handle.close()
        return None


def read_due(project="", days=0):
    """Reads what is due and says how long to wait for the rest: None when nothing is left, or another process is at it."""
    lock = locked("memory.lock", wait=bool(project))
    if lock is None:
        return None
    with lock:
        db, state = past.connect(), load(STATE, {})
        past.refresh(db)
        t3 = past.open_t3() if past.T3.exists() else None
        if days:
            state[project] = beginning(days)
        for name in [project] if project else [name for wait, name in waiting(db, state) if not wait][:PROJECTS_PER_RUN]:
            try:
                while retain(db, t3, name, state):
                    pass
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.SubprocessError) as error:
                record({"at": time.time(), "project": name, "failed": type(error).__name__})
                if project:
                    raise
        past.refresh(db)
        rest = waiting(db, state)
        return rest[0][0] if rest and not project else None


def run(project="", days=0, wait=0):
    """One process stays to read the last words before a break, which no later turn would have read."""
    if wait:
        time.sleep(wait)
    if not note.NOTES.is_dir():
        return
    os.umask(0o077)
    FOLDER.mkdir(parents=True, exist_ok=True)
    rest, watch = read_due(project, days), None
    for _ in range(ROUNDS):
        watch = watch or (locked("memory-wait.lock") if rest is not None else None)
        if watch is None or rest is None:
            return
        time.sleep(rest + 1)
        if not note.NOTES.is_dir():
            return
        rest = read_due()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["retain", "show"])
    parser.add_argument("name", nargs="?", default="")
    parser.add_argument("--project", default="")
    parser.add_argument("--days", type=int, default=0)
    parser.add_argument("--wait", type=int, default=0)
    args = parser.parse_args()
    if args.action == "show":
        print(note.for_agent(args.name or args.project, []) or "No decisions kept for this project yet.")
    else:
        run(args.project, args.days, args.wait)


if __name__ == "__main__":
    main()
