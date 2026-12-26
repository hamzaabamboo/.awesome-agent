#!/usr/bin/env python3
"""Pings the user once for every question an open T3 session has for them, and lists what is still open once a day.

needs_you.py             one pass; launchd starts it every two minutes
needs_you.py --dry-run   prints every open question and what a pass would do now; sends and stores nothing
"""
import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "services/keep-going"))
import keep_going as kg

HOME = Path.home()
CONFIG = ROOT / "shared/needs-you.local.json"
ACCOUNTS = HOME / ".config/agent-usage/accounts.json"
ENVIRONMENT = HOME / ".t3/userdata/environment-id"
STATE = HOME / ".local/state/needs-you/state.json"
PLIST = HOME / "Library/LaunchAgents/com.awesome-agent.needs-you.plist"
LINK = "https://app.t3.codes/threads/{}/{}"
FRESH = timedelta(minutes=2)
FORGET = timedelta(days=30)
STUCK = timedelta(minutes=45)
AWAY = timedelta(minutes=10)
NOON = range(12, 15)
LONGEST = 1500
FROM = "[Automatic message from the harness (services/needs-you), not from the user.]\n\n"
REFUSED = 2
MARK = re.compile(r"^[\s>#*_+-]*(?:\d+[.)]\s*)?[*_]*(?:needs user|external blocker)\b[*_]*\s*(?:[:,.–—-]|$)[*_\s]*", re.I)
NOTHING = re.compile(r"(?:(?:nothing|none|n/a)\b.{0,30}|no(?: action| decision)?(?: needed)?\W*)$", re.I)
ITEM = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s")
LOCAL_LINK = re.compile(r"\[([^\]]+)\]\((?!https?://)[^)]*\)")


def blocks(lines):
    """Paragraphs and code fences of a message, each as its list of lines."""
    found, fenced = [[]], False
    for line in lines:
        fence = line.lstrip().startswith("```")
        if fenced or fence:
            if fence and not fenced:
                found.append([])
            found[-1].append(line)
            if fence and fenced:
                found.append([])
            fenced = fenced != fence
        elif not line.strip():
            found.append([])
        else:
            if MARK.match(line) and found[-1]:
                found.append([])
            found[-1].append(line)
    return [block for block in found if block]


def own_lines(block):
    """The lines that belong to a marked line; in a list, the next item is another matter."""
    item = ITEM.match(block[0])
    for number, line in enumerate(block[1:], 1):
        after = item and ITEM.match(line)
        if after and len(after[1]) <= len(item[1]):
            return block[:number]
    return block


def question_in(text):
    """What a message asks under its "Needs user:" or "External blocker:" lines, "" when they take it back, None without such a line."""
    parts, marked, rest = [], False, blocks(text.split("\n"))
    while rest:
        block = own_lines(rest.pop(0))
        if not MARK.match(block[0]):
            continue
        marked = True
        asked = ["\n".join([MARK.sub("", block[0], count=1), *block[1:]]).strip()]
        while rest and not MARK.match(rest[0][0]) and (
                not asked[-1] or asked[-1].endswith(":") or ITEM.match(asked[-1]) and ITEM.match(rest[0][0])):
            asked.append("\n".join(rest.pop(0)).strip())
        whole = "\n".join(filter(None, asked))
        if whole.count("**") % 2:
            whole = "".join(whole.rsplit("**", 1))
        if whole and not NOTHING.match(whole):
            parts.append(whole)
    return "\n\n".join(parts) if marked else None


def tidy(text):
    text = LOCAL_LINK.sub(r"\1", text).strip()
    return text if len(text) <= LONGEST else text[:LONGEST].rsplit(" ", 1)[0] + " … (the rest is in the chat)"


def key_of(*parts):
    return hashlib.sha256("\n".join(map(str, parts)).encode()).hexdigest()[:24]


def request_ask(db, request):
    """A question card or an approval that T3 itself shows in the chat."""
    row = db.execute("select payload_json from orchestration_v2_projection_turn_items where node_id = ?"
                     " and type in ('user_input_request', 'approval_request') order by ordinal desc limit 1", (request["node_id"],)).fetchone()
    card = json.loads(row[0]) if row else {}
    questions = card.get("questions") or []
    options = [[option["label"] for option in question.get("options") or []] for question in questions]
    if len(questions) == 1:
        text, answers = questions[0]["question"], options[0]
    elif questions:
        text = "\n".join(f"{number}. {question['question']}" + (f" ({' / '.join(labels)})" if labels else "")
                         for number, (question, labels) in enumerate(zip(questions, options), 1))
        answers = []
    else:
        text, answers = f"May I do this?\n{card.get('prompt') or request['kind']}", ["Approve", "Decline"]
    return {"key": key_of(request["runtime_request_id"]), "at": kg.moment(request["created_at"]), "question": text, "options": answers}


def written_by_user(db, thread_id):
    """The user's own newest message in a session: its id and time. Agents, timers and /compact are not the user."""
    for row in db.execute("select payload_json, updated_at from orchestration_v2_projection_turn_items where thread_id = ?"
                          " and type = 'user_message' and case when json_valid(payload_json) then json_extract(payload_json, '$.createdBy') end = 'user' order by ordinal desc limit 50", (thread_id,)):
        message = json.loads(row[0])
        if not str(message.get("messageId")).startswith(kg.TIMER) and (message.get("text") or "").strip() != "/compact":
            return message.get("messageId"), kg.moment(row[1])
    return None, None


def standing_question(db, thread_id):
    """The newest question since the user last wrote. Only they or a newer line of the session itself end it, never another agent's message."""
    message, wrote = written_by_user(db, thread_id)
    for run in db.execute("select * from orchestration_v2_projection_runs where thread_id = ? and status = 'completed'"
                          " order by ordinal desc limit 200", (thread_id,)):
        last = db.execute("select payload_json, updated_at from orchestration_v2_projection_turn_items where run_id = ?"
                          " and type = 'assistant_message' order by ordinal desc limit 1", (run["run_id"],)).fetchone()
        if last is None:
            continue
        at = kg.moment(last[1])
        if wrote and at < wrote:
            break
        question = question_in(json.loads(last[0]).get("text") or "")
        if question is not None:
            return [{"key": key_of(thread_id, message, question), "at": at, "question": question, "options": [],
                     "account": run["provider_instance_id"]}] if question else []
    return []


def look(db, thread_id):
    """Everything a session waits for: open cards and approvals, and the question in its last words to the user."""
    cards = db.execute("select * from orchestration_v2_projection_runtime_requests where thread_id = ? and status = 'pending'"
                       " order by created_at", (thread_id,)).fetchall()
    return [request_ask(db, card) for card in cards] + standing_question(db, thread_id)


def seen(thread, at):
    """T3 stores how far the user has read; the time they opened the chat is kept apart."""
    opened = (thread.get("opens") or {}).get("openedAt")
    read = kg.moment(thread.get("lastVisitedAt"))
    return bool(read and read >= at or opened and opened / 1000 >= at.timestamp())


def is_private(db, thread, account, folders):
    """Whether the content belongs to the user's employer. When that cannot be read, it counts as private."""
    try:
        managed = json.loads(ACCOUNTS.read_text())["managed"] if ACCOUNTS.exists() else None
    except (OSError, ValueError, KeyError, TypeError):
        return True
    if managed and managed in (account, thread.get("providerInstanceId")):
        return True
    project = db.execute("select workspace_root from projection_projects where project_id = ?", (thread.get("projectId"),)).fetchone()
    if project is None:
        return True
    places = [Path(place) for place in (project[0], thread.get("worktreePath")) if place]
    private = [Path(folder).expanduser() for folder in folders]
    return any(folder == place or folder in place.parents for folder in private for place in places)


def open_sessions(db, now):
    rows = db.execute("select thread_id from orchestration_v2_projection_threads where deleted_at is null and archived_at is null"
                      " and coalesce(json_extract(payload_json, '$.lineage.relationshipToParent'), '') != 'subagent'"
                      " and coalesce(json_extract(payload_json, '$.settledOverride'), '') != 'settled'").fetchall()
    return {row[0]: known for row in rows for known in [kg.listed(db, row[0], now)] if known}


def survey(db, now, folders, environment):
    """What every open session asks, complete enough to send; None for a session that cannot be read."""
    found = {}
    for thread_id, (title, thread) in open_sessions(db, now).items():
        try:
            asks = look(db, thread_id)
            for ask in asks:
                private = is_private(db, thread, ask.get("account"), folders)
                ask.update(thread=thread_id, who=title, seen=seen(thread, ask["at"]), private=private,
                           question="" if private else tidy(ask["question"]), options=[] if private else ask["options"],
                           link=LINK.format(environment, quote(thread_id, safe="")))
            found[thread_id] = asks
        except (ValueError, KeyError, TypeError) as error:
            print(f"{thread_id}: unreadable: {error!r}", file=sys.stderr)
            found[thread_id] = None
    return found


def message(ask):
    return {name: ask[name] for name in ("key", "who", "question", "options", "link", "private")}


def ending(db, known, now, found):
    """How a sent question that is no longer asked ended: content for "done", or None while that cannot be told."""
    if known["thread"] in found:
        if found[known["thread"]] is None:
            return None
    elif kg.listed(db, known["thread"], now + timedelta(days=36500)):
        return None
    wrote = written_by_user(db, known["thread"])[1]
    replied = known.get("card") or wrote and wrote > kg.moment(known["at"])
    return {} if replied else {"text": f"~~**{known['who']}**~~ · no longer open"}


def stuck_messages(db, now, environment):
    """One line per open session with messages that have waited too long behind its running turn."""
    lines = []
    for thread_id, title in db.execute("select distinct r.thread_id, t.title from orchestration_v2_projection_runs r"
                                       " join orchestration_v2_projection_threads t on t.thread_id = r.thread_id"
                                       " where r.status = 'running' order by t.title").fetchall():
        waiting = [kg.moment(row[0]) for row in db.execute("select requested_at from orchestration_v2_projection_runs where thread_id = ?"
                                                           " and status = 'queued' and coalesce(json_extract(payload_json, '$.queueHeld'), 0) = 0"
                                                           " order by requested_at", (thread_id,)) if now - kg.moment(row[0]) > STUCK]
        if waiting and kg.listed(db, thread_id, now):
            count = "1 message" if len(waiting) == 1 else f"{len(waiting)} messages"
            lines.append(f"- [{title}](t3-thread://v2/{environment}/{thread_id}): {count}, the oldest since {waiting[0].astimezone():%H:%M}")
    return lines


def daily(db, state, now, call, tell, save, asks, environment):
    """At noon, one list of open questions for the user, and one of stuck messages for the session that hands out work."""
    local, results = now.astimezone(), []
    today = f"{local:%Y-%m-%d}"
    if local.hour not in NOON:
        return results
    if state.get("listed") != today:
        items = [{**{name: ask[name] for name in ("who", "question", "options", "link", "private")}, "since": kg.stamp(ask["at"])} for ask in asks]
        taken = call("digest", {"day": today, "from": environment, "items": items})
        if taken is not False:
            state["listed"] = today
            save(state)
        results.append((f"{len(items)} open", "list later" if taken is False else "list", today))
    if state.get("queues") != today:
        lines = stuck_messages(db, now, environment)
        target = lines and kg.messenger(db, state, [], now)
        if not lines or target and tell(target, f"{FROM}These messages have waited more than 45 minutes behind a running turn. "
                                        "See to it that each one is read; pass nothing on to the user.\n" + "\n".join(lines)) is not False:
            state["queues"] = today
            save(state)
            results += [(f"{len(lines)} sessions", "queues", today)] * bool(lines)
    return results


def watch(db, state, now, reached, late, tell, online, save):
    """Tells the session that hands out work when no ping has got through for ten minutes, and once more when they do again."""
    away, clock = state.get("away"), lambda time: f"{time.astimezone():%a %H:%M}"
    if reached and not away:
        return []
    if reached:
        waited = "1 question" if len(away["waited"]) == 1 else f"{len(away['waited'])} questions"
        text = (f"{FROM}The pings for the user get through again since {clock(now)}. They had stopped at {clock(kg.moment(away['since']))}; "
                f"{waited} had to wait and went out now, unless answered meanwhile. Nothing to do.")
        target = away.get("told") and kg.messenger(db, state, [], now)
        if away.get("told") and (not target or tell(target, text) is False):
            return [("pings", "back later", away["since"])]
        del state["away"]
        save(state)
        return [("pings", "back", away["since"])] if away.get("told") else []
    if not away or not away.get("told") and now - kg.moment(away["checked"]) > kg.PASS_GAP:
        away = state["away"] = {"since": kg.stamp(now), "waited": []}
    away.update(checked=kg.stamp(now), waited=sorted({*away["waited"], *late}))
    if away.get("told") or now - kg.moment(away["since"]) < AWAY or not online():
        return []
    target = kg.messenger(db, state, [], now)
    text = (f"{FROM}No ping for the user has got through since {clock(kg.moment(away['since']))}: the computer that sends them cannot be reached, "
            f"or its sending command fails. The alarm for this Mac runs there too, so nobody hears when this Mac stops. "
            f"Open questions waiting to be sent: {len(away['waited'])}. Find out why and get it running again; the user is needed only for what "
            "nobody else can do, such as switching that computer on.")
    if not target or tell(target, text) is False:
        return [("pings", "away later", away["since"])]
    away["told"] = True
    save(state)
    return [("pings", "away", away["since"])]


def run_pass(db, state, now, call, save, folders=(), environment="here", tell=lambda *_: True, probe=lambda: True, online=lambda: True):
    found, results, line = survey(db, now, folders, environment), [], {}

    def attempt(verb, content):
        """After the first call that did not get through, the rest of a pass waits."""
        if line.get("open") is False:
            return False
        taken = call(verb, content)
        line["open"] = taken is not False
        return taken

    asks = sorted((ask for asks in found.values() for ask in asks or []), key=lambda ask: ask["at"])
    current = {ask["key"] for ask in asks}
    for key, known in list(state["asks"].items()):
        verb, content = None, {}
        if known["status"] == "sent" and key not in current:
            content = ending(db, known, now, found)
            verb = "done" if content is not None else None
        elif known["status"] == "done" and key in current:
            verb = "reopen"
        elif known["status"] != "sent" and key not in current and now - kg.moment(known["at"]) > FORGET:
            del state["asks"][key]
        if verb:
            taken = attempt(verb, {"key": key, **content}) is not False
            if taken:
                known["status"] = "done" if verb == "done" else "sent"
                save(state)
            results.append((known["who"], verb if taken else f"{verb} later", key))
    for ask in asks:
        if ask["key"] in state["asks"]:
            continue
        if ask["seen"]:
            action = "seen"
        elif now - ask["at"] < FRESH:
            action = "wait"
        else:
            action = {True: "sent", None: "refused", False: "later"}[attempt("send", message(ask))]
        if action in ("sent", "seen", "refused"):
            state["asks"][ask["key"]] = {"thread": ask["thread"], "who": ask["who"], "at": kg.stamp(ask["at"]), "status": action,
                                         **({"card": True} if "account" not in ask else {})}
            save(state)
        results.append((ask["who"], action, ask["key"]))
    late = [key for _, action, key in results if action == "later"]
    results += daily(db, state, now, attempt, tell, save, asks, environment)
    results += watch(db, state, now, line["open"] if "open" in line else probe(), late, tell, online, save)
    save(state)
    return results


def caller(command):
    """Runs the sending command: True when taken, None when refused for good, False to try again. It knows each key, so repeating is safe."""
    def call(verb, content):
        try:
            done = subprocess.run([*command, verb], input=json.dumps(content, ensure_ascii=False), capture_output=True, text=True, timeout=45)
        except (OSError, subprocess.TimeoutExpired) as error:
            print(f"{verb}: {type(error).__name__}", file=sys.stderr)
            return False
        if done.returncode:
            print(f"{verb}: exit {done.returncode}: {done.stderr.strip()[-200:]}", file=sys.stderr)
        return True if done.returncode == 0 else None if done.returncode == REFUSED and explained(done.stdout) else False
    return call


def explained(output):
    """Whether the sending command itself refused; a missing or broken script ends with the same code, but without its line of JSON."""
    try:
        return json.loads(output)["ok"] is False
    except (ValueError, KeyError, TypeError):
        return False


def reaches(address):
    """One plain connection to the computer that sends, given as "host:port". Without an address the command runs on this Mac."""
    if not address:
        return True
    host, _, port = address.rpartition(":")
    try:
        socket.create_connection((host, int(port)), timeout=8).close()
    except (OSError, ValueError):
        return False
    return True


def save_state(state):
    fresh = STATE.with_suffix(".new")
    fresh.write_text(json.dumps(state, indent=1, ensure_ascii=False))
    fresh.replace(STATE)


def load_state():
    try:
        state = json.loads(STATE.read_text())
        state["asks"].items()
        return state
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {"asks": {}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    config = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
    place = {"folders": config.get("private_folders", []), "environment": ENVIRONMENT.read_text().strip()}
    if args.dry_run:
        with kg.open_database() as db:
            shown = {ask["key"]: message(ask) for asks in survey(db, now, **place).values() for ask in asks or []}
            for who, action, key in run_pass(db, load_state(), now, lambda *_: True, lambda _: None, **place):
                print(json.dumps({"action": action, "who": who, **shown.get(key, {"key": key})}, ensure_ascii=False))
            print("\n".join(["Messages waiting behind a running turn:", *(stuck_messages(db, now, place["environment"]) or ["none"])]))
        return
    if not PLIST.exists() or not config.get("command"):
        sys.exit("Not turned on here; run install.sh")
    with STATE.with_name("lock").open("w") as lock, kg.open_database() as db, STATE.with_name("log.jsonl").open("a") as log:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        for who, action, key in run_pass(db, load_state(), now, caller([os.path.expanduser(part) for part in config["command"]]), save_state,
                                         tell=kg.send, probe=lambda: reaches(config.get("reach")),
                                         online=lambda: kg.answers(kg.HOSTS["claudeAgent"]), **place):
            if action not in ("seen", "wait") and "later" not in action:
                log.write(json.dumps({"now": kg.stamp(now), "who": who, "action": action, "key": key}, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
