#!/usr/bin/python3
"""Search what the user already said or decided, across Claude Code, Codex and T3 Code.

past.py QUERY [--project NAME] [-n 5] [--json]   the current project ranks first, newest decisions on top
past.py --open ID [-n 6]                         the conversation around one T3 hit

Keeps one small SQLite index of the user's own messages and saved memory notes, refreshed on each call.
"""
import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import time
from datetime import datetime
from pathlib import Path

import note
from common import HOME, ROOTS, inside, project_folder, project_name, redact

DB = Path(os.environ.get("PAST_DB", HOME / ".local/state/past/index.sqlite"))
T3 = HOME / ".t3/userdata/statev2.sqlite"
NOT_USER = re.compile(r"\s*(?:Delegated task |<task-notification|<system-reminder|\[T3 Code: |# AGENTS\.md)")
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af々ー]+")
WORD = re.compile(r"[a-z0-9]+")
STOP = set("a an and are as at be by can do does did for from have how i if in is it me my of on or our should so "
           "some that the their them there these this to us was we what when where which who why will with you your "
           "need now one use into just".split())
# Raising this rebuilds the index. Servers that still run older code then rebuild it once more, by their own rules.
VERSION = 3
# Raise this after a change to what is redacted: the stored messages are then cleaned once, in place.
REDACTION = 1
TRIVIAL = set("a b c y n k ok okay yes no go continue next please thanks hello hi".split())
HALF_LIFE_DAYS = 120
MAX_CHARS = 60_000
CANDIDATES = 300
SHOWN = 700
CLOSE_ENOUGH = 0.6


def terms(text):
    found = []
    for run in CJK.findall(text):
        found += [run[i:i + 2] for i in range(len(run) - 1)] or [run]
    return found + WORD.findall(CJK.sub(" ", text).lower())


def connect():
    """The index, brought to the current layout. A caller that may not write gets it as it is."""
    try:
        DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.close(os.open(DB, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600))
        os.chmod(DB, 0o600)
    except OSError:
        for mode in ("mode=ro", "immutable=1"):
            try:
                db = sqlite3.connect(f"file:{DB}?{mode}", uri=True, timeout=1)
                db.execute("select count(*) from item")
                return db
            except sqlite3.OperationalError:
                continue
        raise
    db = sqlite3.connect(DB, timeout=3)
    if db.execute("pragma user_version").fetchone()[0] != VERSION:
        db.executescript(f"drop table if exists mark; drop table if exists item; drop table if exists fts; pragma user_version={VERSION};")
        db.execute("vacuum")
    db.executescript("""
        pragma journal_mode=wal;
        create table if not exists mark(source text primary key, value integer);
        create table if not exists item(id integer primary key, ts real, project text, source text, ref text, text text, thread text,
                                        unique(source, ref));
        create index if not exists item_thread on item(thread) where thread is not null;
        create virtual table if not exists fts using fts5(words, content='', contentless_delete=1,
                                                          tokenize='porter unicode61');
    """)
    if mark(db, "redaction") < REDACTION:
        try:
            clean_stored(db)
        except sqlite3.OperationalError:
            pass
    return db


def clean_stored(db):
    db.execute("pragma secure_delete=on")
    with db:
        db.execute("begin immediate")
        for key, project, text in db.execute("select id, project, text from item").fetchall():
            clean = redact(text)
            if clean != text:
                db.execute("update item set text=? where id=?", (clean, key))
                db.execute("delete from fts where rowid=?", (key,))
                db.execute("insert into fts(rowid,words) values(?,?)", (key, " ".join(terms(project + " " + clean))))
        db.execute("insert into fts(fts) values('optimize')")
    db.execute("vacuum")
    db.execute("pragma wal_checkpoint(truncate)").fetchall()
    with db:
        mark(db, "redaction", REDACTION)


def add(db, ts, project, source, ref, text, thread=None):
    if not isinstance(text, str) or NOT_USER.match(text):
        return
    if ref is None:
        ref = f"{int(ts)}:{hashlib.sha1(text.encode(errors='replace')).hexdigest()[:12]}"
    text = " ".join(redact(text[:MAX_CHARS]).split())
    if text.lower().strip("!?. ") in TRIVIAL or not terms(text):
        return
    row = db.execute("insert or ignore into item(ts,project,source,ref,text,thread) values(?,?,?,?,?,?)",
                     (ts, project, source, ref, text, thread))
    if row.rowcount:
        db.execute("insert into fts(rowid,words) values(?,?)", (row.lastrowid, " ".join(terms(project + " " + text))))


def forget(db, where, value):
    for (old,) in db.execute(f"select id from item where {where}", (value,)).fetchall():
        db.execute("delete from fts where rowid=?", (old,))
        db.execute("delete from item where id=?", (old,))


def mark(db, source, value=None):
    if value is not None:
        db.execute("insert or replace into mark values(?,?)", (source, value))
        return value
    row = db.execute("select value from mark where source=?", (source,)).fetchone()
    return row[0] if row else 0


class Projects:
    def __init__(self):
        self.known = {}

    def name(self, path):
        if path not in self.known:
            folder = project_folder(path) if path else None
            self.known[path] = folder.name if folder and inside(folder) else None
        return self.known[path]


def new_lines(db, path):
    """The rows added since the last search as (offset, row), and the position to remember once they are stored."""
    if not path.exists():
        return [], 0
    start = mark(db, str(path))
    if path.stat().st_size < start:
        start = 0
    rows = []
    with open(path, "rb") as handle:
        handle.seek(start)
        for line in handle:
            if not line.endswith(b"\n"):
                break
            offset, start = start, start + len(line)
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                rows.append((offset, row))
    return rows, start


def is_time(value):
    return isinstance(value, (int, float)) and 0 < value < 1e14


def refresh_claude(db, projects):
    for home in (".claude", ".claude-work"):
        path = HOME / home / "history.jsonl"
        rows, end = new_lines(db, path)
        for _, row in rows:
            name = projects.name(row.get("project"))
            if name and is_time(row.get("timestamp")):
                add(db, row["timestamp"] / 1000, name, "claude", None, row.get("display"))
        if end:
            mark(db, str(path), end)


def codex_folders(state):
    for mode in ("mode=ro", "immutable=1"):
        try:
            codex = sqlite3.connect(f"file:{state}?{mode}", uri=True, timeout=1)
            folders = dict(codex.execute("select id, cwd from threads"))
            codex.close()
            return folders
        except sqlite3.OperationalError:
            continue
    raise sqlite3.OperationalError("cannot read the Codex threads")


def refresh_codex(db, projects):
    path, state = HOME / ".codex/history.jsonl", HOME / ".codex/state_5.sqlite"
    if not path.exists() or path.stat().st_size == mark(db, str(path)) or not state.exists():
        return
    folders, unknown_from = codex_folders(state), None
    rows, end = new_lines(db, path)
    for offset, row in rows:
        if not is_time(row.get("ts")):
            continue
        folder = folders.get(row.get("session_id"))
        # A new session can be in the history before its folder is known. The next search reads on from there.
        if folder is None and unknown_from is None and time.time() - row["ts"] < 3600:
            unknown_from = offset
        name = projects.name(folder)
        if name:
            add(db, row["ts"], name, "codex", None, row.get("text"))
    mark(db, str(path), end if unknown_from is None else unknown_from)


def open_t3():
    return sqlite3.connect(f"file:{T3}?mode=ro", uri=True, timeout=3)


def refresh_t3(db, projects):
    if not T3.exists():
        return
    t3 = open_t3()
    last = mark(db, "t3")
    top = t3.execute("select max(rowid) from orchestration_v2_projection_messages").fetchone()[0] or 0
    # T3 can number its rows anew when it compacts its database.
    last = 0 if top < last else last
    kept = {thread for thread, in db.execute("select distinct thread from item where thread is not null")}
    for thread, in t3.execute("select thread_id from orchestration_v2_projection_threads where deleted_at is not null").fetchall():
        if thread in kept:
            forget(db, "thread = ?", thread)
    if top > last:
        roots = dict(t3.execute("select project_id, workspace_root from projection_projects"))
        threads = {tid: roots.get(pid) for tid, pid in t3.execute(
            "select thread_id, project_id from orchestration_v2_projection_threads where deleted_at is null")}
        rows = t3.execute("""select thread_id, message_id, created_at, coalesce(search_text, json_extract(payload_json,'$.text'))
            from orchestration_v2_projection_messages where rowid > ? and rowid <= ? and role = 'user'
            and coalesce(json_extract(payload_json,'$.createdBy'),'user') = 'user'""", (last, top))
        for thread, message, created, text in rows:
            name = projects.name(threads.get(thread))
            if text and name:
                stamp = datetime.fromisoformat(created.replace("Z", "+00:00")).timestamp()
                add(db, stamp, name, "t3", message, text, thread)
        mark(db, "t3", top)
    t3.close()


def slug(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def note_folders():
    """How each real project is written in the name of a notes folder, longest first: its path with dashes."""
    found = [(slug(ROOTS[0]), ROOTS[0].name)]
    for root in ROOTS[1:]:
        found += [(slug(child), child.name) for child in (root.iterdir() if root.is_dir() else []) if child.is_dir() and inside(child)]
    return sorted(found, key=lambda each: -len(each[0]))


def refresh_notes(db, projects):
    for (path,) in db.execute("select ref from item where source='note'").fetchall():
        if not os.path.exists(path):
            forget(db, "source = 'note' and ref = ?", path)
            db.execute("delete from mark where source=?", (path,))
    folders = None
    for path in (*note.NOTES.glob("*.md"), *(path for home in (".claude", ".claude-work")
                                             for path in (HOME / home / "projects").glob("*/memory/*.md"))):
        stamp = int(path.stat().st_mtime)
        if path.name == "MEMORY.md" or mark(db, str(path)) == stamp:
            continue
        text = path.read_text(errors="replace")
        if path.parent == note.NOTES:
            name, text = text.partition("\n")[0].lstrip("# "), re.sub(r" <!--.*?-->", "", text)
        else:
            folders, place = folders or note_folders(), path.parts[-3]
            name = next((name for start, name in folders if place == start or place.startswith(start + "-")), None)
        forget(db, "source = 'note' and ref = ?", str(path))
        if name:
            add(db, stamp, name, "note", str(path), text)
        mark(db, str(path), stamp)


def refresh(db):
    problems, projects = [], Projects()
    db.execute("pragma busy_timeout=150")
    for step in (refresh_claude, refresh_codex, refresh_t3, refresh_notes):
        try:
            with db:
                db.execute("begin immediate")
                step(db, projects)
        except (sqlite3.Error, OSError, KeyError, TypeError, ValueError, AttributeError) as error:
            if "locked" in str(error):
                return ["another search is reading them in now"]
            if "readonly" in str(error):
                return ["this program may not write the index"]
            problems.append(f"{step.__name__[8:]}: {type(error).__name__}")
    return problems


def search(db, query, project="", limit=5):
    wanted = [t for t in dict.fromkeys(terms(query)) if t not in STOP]
    if not wanted:
        return []
    rows = db.execute("""select i.ts, i.project, i.source, i.ref, i.text, i.thread, bm25(fts) from fts join item i on i.id = fts.rowid
        where fts match ? order by bm25(fts) limit ?""", (" OR ".join(f'"{t}"' for t in wanted), CANDIDATES)).fetchall()
    scored, now, seen, best = [], time.time(), set(), []
    for ts, name, source, ref, text, thread, rank in rows:
        words = set(terms(text))
        share = sum(t in words for t in wanted) / len(wanted)
        age = 0.5 ** (max(0, now - ts) / 86400 / HALF_LIFE_DAYS)
        near = 1.6 if project and project.lower() == name.lower() else 1
        scored.append((-rank * (0.4 + share) * (0.7 + 0.3 * age) * near, ts, name, source, ref, text, thread or ""))
    for hit in sorted(scored, reverse=True):
        if hit[5] not in seen:
            seen.add(hit[5])
            best.append(hit)
        if len(best) == limit:
            break
    strong = [hit for hit in best if hit[0] >= CLOSE_ENOUGH * best[0][0]]
    ordered = sorted(strong, key=lambda hit: -hit[1]) + best[len(strong):]
    # Of messages that start alike, the newest takes the first place: it is the same request, decided again.
    alike = {}
    for place, hit in enumerate(ordered):
        alike.setdefault(hit[5][:80], []).append(place)
    for places in alike.values():
        for place, hit in zip(places, sorted((ordered[place] for place in places), key=lambda hit: -hit[1])):
            ordered[place] = hit
    found = []
    for _, ts, name, source, ref, text, thread in ordered:
        text = redact(text)
        found.append({"date": f"{datetime.fromtimestamp(ts):%Y-%m-%d %H:%M}", "project": name, "source": source, "ref": ref,
                      "text": excerpt(text, query, SHOWN), "cut": len(text) > SHOWN, **({"thread": thread} if thread else {})})
    return found


def recall(query, project="", limit=5):
    db = connect()
    try:
        problems = refresh(db)
        return {"query": query, "hits": search(db, query, project, limit), "not_refreshed": problems}
    finally:
        db.close()


def excerpt(text, query, width):
    """The part of a long message where most of the words asked for stand together."""
    if len(text) <= width:
        return text
    low, step = text.lower(), max(1, width // 3)
    wanted = [term for term in dict.fromkeys(terms(query)) if term not in STOP]
    start = max(range(0, len(text) - step, step), key=lambda at: (sum(term in low[at:at + width] for term in wanted), -at))
    if start:
        start = text.find(" ", start, start + 40) + 1 or start
    return ("…" if start else "") + text[start:start + width] + ("…" if start + width < len(text) else "")


def as_text(result, width=420):
    lines = [f"{hit['date']} | {hit['project']} | {hit['source']}:{hit['ref']}"
             + (f" | T3 thread {hit['thread']}" if hit.get("thread") else "") + f"\n  {excerpt(hit['text'], result['query'], width)}"
             for hit in result["hits"]]
    if not lines:
        lines.append("Nothing found in the user's past messages with these words.")
    if result["not_refreshed"]:
        lines.append("The newest messages may be missing (" + ", ".join(result["not_refreshed"]) + ").")
    return "\n".join(lines)


def open_hit(ref, count):
    t3 = open_t3()
    row = t3.execute("""select m.thread_id, m.created_at, p.workspace_root from orchestration_v2_projection_messages m
        join orchestration_v2_projection_threads t on t.thread_id = m.thread_id
        join projection_projects p on p.project_id = t.project_id where m.message_id = ? and t.deleted_at is null""",
                     (ref[3:] if ref.startswith("t3:") else ref,)).fetchone()
    if not row or not Projects().name(row[2]):
        sys.exit("past: only T3 hits from the indexed projects can be opened")
    lines = []
    for sign, order, size in (("<", "desc", 2), (">=", "asc", count)):
        part = t3.execute(f"""select created_at, role, coalesce(search_text, json_extract(payload_json,'$.text')) from
            orchestration_v2_projection_messages where thread_id = ? and created_at {sign} ?
            order by created_at {order} limit ?""", (*row[:2], size)).fetchall()
        lines += part[::-1] if order == "desc" else part
    return [{"date": created[:16], "role": role, "text": " ".join(redact(text or "").split())[:700]}
            for created, role, text in lines]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query", nargs="*")
    parser.add_argument("--project", default=project_name(os.getcwd()) or "")
    parser.add_argument("--open", default="")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("-n", type=int, default=5)
    args = parser.parse_args()
    if args.open:
        lines = open_hit(args.open, args.n)
        print(json.dumps(lines, ensure_ascii=False) if args.json else
              "\n".join(f"{line['date']} {line['role']}: {line['text']}" for line in lines))
        return
    result = recall(" ".join(args.query), args.project, max(1, min(args.n, 20)))
    print(json.dumps(result, ensure_ascii=False) if args.json else as_text(result))


if __name__ == "__main__":
    main()
