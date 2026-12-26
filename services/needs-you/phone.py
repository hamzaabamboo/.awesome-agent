"""The lists of T3's home page as one message for the phone, edited in place and never a ping.

The Receptionist's list says what the user asked for, the sessions on this Mac say who works now. The sending command
keeps the message; it is called only when something changed.
"""
import base64
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit

import keep_going as kg

BOARD = Path.home() / ".local/state/receptionist/board.json"
LONGEST_LIST = 8
WIDTHS = (60, 45, 30, 0)
LIMIT = 5700
PICTURES = 4
OLD = timedelta(hours=2)
GALLERY = "https://app.t3.codes"
COLORS = {"working": 0x38BDF8, "still": 0x94A3B8, "done": 0x22C55E, "errands": 0xF59E0B, "questions": 0xF59E0B}
TITLES = {"working": "Working now", "still": "Not finished, nobody on it now", "done": "Done today and yesterday",
          "errands": "Only you can do", "questions": "Questions for you"}
ORDER = ("working", "done", "errands", "questions", "still")
FILE = re.compile(r"(?<![\w:/.])(?:~|/(?:Users|home|private|tmp|var|etc|Volumes))/[^\s,;)]+")
MARKS = re.compile(r"\[([^\]]+)\]\([^)]*\)|[*_`~|>]+")
AT_HOME = re.compile(r"(?:^|\.)(?:localhost|lan|local|home|internal)$|^[\d.]+$|^\[")


def plain(text):
    """One line in plain words; a file on a Mac cannot be opened on the phone, so only its name stays."""
    text = FILE.sub(lambda found: Path(found[0]).name, text or "")
    return re.sub(r"\s+", " ", MARKS.sub(lambda found: found[1] or "", text)).strip()


def short(text, width):
    if width == 0 or len(text) <= width:
        return text if width else ""
    return text[:width].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


def headline(text, link=None):
    """Bold, and itself the link: a word for it at the end of the line would often stand alone on the next one."""
    return f"**[{text.replace('[', '(').replace(']', ')')}]({link})**" if link else f"**{text}**"


def public(link):
    parts = urlsplit(link or "")
    return link if parts.scheme == "https" and parts.hostname and not AT_HOME.search(parts.hostname) else None


def sort_out(requests, sessions, asks, environment, now):
    """The lists as (request or None, session or None) pairs. The sessions on this Mac decide who works; for others the list is believed."""
    day = (now.astimezone() - timedelta(hours=5)).replace(hour=5, minute=0, second=0, microsecond=0) - timedelta(days=1)
    by_name = {session["title"]: session for session in sessions.values()}
    asking = {ask["thread"] for ask in asks}

    def session_of(request):
        here = request.get("environment") in (None, "", environment)
        return here and (sessions.get(request.get("thread")) or by_name.get(request.get("who"))) or None

    found = {name: [] for name in TITLES}
    told = set()
    for request in sorted(requests, key=lambda request: request.get("when") or "", reverse=True):
        session, state = session_of(request), request.get("state")
        if state == "done" and (kg.moment(request.get("when")) or now) >= day:
            found["done"].append((request, session))
        elif state == "needs_you" and (request.get("due") or not (session and session["thread"] in asking)):
            found["errands"].append((request, session))
        elif state == "working":
            there = request.get("environment") not in (None, "", environment)
            if there or session and session["running"]:
                if not session or session["thread"] not in told:
                    found["working"].append((request, session))
                    told.add(session and session["thread"])
            elif session and session["thread"] not in asking:
                found["still"].append((request, session))
    found["working"] += [(None, session) for session in sessions.values() if session["running"] and session["thread"] not in told]
    found["errands"].sort(key=lambda pair: pair[0].get("due") or "9")
    return found


def line(name, request, session, width, now):
    """What was asked and what came of it, in one line. Of a company session only its name leaves this Mac."""
    if session and session["private"]:
        return f"🔒 **{session['title']}**"
    if request is None:
        return f"**{session['title']}**"
    asked, result = plain(request["asked"]), plain(request.get("result")).rstrip(".")
    parts = [headline(asked, public(request.get("link")))]
    if result and result.lower() != asked.lower() and short(result, width):
        parts.append(short(result, width))
    if name == "done" and not request.get("checked"):
        parts.append("*not checked yet*")
    if name == "errands" and request.get("due"):
        today, due = f"{now.astimezone():%Y-%m-%d}", datetime.fromisoformat(request["due"][:10])
        parts.append("**overdue**" if request["due"] < today else "**today**" if request["due"][:10] == today else f"by {due.day} {due:%b}")
    return " · ".join(parts)


def question(ask, width):
    if ask["private"]:
        return f"🔒 {headline(ask['who'], ask['link'])}"
    asked = plain(ask["question"].split("\n")[0])
    return " · ".join(filter(None, [headline(ask["who"], ask["link"]), short(asked[:1].upper() + asked[1:], width * 2)]))


def embeds(found, asks, now, old=None):
    """The lists as Discord shows them, with shorter lines until all of it fits into one message."""
    for width in WIDTHS:
        blocks = []
        for name in ORDER:
            lines = [question(ask, width) for ask in asks] if name == "questions" else [
                line(name, request, session, width, now) for request, session in found[name]]
            if not lines:
                continue
            more = [f"and {len(lines) - LONGEST_LIST} more"] if len(lines) > LONGEST_LIST else []
            blocks.append({"title": f"{TITLES[name]} ({len(lines)})", "color": COLORS[name],
                           "description": "\n".join([*(f"• {text}" for text in lines[:LONGEST_LIST]), *more])})
        if old:
            blocks.insert(0, {"description": f"The list of requests is from {old.astimezone():%H:%M}. What changed since is missing here.", "color": 0xEF4444})
        if sum(len(block.get("title", "")) + len(block["description"]) for block in blocks) <= LIMIT:
            break
    return blocks


def newest_pictures(found, without):
    """Of the finished requests: never a company session, and never the sessions named in the settings."""
    return [(request["asked"], request["picture"]) for request, session in found["done"]
            if request.get("picture") and Path(request["picture"]).is_file() and request.get("who") not in without and not (session and session["private"])][:PICTURES]


def small(path):
    """The picture as a JPEG for the phone."""
    with tempfile.TemporaryDirectory() as folder:
        target = Path(folder) / "small.jpg"
        subprocess.run(["/usr/bin/sips", "-Z", "1000", "-s", "format", "jpeg", "-s", "formatOptions", "70", path, "--out", target],
                       capture_output=True, check=True, timeout=30)
        return base64.b64encode(target.read_bytes()).decode()


def running_sessions(db, open_sessions, is_private, folders):
    sessions = {}
    for thread, (title, stored) in open_sessions.items():
        run = db.execute("select status, provider_instance_id from orchestration_v2_projection_runs where thread_id = ? order by ordinal desc limit 1", (thread,)).fetchone()
        busy = db.execute("select 1 from orchestration_v2_projection_runs where thread_id = ? and status = 'running' limit 1", (thread,)).fetchone()
        sessions[thread] = {"thread": thread, "title": title, "running": bool(busy), "private": is_private(db, stored, run and run["provider_instance_id"], folders)}
    return sessions


def show(state, now, call, save, sessions, asks, environment, without=(), board=BOARD):
    """Sends the message when its content changed: "phone", "phone later", or None when there was nothing to do."""
    if not board.exists():
        return None
    kept = json.loads(board.read_text())
    found = sort_out(kept["items"], sessions, asks, environment, now)
    updated = kg.moment(kept.get("updated"))
    old = updated if updated and now - updated > OLD and any(session["running"] for session in sessions.values()) else None
    blocks, pictures = embeds(found, asks, now, old), newest_pictures(found, without)
    mark = hashlib.sha256(json.dumps([blocks, pictures, [Path(path).stat().st_mtime for _, path in pictures]]).encode()).hexdigest()
    if state.get("phone") == mark:
        return None
    files = [{"name": f"{number}.jpg", "data": small(path)} for number, (_, path) in enumerate(pictures, 1)]
    gallery = [{"url": GALLERY, "image": {"url": f"attachment://{file['name']}"}} for file in files]
    if gallery:
        gallery[0].update(title="Newest pictures", color=COLORS["done"], description="\n".join(f"{number}. {plain(asked)}" for number, (asked, _) in enumerate(pictures, 1)))
    blocks = [*blocks, *gallery]
    blocks[-1 - max(0, len(gallery) - 1)]["footer"] = {"text": f"As of {now.astimezone():%d %b, %H:%M}. Changes by itself, no pings."}
    if call("board", {"embeds": blocks, "files": files}) is False:
        return "phone later"
    state["phone"] = mark
    save(state)
    return "phone"
