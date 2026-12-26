#!/usr/bin/env python3
"""board.py list | set 'REQUEST' state=... result=... [who= thread= environment= link= picture= checked= shows= due= rename=]

One line for every request of the user, read by T3's home page. A line cannot be finished on somebody's word:
`done` needs `checked`, what the Receptionist did to see it work the way the user would. A question for a yes needs `shows`,
the picture or file with the content the user decides on.
"""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import sys

BOARD = Path(os.environ.get("RECEPTIONIST_BOARD", Path.home() / ".local/state/receptionist/board.json"))
STATES = ("working", "needs_you", "done")
FIELDS = {"state", "result", "who", "thread", "environment", "link", "picture", "checked", "shows", "due"}
HEARSAY = re.compile(r"\b(?:reported|says|said|according to|told me|(?:session|guy) (?:reports|tells|writes))\b", re.I)
ASKS_FOR_A_YES = re.compile(r"\b(?:publish|push|ship|merge|deploy|send|replace|delete|go live|install)\b", re.I)


def faults(item):
    found = []
    if item.get("state") not in STATES:
        found.append(f"state is one of {', '.join(STATES)}")
    if not item.get("result"):
        found.append("result is missing: one plain sentence")
    if item.get("state") == "done" and (len(item.get("checked", "")) < 15 or HEARSAY.search(item["checked"])):
        found.append("done needs checked: what you opened, tapped, looked at or listened to yourself, not what a session reported")
    if item.get("state") == "needs_you" and ASKS_FOR_A_YES.search(f"{item['asked']} {item.get('result', '')}") and not Path(item.get("shows", "")).is_file():
        found.append("a question for a yes needs shows: the file with the picture or text that shows what the user decides on")
    for field in ("picture", "shows"):
        if item.get(field) and not Path(item[field]).is_file():
            found.append(f"{field} is not a file: {item[field]}")
    return found


def order(items):
    items.sort(key=lambda item: item["when"], reverse=True)
    items.sort(key=lambda item: (("needs_you", "working", "done").index(item["state"]), item.get("due") or "9"))


def change(items, asked, values):
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    known = [item for item in items if item["asked"] == asked] or [item for item in items if item["asked"].lower().startswith(asked.lower())]
    if len(known) > 1:
        raise SystemExit("Several requests start like this: " + "; ".join(item["asked"] for item in known))
    new = {**(known[0] if known else {"asked": asked}), "when": now}
    if "rename" in values:
        new["asked"] = values.pop("rename")
    if unknown := set(values) - FIELDS:
        raise SystemExit(f"Unknown: {', '.join(sorted(unknown))}")
    if values.get("state") not in (None, "done", new.get("state")):
        new.pop("checked", None)
    new.update(values)
    if found := faults(new):
        raise SystemExit("Not written. " + ". ".join(found) + ".")
    items[:] = [item for item in items if not known or item is not known[0]] + [new]
    return new


def main(arguments):
    board = json.loads(BOARD.read_text()) if BOARD.exists() else {"items": []}
    if arguments[:1] == ["list"]:
        for item in board["items"]:
            print(f"{item['state']:9} {item['when'][5:16]}  {item['asked']} | {item['result']}" + (f"  !! {'; '.join(faults(item))}" if faults(item) else ""))
        return
    if len(arguments) < 3 or arguments[0] != "set" or not all("=" in part for part in arguments[2:]):
        raise SystemExit(__doc__)
    print(json.dumps(change(board["items"], arguments[1], dict(part.split("=", 1) for part in arguments[2:])), ensure_ascii=False))
    order(board["items"])
    board["updated"] = datetime.now().astimezone().isoformat(timespec="seconds")
    fresh = BOARD.with_suffix(".new")
    fresh.write_text(json.dumps(board, ensure_ascii=False, indent=1))
    fresh.replace(BOARD)


if __name__ == "__main__":
    main(sys.argv[1:])
