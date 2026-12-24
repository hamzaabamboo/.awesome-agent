#!/usr/bin/python3
"""Search the code of every project at once.

find_code.py WORDS [--project NAME] [-n 8] [--json]
find_code.py --refresh

All words must be in the file; a word may be the start of a name. A single name lists its definition first, several
words list files where they stand close together first. Answers come from a small word index of the user's own source
files. A search that finds the index older than ten minutes says so and starts `--refresh` in the background. Other
people's repositories are left out, unless someone committed in them on this machine.
"""
import argparse
import configparser
import fcntl
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from common import HOME, ROOTS, inside, redact_code

DB = Path(os.environ.get("CODE_DB", HOME / ".local/state/past/code.sqlite"))
RG = shutil.which("rg", path=f"{os.environ.get('PATH', '')}:/opt/homebrew/bin:/usr/local/bin:{HOME}/.local/bin")
# Raising this rebuilds the index, for example after a change to the words it holds.
VERSION = 2
KINDS = ("ts tsx js jsx mjs cjs mts cts vue svelte astro py rb rs go java kt kts swift m mm c h cc cpp hpp cs php lua sh "
         "zsh bash fish sql css scss less html md mdx toml yaml yml graphql prisma proto dart ex exs scala r jl tf").split()
SKIP = ["node_modules", "dist", "build", "out", "vendor", "coverage", ".next", "generated", "*.min.*", "*lock.yaml"]
MAX_BYTES = 256 * 1024
STALE_AFTER = 10 * 60
PER_FILE = 5
CANDIDATES = 240
NAME = re.compile(r"[A-Za-z_$][\w$]*|\d+")
# Names a file defines are also stored with this in front, so a definition is found however many files use the name.
DEFINED = "$$"
DEFINITION = re.compile(r"^(?:[ \t]*(?:(?:public|private|static|async|pub|override)[ \t]+)*(?:function|class|def|fn|func|interface|struct|trait)"
                        r"|(?:export[ \t]+)?(?:default[ \t]+|declare[ \t]+|abstract[ \t]+|async[ \t]+)*"
                        r"(?:function|class|interface|const|let|var|type|enum))[ \t]+([A-Za-z_$][\w$]*)", re.M)
PART = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+")
CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af々ー]+")
DEFINES = (r"\b(?:function|const|let|var|class|interface|type|enum|def|fn|func|struct|trait|module|record)\s+{0}([\w$]*)"
           r"|^\s*(?:(?:export|public|private|static|async)\s+)*{0}([\w$]*)\s*(?:=(?![=>])|\([^)]*\)(?:(?!=>)[^;(])*\{{\s*$)")
TEST = re.compile(r"(?:^|[/._-])(?:tests?|specs?|__tests__|fixtures?)(?:[/._-]|$)")
PROSE_KINDS = {".md", ".mdx", ".toml", ".yaml", ".yml"}
PAGE_KINDS = {".html", ".css", ".scss", ".less"}
FAR_APART = (2, 10, 40)


def tokens(text):
    found = set()
    for name in set(NAME.findall(text)):
        found.add(name.lower())
        found.update(part.lower() for part in PART.findall(name) if len(part) > 1)
    for run in set(CJK.findall(text)):
        found.update([run[i:i + 2] for i in range(len(run) - 1)] or [run])
    return found


def git_folders(folder):
    """(the checkout's own git folder, the one with the shared settings). They differ in a worktree."""
    own = folder / ".git"
    try:
        if own.is_file():
            own = (folder / own.read_text().partition("gitdir:")[2].strip()).resolve()
        shared = own / "commondir"
        return own, (own / shared.read_text().strip()).resolve() if shared.is_file() else own
    except (OSError, UnicodeDecodeError):
        return own, own


def owner(folder):
    """Who the repository came from, or None for one that is the user's own: no origin, or commits made here."""
    own, shared = git_folders(folder)
    config = configparser.ConfigParser(strict=False, interpolation=None)
    try:
        config.read(shared / "config")
        url = config.get('remote "origin"', "url", fallback="")
        if url.startswith(("/", "~", "file:")):
            return "a local copy"
        log = own / "logs/HEAD"
        if log.is_file() and "\tcommit" in log.read_text(errors="replace"):
            return None
    except (configparser.Error, OSError, UnicodeDecodeError):
        return None
    match = re.search(r"[:/]([^/:]+)/[^/]+?(?:\.git)?/?$", url)
    return match.group(1).lower() if match else None


def own_projects():
    found = {}
    for index, root in enumerate(ROOTS):
        folders = [root] if index == 0 else sorted(root.iterdir()) if root.is_dir() else []
        for folder in folders:
            if folder.is_dir() and not folder.is_symlink() and (index == 0 or not folder.name.startswith(".")) and inside(folder):
                found.setdefault(folder.name, folder)
    owners = {name: owner(folder) for name, folder in found.items()}
    repositories = {(who, git_folders(found[name])[1]) for name, who in owners.items() if who}
    count = Counter(who for who, _ in repositories)
    return {name: folder for name, folder in found.items()
            if owners[name] != "a local copy" and not (owners[name] and count[owners[name]] == 1)}


def connect():
    DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.close(os.open(DB, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600))
    os.chmod(DB, 0o600)
    db = sqlite3.connect(DB, timeout=5)
    if db.execute("pragma user_version").fetchone()[0] != VERSION:
        db.executescript(f"drop table if exists file; drop table if exists fts; drop table if exists state; pragma user_version={VERSION};")
        db.execute("vacuum")
    db.executescript("""
        pragma journal_mode=wal;
        create table if not exists file(id integer primary key, path text unique, project text, root text, stamp integer);
        create virtual table if not exists fts using fts5(words, content='', contentless_delete=1, detail=none,
                                                          tokenize="unicode61 remove_diacritics 0 tokenchars '_$'");
        create table if not exists state(key text primary key, value real);
    """)
    return db


def refresh():
    """Reads new and changed files. Only one refresh runs at a time."""
    db = connect()
    lock = open(f"{DB}.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    known = {path: (row, stamp) for row, path, stamp in db.execute("select id, path, stamp from file")}
    seen, changed = set(), 0
    globs = [f"--glob=*.{kind}" for kind in KINDS] + [f"--glob=!{name}" for name in SKIP]
    for name, folder in own_projects().items():
        listing = subprocess.run([RG, "--no-config", "--no-messages", "--files", "--threads=2", f"--max-filesize={MAX_BYTES}",
                                  *globs, "--", str(folder)], capture_output=True, stdin=subprocess.DEVNULL).stdout
        with db:
            for path in listing.decode("utf-8", "surrogateescape").splitlines():
                try:
                    stamp = os.stat(path).st_mtime_ns
                    seen.add(path)
                    row, before = known.get(path, (None, None))
                    if stamp == before:
                        continue
                    text = Path(path).read_text(errors="replace")
                    defined = {DEFINED + name.lower() for name in DEFINITION.findall(text)}
                    words = " ".join(tokens(text + "\n" + path[len(str(folder)):]) | defined)
                    if row is not None:
                        db.execute("delete from fts where rowid=?", (row,))
                    row = db.execute("""insert into file(path,project,root,stamp) values(?,?,?,?)
                        on conflict(path) do update set stamp=excluded.stamp, project=excluded.project returning id""",
                                     (path, name, str(folder), stamp)).fetchone()[0]
                    db.execute("insert into fts(rowid,words) values(?,?)", (row, words))
                    changed += 1
                except (OSError, UnicodeEncodeError, sqlite3.Error):
                    continue
    with db:
        for path in known.keys() - seen:
            db.execute("delete from fts where rowid=?", (known[path][0],))
            db.execute("delete from file where id=?", (known[path][0],))
        db.execute("insert or replace into state values('refreshed',?)", (time.time(),))
    return {"files": len(seen), "changed": changed}


def last_refresh():
    """When the index was last complete, or None before that."""
    if not DB.exists():
        return None
    db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=2)
    try:
        row = db.execute("select value from state where key='refreshed'").fetchone()
        return row[0] if row else None
    except sqlite3.OperationalError as error:
        if "no such table" in str(error):
            return None
        raise
    finally:
        db.close()


def refresh_later():
    subprocess.Popen(["/usr/bin/nice", "-n", "15", sys.executable, __file__, "--refresh"], start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def closest(lines, words):
    """(how many lines the closest group of all words spans, the line it starts on)"""
    last, best = {}, (10_000, 0)
    for number, text in lines:
        low = text.lower()
        for word in words:
            if word in low:
                last[word] = number
        if len(last) == len(words):
            best = min(best, (max(last.values()) - min(last.values()), min(last.values())))
    return best


def usage(define, line):
    """0 when the line defines exactly this name, 1 when it defines a longer one, 2 when it only uses it."""
    match = define.search(line) if define else None
    return 2 if not match else int(any(match.groups()))


def safe_lines(path, lines):
    """The lines to show, without secrets. The whole file is cleaned, because a key can span many lines."""
    clean = redact_code(Path(path).read_text(errors="replace"), Path(path).suffix.lower()).splitlines()
    return [{"line": number, "text": clean[number - 1].strip()[:240] if number <= len(clean) else ""} for number, _ in lines]


def find_code(query, project="", limit=8):
    words = [word.lower() for word in query.replace('"', " ").split()][:6]
    result = {"query": query, "projects": [], "files_found": 0, "index_age": None}
    asked = [sorted(tokens(word), key=len)[-1] for word in words if tokens(word)]
    if not asked:
        return result
    plain = words[0] if len(words) == 1 and NAME.fullmatch(words[0]) else None
    rows, defining, refreshed = [], [], last_refresh()
    if refreshed:
        db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=2)
        match = " AND ".join(f'"{word}"*' for word in dict.fromkeys(asked))
        look = """select f.path, f.project, f.root from fts join file f on f.id = fts.rowid
            where fts match ? and (? = '' or f.project = ? collate nocase) limit ?"""
        if plain:
            defining = db.execute(look, (f'"{DEFINED}{plain}"*', project, project, CANDIDATES)).fetchall()
        rows = list(dict.fromkeys(defining + db.execute(look, (match, project, project, 4000)).fetchall()))
        db.close()
        result["index_age"] = round(time.time() - refreshed)
    if not refreshed or result["index_age"] > STALE_AFTER:
        refresh_later()
    result["files_found"] = len(rows)
    define = re.compile(DEFINES.format(re.escape(plain)), re.I) if plain else None
    found, first = [], set(defining)
    for row in rows:
        path, _, root = row
        try:
            found.append((row not in first, not all(word in path[len(root):].lower() for word in words), -os.path.getmtime(path), *row))
        except OSError:
            continue
    ranked = []
    for _, elsewhere, age, path, owner_name, root in sorted(found)[:CANDIDATES]:
        try:
            text = Path(path).read_text(errors="replace")
        except OSError:
            continue
        lines = [(number, line) for number, line in enumerate(text.splitlines(), 1) if any(word in line.lower() for word in words)]
        if not lines and elsewhere:
            continue
        span, start = closest(lines, words)
        kind = Path(path).suffix.lower()
        weight = (sum(span > far for far in FAR_APART) + elsewhere + bool(TEST.search(path[len(root):]))
                  + (2 if kind in PAGE_KINDS else kind in PROSE_KINDS))
        order = {number: (usage(define, line), len(words) > 1 and not start <= number <= start + span, number) for number, line in lines}
        lines.sort(key=lambda line: order[line[0]])
        defines = 2 - order[lines[0][0]][0] if lines else 0
        ranked.append(((-defines, weight, -min(len(lines), 5), age), path, owner_name, root, lines[:PER_FILE], defines > 0))
    groups, copies = {}, {}
    for _, path, owner_name, root, lines, defines in sorted(ranked, key=lambda hit: hit[0]):
        same = (os.path.relpath(path, root), tuple(lines))
        if same in copies:
            if owner_name not in copies[same]["also"]:
                copies[same]["also"].append(owner_name)
            continue
        if len(copies) == max(1, min(limit, 40)):
            break
        copies[same] = {"path": same[0], "file": path, "defines": defines, "also": [], "lines": safe_lines(path, lines)}
        groups.setdefault(owner_name, []).append(copies[same])
    result["projects"] = [{"project": key, "files": value} for key, value in groups.items()]
    return result


def as_text(result):
    age = result["index_age"]
    if age is None:
        return "The code index is being built for the first time, which takes about two minutes. Search again then."
    lines = []
    for group in result["projects"]:
        for file in group["files"]:
            lines.append(f"{group['project']}/{file['path']}" + (" (defines it)" if file["defines"] else "")
                         + (f" (same file in {', '.join(file['also'])})" if file["also"] else ""))
            lines += [f"  {line['line']}: {line['text']}" for line in file["lines"]]
    if not lines:
        lines.append("Nothing found in the user's own projects.")
    elif result["files_found"] > sum(len(group["files"]) for group in result["projects"]):
        lines.append(f"{result['files_found']} files match in all. Add a word or name a project to narrow it.")
    if age > STALE_AFTER:
        since = f"{age // 60} minutes" if age < 7200 else f"{age // 3600} hours"
        lines.append(f"Files changed in the last {since} may be missing. They are being read in now; search again in a few seconds.")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("query", nargs="*")
    parser.add_argument("--project", default="")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("-n", type=int, default=8)
    args = parser.parse_args()
    if args.refresh:
        print(json.dumps(refresh()))
        return
    result = find_code(" ".join(args.query), args.project, args.n)
    print(json.dumps(result, ensure_ascii=False) if args.json else as_text(result))


if __name__ == "__main__":
    main()
