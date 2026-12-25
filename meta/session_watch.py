#!/usr/bin/env python3
import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services/keep-going"))
from keep_going import last_stop

STATE = Path.home() / ".t3/userdata/statev2.sqlite"
ACTIVE = {"queued", "preparing", "starting", "running", "waiting"}
RECENT_THREADS = """
select thread_id, title from orchestration_v2_projection_threads
where deleted_at is null and archived_at is null and updated_at > ?
"""
ACTIVE_THREADS = """
select distinct t.thread_id, t.title from orchestration_v2_projection_runs r
join orchestration_v2_projection_threads t on t.thread_id = r.thread_id
where r.status in ('queued', 'preparing', 'starting', 'running', 'waiting') and t.deleted_at is null
"""
RUNS = """
select provider_instance_id, status, requested_at, payload_json from orchestration_v2_projection_runs
where thread_id = ? order by ordinal desc limit 10
"""
FAILED_ITEMS = """
select updated_at, payload_json from orchestration_v2_projection_turn_items
where thread_id = ? and type in ('command_execution', 'dynamic_tool') and status = 'failed' and updated_at > ?
"""


def stamp(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")


def denials(db, thread_id, since):
    found = []
    for updated, payload in db.execute(FAILED_ITEMS, (thread_id, since)):
        if "Permission to use" in payload and "has been denied" in payload:
            item = json.loads(payload)
            found.append({"at": updated, "command": str(item.get("input") or item.get("command"))[:200]})
    return sorted(found, key=lambda denial: denial["at"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=int, default=30)
    parser.add_argument("--run-hours", type=int, default=12)
    args = parser.parse_args()
    now = datetime.now(timezone.utc)
    since = stamp(now - timedelta(minutes=args.minutes))
    oldest = stamp(now - timedelta(hours=args.run_hours))
    with sqlite3.connect(f"file:{STATE}?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        threads = dict(db.execute(RECENT_THREADS, (oldest,)).fetchall() + db.execute(ACTIVE_THREADS).fetchall())
        for thread_id, title in threads.items():
            runs = [run for run in db.execute(RUNS, (thread_id,)) if run[1] in ACTIVE or run[2] > oldest][::-1]
            if not runs:
                continue
            _, status, _, payload = runs[-1]
            active = [run for run in runs if run[1] in ACTIVE]
            denied = denials(db, thread_id, since)
            stop = None if active else last_stop(db, thread_id, now)
            if not (active or denied or stop or status == "failed"):
                continue
            row = {"title": title, "threadId": thread_id,
                   "runs": [f"{run[0]}:{run[1]}" for run in (active or runs[-1:])], "denied": denied}
            if status == "failed":
                row["failure"] = payload[-400:]
            if stop:
                row["stopped"] = {"by": stop["kind"], "at": stamp(stop["at"]), "resets": stop["reset"] and stamp(stop["reset"])}
            print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
