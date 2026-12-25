#!/usr/bin/env python3
import argparse
import fcntl
import glob
import json
import os
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone

CLI_HOME = os.path.expanduser(os.environ.get("COLAB_CLI_HOME", "~/.config/colab-cli"))
HISTORY = os.path.join(CLI_HOME, "history")
LEDGER = os.path.join(CLI_HOME, "usage-ledger.tsv")
QUEUE = os.path.join(CLI_HOME, "queue.json")
QUEUE_LOCK = os.path.join(CLI_HOME, "queue.lock")
MAX_SLOTS = 3
QUEUE_TTL = 6 * 3600
COLAB = os.path.expanduser("~/.local/bin/colab")
JST = timezone(timedelta(hours=9))


def colab_usage():
    env = dict(os.environ, DO_NOT_TRACK="1")
    out = subprocess.run([COLAB, "--auth", "adc", "usage"], stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, timeout=60, env=env).stdout
    balance = re.search(r"balance:\s*([\d.]+)", out)
    rate = re.search(r"rate:\s*([\d.]+)", out)
    active = re.search(r"assignments:\s*(\d+)", out)
    if not balance:
        raise SystemExit(f"colab usage gave no balance:\n{out}")
    return float(balance.group(1)), float(rate.group(1)) if rate else 0.0, int(active.group(1)) if active else 0


def snapshot(label):
    balance, rate, active = colab_usage()
    new = not os.path.exists(LEDGER)
    with open(LEDGER, "a", encoding="utf-8") as handle:
        if new:
            handle.write("time_jst\tlabel\tbalance_cu\trate_cu_per_hr\tactive\n")
        handle.write(f"{datetime.now(JST):%Y-%m-%d %H:%M}\t{label}\t{balance:.2f}\t{rate:.2f}\t{active}\n")
    print(f"{label}: balance {balance:.2f} CU, rate {rate:.2f}/hr, active {active}")


def sessions(since):
    rows = []
    for path in sorted(glob.glob(os.path.join(HISTORY, "*.jsonl"))):
        name = os.path.basename(path)[:-6]
        start = None
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                kind = event.get("event_type")
                stamp = datetime.fromisoformat(event["timestamp"]) if "timestamp" in event else None
                if kind == "session_created":
                    start = (stamp, event.get("accelerator", "?"))
                elif kind == "session_terminated" and start:
                    rows.append((name, start[1], start[0], stamp))
                    start = None
        if start:
            rows.append((name, start[1], start[0], None))
    return [row for row in rows if (row[3] or datetime.now(timezone.utc)) >= since]


def report(days):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    now = datetime.now(timezone.utc)
    hours = {}
    print(f"sessions since {since.astimezone(JST):%Y-%m-%d %H:%M} JST")
    for name, accel, start, end in sessions(since):
        span = ((end or now) - max(start, since)).total_seconds() / 3600
        hours[accel] = hours.get(accel, 0) + span
        state = "RUNNING" if end is None else f"{end.astimezone(JST):%m-%d %H:%M}"
        print(f"  {name:40} {accel:5} {start.astimezone(JST):%m-%d %H:%M} -> {state:11} {span:6.2f} h")
    print("hours by accelerator: " + (", ".join(f"{k} {v:.2f}" for k, v in sorted(hours.items())) or "none"))
    if os.path.exists(LEDGER):
        with open(LEDGER, encoding="utf-8") as handle:
            rows = [line.rstrip("\n").split("\t") for line in handle][1:]
        cutoff = f"{since.astimezone(JST):%Y-%m-%d %H:%M}"
        window = [row for row in rows if row[0] >= cutoff]
        if len(window) >= 2:
            print(f"balance {float(window[0][2]):.2f} -> {float(window[-1][2]):.2f} CU over ledger window "
                  f"({len(window)} snapshots)")
    snapshot("report")


def load_queue():
    try:
        with open(QUEUE, encoding="utf-8") as handle:
            items = json.load(handle)
        cutoff = time.time() - QUEUE_TTL
        return [i for i in items if isinstance(i, dict) and i.get("job") and i.get("ts", 0) >= cutoff]
    except (OSError, ValueError):
        return []


def save_queue(items):
    os.makedirs(CLI_HOME, exist_ok=True)
    tmp = QUEUE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as handle:
        json.dump(items, handle, indent=1)
    os.replace(tmp, QUEUE)


def queue_cmd(action, job=None, owner="", active_override=None):
    os.makedirs(CLI_HOME, exist_ok=True)
    with open(QUEUE_LOCK, "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = load_queue()
        if action == "join":
            if not any(i["job"] == job for i in items):
                items.append({"job": job, "owner": owner, "ts": time.time()})
                save_queue(items)
            pos = next(idx for idx, i in enumerate(items, 1) if i["job"] == job)
            active = active_override if active_override is not None else colab_usage()[2]
            ready = pos == 1 and active < MAX_SLOTS
            print(f"job={job} position={pos}/{len(items)} active={active}/{MAX_SLOTS} status={'READY' if ready else 'WAIT'}")
        elif action == "leave":
            items = [i for i in items if i["job"] != job]
            save_queue(items)
            nxt = items[0]["job"] if items else "none"
            print(f"left={job} next={nxt} remaining={len(items)}")
        else:
            active = active_override if active_override is not None else colab_usage()[2]
            print(f"active={active}/{MAX_SLOTS} queued={len(items)}")
            for idx, item in enumerate(items, 1):
                age_m = int((time.time() - item["ts"]) // 60)
                who = f" ({item['owner']})" if item.get("owner") else ""
                print(f"  {idx}. {item['job']}{who} ({age_m}m)")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    snap = sub.add_parser("snapshot")
    snap.add_argument("label")
    rep = sub.add_parser("report")
    rep.add_argument("--days", type=float, default=1)
    q = sub.add_parser("queue")
    q.add_argument("action", choices=["join", "leave", "status"])
    q.add_argument("job", nargs="?")
    q.add_argument("--owner", default="")
    q.add_argument("--active", type=int, default=None)
    args = parser.parse_args()
    if args.cmd == "snapshot":
        snapshot(args.label)
    elif args.cmd == "queue":
        if args.action in ("join", "leave") and not args.job:
            parser.error(f"queue {args.action} requires a job name")
        queue_cmd(args.action, args.job, args.owner, args.active)
    else:
        report(args.days)


if __name__ == "__main__":
    main()
