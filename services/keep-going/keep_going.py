#!/usr/bin/env python3
"""Continues T3 sessions that stopped on a usage limit or a dropped connection: one message per stop.

keep_going.py             one pass; launchd starts it every two minutes
keep_going.py --dry-run   prints what a pass would do now; sends and stores nothing
keep_going.py --at TIME   the same for an earlier moment, such as 2026-12-25T19:00+09:00
"""
import argparse
from datetime import datetime, timedelta, timezone
import fcntl
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "meta"))
import work_ticks

HOME = Path.home()
DATABASE = HOME / ".t3/userdata/statev2.sqlite"
T3 = HOME / ".t3/bin/t3"
SETTINGS = HOME / ".t3/userdata/settings.json"
STATE = HOME / ".local/state/keep-going/state.json"
PLIST = HOME / "Library/LaunchAgents/com.awesome-agent.keep-going.plist"
LOG = STATE.with_name("log.jsonl")
HOSTS = {"claudeAgent": "api.anthropic.com", "codex": "chatgpt.com", "antigravity": "cloudcode-pa.googleapis.com"}
MESSENGERS = ("Receptionist", "MacBook harness guy", "Harness guy")
NO_WORK = {"checkpoint", "notification", "system_notice", "compaction", "user_message", "handoff", "error"}
TALK = {"assistant_message", "reasoning"}
KILLED = {"process_exited_nonzero", "process_killed_by_signal", "process_exited"}
TIMER = "scheduled-task-message:"
CONNECTION = re.compile(r"ECONNRESET|ECONNREFUSED|ENOTFOUND|ETIMEDOUT|EAI_AGAIN|ENETUNREACH|EHOSTUNREACH|ENETDOWN|No response from API|Can't reach the API|Connection (?:dropped|error|failed)"
                        r"|stream disconnected|network error|event stream closed", re.I)
QUOTA_NOTICE = re.compile(r"\s*(?:⚠\ufe0f?\s*)?(?:Individual quota reached\.|Third-party quota reached\.|You have reached your Antigravity quota for this period\.)"
                          r"(?: Please [^.\n]*\.)?(?:\s*Resets in (?=\d)(?:(?P<days>\d+)d)?(?:(?P<hours>\d+)h)?(?:(?P<minutes>\d+)m)?(?:(?P<seconds>\d+)s)?)?\.?\s*")
LOOK_BACK = timedelta(days=11)
TOO_LATE = timedelta(hours=72)
STEADY = timedelta(minutes=10)
PASS_GAP = timedelta(minutes=5)
UNDELIVERED = timedelta(minutes=10)
HANDS_ON = timedelta(minutes=30)
SENDS_PER_PASS = 2
FROM = "[Automatic message from the harness (services/keep-going), not from the user.]\n\n"


def moment(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None


def stamp(when):
    return when.astimezone(timezone.utc).replace(tzinfo=None).isoformat(timespec="milliseconds") + "Z"


def open_database(path=None):
    db = sqlite3.connect(f"file:{path or DATABASE}?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def failed_threads(db, since, now):
    return [row[0] for row in db.execute(
        "select distinct thread_id from orchestration_v2_projection_turn_items"
        " where type = 'error' and status = 'failed' and updated_at > ? and updated_at <= ?", (stamp(since), stamp(now)))]


def quota_accounts():
    """Accounts whose provider reports a limit as an ordinary last message of a completed run."""
    return ["antigravity", *(name for name, account in accounts().items() if account.get("driver") == "antigravity" and name != "antigravity")]


def quota_threads(db, since, now):
    names = quota_accounts()
    return [row[0] for row in db.execute(
        "select thread_id from orchestration_v2_projection_threads t where updated_at > ? and deleted_at is null and archived_at is null"
        " and exists (select 1 from orchestration_v2_projection_runs r where r.thread_id = t.thread_id"
        f" and r.provider_instance_id in ({','.join('?' * len(names))}))", (stamp(since), *names))]


def listed(db, thread_id, now):
    """Title and stored data of a session the user has not put away, or None. Workers and side chats never count."""
    row = db.execute("select * from orchestration_v2_projection_threads where thread_id = ?", (thread_id,)).fetchone()
    if row is None or row["deleted_at"] or row["archived_at"]:
        return None
    thread = json.loads(row["payload_json"])
    lineage = thread.get("lineage") or {}
    if (lineage.get("relationshipToParent") == "subagent" or lineage.get("sideChat") or lineage.get("workflowStep")
            or thread.get("delegatedFrom")):
        return None
    settled = thread.get("settledOverride") == "settled" and (not thread.get("settledAt") or moment(thread["settledAt"]) <= now)
    if settled or (thread.get("snoozedUntil") and moment(thread["snoozedUntil"]) > now):
        return None
    return row["title"], thread


def open_session(db, thread_id, now):
    known = listed(db, thread_id, now)
    asked = known and db.execute("select 1 from orchestration_v2_projection_runtime_requests where thread_id = ? and status = 'pending' limit 1",
                                 (thread_id,)).fetchone()
    return None if not known or asked else {"thread": thread_id, "title": known[0], "account_now": known[1].get("providerInstanceId")}


def item_types(db, run):
    return {row[0] for row in db.execute(
        "select distinct type from orchestration_v2_projection_turn_items where run_id = ?", (run["run_id"],))}


def did_work(types):
    """A run that nobody asked for counts only with both work and a reply: a limited session can still end a background command."""
    if "assistant_message" not in types and "user_message" not in types:
        return False
    return bool(types - NO_WORK - TALK) or {"assistant_message", "user_message"} <= types


def sent_by_user(db, run):
    """Whether a person wrote in this run; T3 also names the user as the sender of a timer they made."""
    messages = [json.loads(row[0]) for row in db.execute(
        "select payload_json from orchestration_v2_projection_turn_items where run_id = ? and type = 'user_message'", (run["run_id"],))]
    return any(message.get("createdBy") == "user" and not str(message.get("messageId")).startswith(TIMER) for message in messages)


def quota_notice(db, run):
    """The reset time when a completed run ends with nothing but the provider's limit notice, else no kind."""
    row = db.execute("select type, updated_at, payload_json from orchestration_v2_projection_turn_items where run_id = ?"
                     f" and type not in ({','.join('?' * len(NO_WORK))}) order by ordinal desc limit 1", (run["run_id"], *NO_WORK)).fetchone()
    notice = row and row["type"] == "assistant_message" and QUOTA_NOTICE.fullmatch(json.loads(row["payload_json"]).get("text") or "")
    if not notice:
        return None, None
    left = {unit: int(count) for unit, count in notice.groupdict().items() if count}
    return "limit", moment(row["updated_at"]) + timedelta(**left) if left else None


def failure_of(db, run):
    if run["status"] == "completed" and run["provider_instance_id"] in quota_accounts():
        return quota_notice(db, run)
    if run["status"] != "failed":
        return None, None
    row = db.execute("select payload_json from orchestration_v2_projection_turn_items where run_id = ? and type = 'error'"
                     " and status = 'failed' order by updated_at desc, ordinal desc limit 1", (run["run_id"],)).fetchone()
    failure = (json.loads(row[0]).get("failure") or {}) if row else {}
    message = failure.get("message") or ""
    if failure.get("class") == "usage_limit":
        return "limit", moment(failure.get("resetAt"))
    if failure.get("class") == "transport_error" and failure.get("code") not in KILLED or CONNECTION.search(message):
        return "connection", None
    return None, None


def last_stop(db, thread_id, now):
    """The last run with agent work, when a limit or the connection ended it and nobody touched the session since."""
    finished = []
    for run in db.execute("select * from orchestration_v2_projection_runs where thread_id = ? and requested_at <= ?"
                          " order by ordinal desc limit 200", (thread_id, stamp(now))):
        payload = json.loads(run["payload_json"])
        if run["completed_at"] is None:
            if run["status"] != "queued" or not payload.get("queueHeld"):
                return None
        elif moment(run["completed_at"]) <= now:
            finished.append((run, payload))
        elif payload.get("startedAt") and moment(payload["startedAt"]) <= now:
            return None
    finished.sort(key=lambda pair: (pair[0]["completed_at"], pair[0]["ordinal"]), reverse=True)
    stop = None
    for run, payload in finished:
        types, by_user = item_types(db, run), sent_by_user(db, run)
        worked = did_work(types)
        kind, reset = failure_of(db, run)
        if stop is None:
            if "run_interrupt_request" in types:
                return None
            if kind is None:
                if not worked and (run["status"] == "completed" or run["status"] == "failed" and not by_user):
                    continue
                return None
            stop = {"run": run["run_id"], "kind": kind, "reset": reset, "at": moment(run["completed_at"]),
                    "account": run["provider_instance_id"], "last_good": None,
                    "timer": str(payload.get("userMessageId")).startswith(TIMER)}
        good = moment(run["completed_at"]) if run["status"] == "completed" and worked and not kind else moment(run["requested_at"]) if by_user else None
        if good:
            stop["last_good"] = good
            break
    return stop


def find_stops(db, now, since=None):
    stops = []
    start = max(since or now - LOOK_BACK, now - LOOK_BACK)
    for thread_id in dict.fromkeys(failed_threads(db, start, now) + quota_threads(db, start, now)):
        try:
            session = open_session(db, thread_id, now)
            stop = session and last_stop(db, thread_id, now)
        except (ValueError, KeyError, TypeError) as error:
            print(f"{thread_id}: unreadable: {error!r}", file=sys.stderr)
            continue
        if stop and (since is None or stop["at"] >= since):
            stops.append({**session, **stop})
    return sorted(stops, key=lambda stop: stop["at"])


def closed_hours(db, stop, now):
    """Why this session may not be woken at this hour, or None."""
    try:
        policy = json.loads(work_ticks.POLICY.read_text()) if work_ticks.POLICY.exists() else {"tasks": {}}
        tasks = [row[0] for row in db.execute("select task_id from scheduled_tasks where thread_id = ?", (stop["thread"],))
                 if row[0] in policy["tasks"]]
        if tasks:
            calendar = json.loads(work_ticks.CALENDAR.read_text())
            marker = Path(policy["clocked_off"]).expanduser()
            checks = [work_ticks.check(policy, calendar, task, policy["project_id"], policy["environment_id"], now, marker) for task in tasks]
            return None if any(check["allow"] for check in checks) else checks[0]["reason"]
    except (OSError, ValueError, KeyError, TypeError) as error:
        return f"work hours unreadable: {error}"
    local = now.astimezone()
    if stop["timer"] and (local.weekday() >= 5 or not 9 <= local.hour < 20):
        return "timers rest now"
    return None


def accounts():
    try:
        return json.loads(SETTINGS.read_text()).get("providerInstances", {})
    except (OSError, ValueError):
        return {}


def host_of(account):
    """The address to test for an account; one that is not listed still shows whether the internet works."""
    return HOSTS.get(accounts().get(account, {}).get("driver", account), HOSTS["claudeAgent"])


def answers(host):
    try:
        urllib.request.urlopen(f"https://{host}/", timeout=8).close()
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError, http.client.HTTPException):
        return False
    return True


def steady_since(state, host, now, probe):
    known = state["hosts"].get(host, {})
    if known.get("seen") == stamp(now):
        return moment(known["since"])
    if not probe(host):
        state["hosts"].pop(host, None)
        return None
    unbroken = known and now - moment(known["seen"]) <= PASS_GAP
    state["hosts"][host] = {"since": known["since"] if unbroken else stamp(now), "seen": stamp(now)}
    return moment(state["hosts"][host]["since"])


def decide(db, stop, state, now, probe):
    """What to do about one stop: ("send" | "tell" | "wait" | "leave", reason)."""
    past = state["threads"].get(stop["thread"], {})
    good_since = lambda time: stop["last_good"] is not None and stop["last_good"] >= moment(time)
    if past.get("told_at") and not past.get("unsure") and not good_since(past["told_at"]):
        return "leave", "the user was told"
    closed = closed_hours(db, stop, now)
    if closed:
        return "wait", closed
    if past.get("unsure") and not good_since(past["told_at"]):
        return "tell", past["unsure"]
    if past.get("sent_for") == stop["run"]:
        late = now - moment(past["sent_at"]) > UNDELIVERED
        return ("tell", "the message to continue did not start it") if late else ("wait", "message sent")
    if past.get("sent_at") and not good_since(past["sent_at"]):
        return "tell", "it stopped again right after it was continued"
    if stop["account_now"] != stop["account"]:
        busy = now - moment(state.setdefault("moved", {}).setdefault(stop["run"], stamp(now))) < HANDS_ON
        return ("wait", "someone is changing its account") if busy else ("tell", "its account was changed after it stopped")
    if stop["kind"] == "limit" and (stop["reset"] is None or stop["reset"] <= stop["at"]):
        return "tell", "it hit a usage limit without a usable reset time"
    if stop["kind"] == "limit" and stop["reset"] > stop["at"] + LOOK_BACK - TOO_LATE:
        return "tell", "its usage limit resets only in more than a week"
    due = (stop["reset"] or stop["at"]) + timedelta(minutes=2)
    if now < due:
        return "wait", "limit not reset" if stop["kind"] == "limit" else "just stopped"
    if now > due + TOO_LATE:
        return "tell", "it was not continued for three days"
    if stop["kind"] == "connection":
        since = steady_since(state, host_of(stop["account"]), now, probe)
        if since is None or now - max(since, stop["at"]) < STEADY:
            return "wait", "connection not steady yet"
    return "send", stop["kind"]


def request(stop):
    clock = stop["at"].astimezone().strftime("%H:%M")
    cause = "it hit the usage limit, which has reset" if stop["kind"] == "limit" else "the connection dropped; it works again"
    return (f"{FROM}Your run stopped at {clock} because {cause}. Continue that work where it stopped. Check first what is already done, "
            "so that nothing happens twice. This message gives no new permission: the user's orders, limits and stop times still count. "
            "If nothing is left to do, say so in one line.")


def report(problems):
    lines = "\n".join(f"- {stop['title']}: {reason} ({stop['at'].astimezone():%H:%M})." for stop, reason in problems)
    return f"{FROM}Pass this on to the user, one line per session, and do nothing else about it:\n{lines}"


def send(thread_id, text):
    """True when delivered, False when T3 surely did not get it, None when unknown."""
    try:
        done = subprocess.run([str(T3), "thread", "send", thread_id, text, "--json"], capture_output=True, text=True, timeout=60,
                              env={**os.environ, "DO_NOT_TRACK": "1"})
    except subprocess.TimeoutExpired:
        return None
    except OSError:
        return False
    if done.returncode == 0:
        return True
    print(f"{thread_id}: {done.stderr.strip()[-300:]}", file=sys.stderr)
    return False if "No running T3 Code server" in done.stderr else None


def messenger(db, state, stops, now):
    """The session that passes reports on, found by name once and by id after a rename."""
    stopped, known = {stop["thread"] for stop in stops}, state.setdefault("messengers", {})
    for title in MESSENGERS:
        named = db.execute("select thread_id from orchestration_v2_projection_threads where title = ? and deleted_at is null"
                           " and archived_at is null order by updated_at desc", (title,)).fetchall()
        for thread_id in [row[0] for row in named] + [known.get(title)]:
            if thread_id and open_session(db, thread_id, now):
                known[title] = thread_id
                if thread_id not in stopped:
                    return thread_id
                break
    return None


def tell(db, state, stops, problems, now, deliver, save):
    """Sends one report for all problems. An unsure delivery is repeated once, a refused one until it works."""
    target = messenger(db, state, stops, now)
    if target is None:
        return "nobody to tell"
    before = {}
    for stop, reason in problems:
        past = state["threads"].setdefault(stop["thread"], {})
        before[stop["thread"]] = dict(past)
        past["told_at"] = stamp(now)
        past.pop("unsure", None)
    save(state)
    delivered = deliver(target, report(problems))
    for stop, reason in problems:
        if delivered is False:
            state["threads"][stop["thread"]] = before[stop["thread"]]
        elif delivered is None and "unsure" not in before[stop["thread"]]:
            state["threads"][stop["thread"]]["unsure"] = reason
    return {True: None, None: "unsure whether the report arrived", False: "T3 did not take the report"}[delivered]


def run_pass(db, state, now, deliver, save, probe=answers, clock=None):
    clock = clock or (lambda: now)
    stops = find_stops(db, now, moment(state.get("enabled_at")))
    results, problems, sends = [], [], 0
    for stop in stops:
        action, reason = decide(db, stop, state, now, probe)
        if action == "send" and sends == SENDS_PER_PASS:
            action, reason = "wait", "next pass"
        if action == "send":
            current = open_session(db, stop["thread"], clock()) and last_stop(db, stop["thread"], clock())
            if not current or current["run"] != stop["run"]:
                action, reason = "leave", "someone took over just now"
        if action == "send":
            sends += 1
            before = state["threads"].get(stop["thread"], {})
            state["threads"][stop["thread"]] = {"sent_for": stop["run"], "sent_at": stamp(now)}
            save(state)
            if deliver(stop["thread"], request(stop)) is False:
                state["threads"][stop["thread"]] = before
                action, reason = "wait", "T3 did not take the message"
        if action == "tell":
            problems.append((stop, reason))
        results.append((stop, action, reason))
    if problems:
        trouble = tell(db, state, stops, problems, now, deliver, save)
        if trouble:
            told = {stop["thread"] for stop, _ in problems}
            results = [(stop, "wait", f"{reason}; {trouble}") if stop["thread"] in told else (stop, action, reason) for stop, action, reason in results]
    save(state)
    return results


def save_state(state):
    fresh = STATE.with_suffix(".new")
    fresh.write_text(json.dumps(state, indent=1))
    fresh.replace(STATE)


def load_state(db, now):
    """The stored state. A lost or damaged one starts empty from now, so that nothing is sent twice, and the user hears of it."""
    try:
        state = json.loads(STATE.read_text())
        moment(state["enabled_at"]), state["threads"].items(), state["hosts"].items()
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        state = {"enabled_at": stamp(now), "threads": {}, "hosts": {}, "lost": True}
        save_state(state)
    target = messenger(db, state, [], now) if state.get("lost") else None
    if target:
        del state["lost"]
        save_state(state)
        since = moment(state["enabled_at"]).astimezone()
        if send(target, f"{FROM}Pass this on to the user in one line and do nothing else about it: the list of continued sessions was lost, "
                        f"so sessions that stopped before {since:%Y-%m-%d %H:%M} are not continued by themselves.") is False:
            state["lost"] = True
            save_state(state)
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--at", type=moment)
    args = parser.parse_args()
    now = args.at or datetime.now(timezone.utc)
    if args.dry_run or args.at:
        with open_database() as db:
            show(run_pass(db, {"threads": {}, "hosts": {}}, now, lambda *_: True, lambda _: None), now, print)
        return
    if not PLIST.exists():
        sys.exit("Not turned on here; run install.sh")
    with STATE.with_name("lock").open("w") as lock, open_database() as db, LOG.open("a") as log:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        results = run_pass(db, load_state(db, now), now, send, save_state, clock=lambda: datetime.now(timezone.utc))
        show([result for result in results if result[1] in ("send", "tell")], now, lambda line: log.write(line + "\n"))


def show(results, now, write):
    for stop, action, reason in results:
        write(json.dumps({"now": stamp(now), "title": stop["title"], "thread": stop["thread"], "stopped": stamp(stop["at"]),
                          "kind": stop["kind"], "action": action, "reason": reason}, ensure_ascii=False))


if __name__ == "__main__":
    main()
