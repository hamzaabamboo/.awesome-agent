#!/usr/bin/env python3
"""Ends the job that is about to fill the disk with paged-out memory, which freezes and restarts the Mac.

guard.py             watches until stopped; launchd keeps it running
guard.py --show      prints memory, disk and the biggest jobs now, and ends nothing
"""
import argparse
from collections import deque
from dataclasses import dataclass
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import time

from jobs import VIDEO_DECODER, find_jobs
from processes import Reader, disk_free, folder_of, identity, swap_used

HOME = Path.home()
STATE = HOME / ".local/state/memory-guard"
DATABASE = HOME / ".t3/userdata/statev2.sqlite"
T3 = HOME / ".t3/bin/t3"
FALLBACK = "Receptionist"
LOG_LIMIT = 2_000_000


@dataclass
class Limits:
    window: float = 45
    reserve: float = 2.0
    growth: float = 1.0
    floor: float = 2.0
    floor_swap: float = 4.0
    creep: float = 0.2
    ceiling: float = 14.0
    smallest: float = 1.0
    huge: float = 8.0
    tick: float = 2
    pause: float = 15


def judge(samples, limits):
    """("end" | "end huge" | "close" | None, reason) from (time, swap, free) samples, oldest first."""
    now, swap, free = samples[-1]
    recent = [sample for sample in samples if now - sample[0] <= limits.window]
    grown = swap - min(used for _, used, _ in recent)
    lost = max(left for _, _, left in recent) - free
    worse = grown >= limits.creep or lost >= limits.creep
    fast = grown >= limits.growth
    if fast and free - grown < limits.reserve:
        return "end", f"swap grew {grown:.1f} GB in {limits.window:.0f} s and {free:.1f} GB of disk is left"
    if free < limits.floor and swap >= limits.floor_swap and worse:
        return "end", f"{free:.1f} GB of disk is left with {swap:.1f} GB of swap"
    if fast and swap >= limits.ceiling:
        return "end", f"swap is at {swap:.1f} GB and still growing"
    if lost >= limits.growth and free - lost < limits.reserve:
        return "end huge", f"free disk fell {lost:.1f} GB in {limits.window:.0f} s and {free:.1f} GB is left"
    if (fast and free - 2 * grown < limits.reserve) or (free < 2 * limits.floor and swap >= limits.floor_swap):
        return "close", f"swap {swap:.1f} GB (+{grown:.1f}), {free:.1f} GB of disk left"
    return None, ""


def alive(process):
    facts = identity(process.pid)
    return facts is not None and facts[3] == process.started


def signal_all(members, number):
    refused = 0
    for process in members:
        try:
            if alive(process):
                os.kill(process.pid, number)
        except ProcessLookupError:
            pass
        except PermissionError:
            refused += 1
    return refused


def end(job, rescan, patience=2.0):
    """Pauses the whole job so that it stops growing, then ends it. Returns the processes still there."""
    signal_all(job.members, signal.SIGSTOP)
    known = {process.pid for process in job.members}
    late = [process for found in rescan() if found.key == job.key for process in found.members if process.pid not in known]
    members = job.members + late
    signal_all(late, signal.SIGSTOP)
    signal_all(members, signal.SIGTERM)
    signal_all(members, signal.SIGCONT)
    until = time.monotonic() + patience
    while time.monotonic() < until and any(map(alive, members)):
        time.sleep(0.1)
    signal_all(members, signal.SIGKILL)
    until = time.monotonic() + patience
    while time.monotonic() < until and any(map(alive, members)):
        time.sleep(0.1)
    return [process.pid for process in members if alive(process)]


class Log:
    def __init__(self, folder):
        self.folder, self.path = folder, folder / "guard.log"
        folder.mkdir(parents=True, exist_ok=True)

    def write(self, kind, text):
        if self.path.exists() and self.path.stat().st_size > LOG_LIMIT:
            self.path.replace(self.path.with_suffix(".old.log"))
        with self.path.open("a") as file:
            file.write(f"{time.strftime('%m-%d %H:%M:%S')} {kind} {text}\n")

    def status(self, swap, free, jobs):
        data = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "pid": os.getpid(), "swap_gb": round(swap, 2), "free_gb": round(free, 2), "jobs": lines(jobs, 5)}
        fresh = self.folder / "status.new"
        fresh.write_text(json.dumps(data, indent=1) + "\n")
        fresh.replace(self.folder / "status.json")


def lines(jobs, count):
    return [f"{job.size:.1f} GB {job.label} ({len(job.members)} processes, session {job.marks.get('thread', 'unknown')})" for job in jobs[:count]]


class Guard:
    def __init__(self, limits, log, only=None, tell=True, clock=time.monotonic):
        self.limits, self.log, self.only, self.tell, self.clock = limits, log, only, tell, clock
        self.reader, self.samples = Reader(), deque()
        self.quiet_until, self.last_close, self.last_scan, self.nothing_at = 0, -1e9, -1e9, -1e9

    def jobs(self):
        found = find_jobs(self.reader.scan())
        return [job for job in found if self.only is None or job.marks.get("thread") == self.only]

    def step(self):
        now, swap, free = self.clock(), swap_used(), disk_free()
        self.samples.append((now, swap, free))
        while now - self.samples[0][0] > self.limits.window:
            self.samples.popleft()
        verdict, reason = judge(self.samples, self.limits)
        if verdict in ("end", "end huge") and now >= self.quiet_until:
            self.act(reason, now, self.limits.smallest if verdict == "end" else self.limits.huge)
        elif verdict == "close" and now - self.last_close > 300:
            self.last_close = now
            self.log.write("CLOSE", f"{reason}. Biggest: {'; '.join(lines(self.jobs(), 3)) or 'none'}")
        elif now - self.last_scan > 20:
            self.last_scan = now
            self.log.status(swap, free, self.jobs())

    def act(self, reason, now, smallest):
        job = next((job for job in self.jobs() if job.size >= smallest), None)
        if job is None:
            if now - self.nothing_at > 60:
                self.nothing_at = now
                self.log.write("NOTHING-TO-END", reason)
            return
        folder, text = folder_of(job.biggest.pid), lines([job], 1)[0]
        left = end(job, self.jobs)
        self.log.write("ENDED", f"{text} in {folder or 'unknown folder'}; {reason}{f'; still there: {left}' if left else ''}")
        self.samples.clear()
        self.quiet_until = self.clock() + self.limits.pause
        if self.tell:
            facts = {"thread": job.marks.get("thread"), "label": job.label, "size": round(job.size, 1), "folder": folder, "reason": reason,
                     "decoder": job.key == VIDEO_DECODER}
            subprocess.Popen([sys.executable, "-B", __file__, "--tell", json.dumps(facts)], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)


def open_thread(db, thread_id):
    row = db.execute("select title, archived_at, deleted_at, payload_json from orchestration_v2_projection_threads where thread_id = ?",
                     (thread_id,)).fetchone()
    return bool(row) and not row[1] and not row[2] and not json.loads(row[3]).get("settledAt")


def receiver(db, thread_id):
    if thread_id and open_thread(db, thread_id):
        return thread_id
    rows = db.execute("select thread_id from orchestration_v2_projection_threads where title = ? and archived_at is null and deleted_at is null"
                      " order by updated_at desc", (FALLBACK,)).fetchall()
    return next((row[0] for row in rows if open_thread(db, row[0])), None)


def message(facts, own):
    whose = "a job of yours" if own else f"a job (session {facts['thread'] or 'unknown'}, not open any more)"
    cause = " It decodes video for another program; look for the one that was reading video." if facts["decoder"] else ""
    return (f"[Automatic message from the memory guard (services/memory-guard), not from the user.]\n\n"
            f"The guard ended {whose}: {facts['label']}, {facts['size']} GB, in {facts['folder'] or 'an unknown folder'}. Reason: {facts['reason']}. "
            f"A full disk freezes and restarts this Mac, as on December 26.{cause}\n"
            "Don't start it again the same way: use less data at a time, close the browser between runs, or run it on Colab. The rest of your work goes on.")


def tell(facts, log, send=subprocess.run):
    db = sqlite3.connect(f"file:{DATABASE}?mode=ro", uri=True, timeout=20)
    target = receiver(db, facts["thread"])
    if target is None:
        log.write("NOT-TOLD", "no open session")
        return
    done = send([str(T3), "thread", "send", target, message(facts, target == facts["thread"]), "--json"], capture_output=True, text=True, timeout=120,
                env={**os.environ, "DO_NOT_TRACK": "1"})
    log.write("TOLD" if done.returncode == 0 else "NOT-TOLD", target if done.returncode == 0 else done.stderr.strip()[-200:])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--show", action="store_true")
    parser.add_argument("--tell", help=argparse.SUPPRESS)
    parser.add_argument("--state", type=Path, default=STATE, help=argparse.SUPPRESS)
    parser.add_argument("--only", help=argparse.SUPPRESS)
    parser.add_argument("--limit", action="append", default=[], metavar="NAME=VALUE", help=argparse.SUPPRESS)
    options = parser.parse_args()
    limits = Limits(**{name: float(value) for name, value in (item.split("=") for item in options.limit)})
    log = Log(options.state)
    if options.tell:
        return tell(json.loads(options.tell), log)
    guard = Guard(limits, log, options.only, tell=options.only is None)
    if options.show:
        print(f"swap {swap_used():.1f} GB, disk free {disk_free():.1f} GB")
        print("\n".join(lines(guard.jobs(), 15)))
        return
    log.write("START", f"pid {os.getpid()}")
    failures = 0
    while True:
        try:
            guard.step()
            failures = 0
        except Exception as error:
            failures += 1
            log.write("ERROR", f"{type(error).__name__}: {error}")
            if failures == 20:
                raise
        time.sleep(limits.tick)


if __name__ == "__main__":
    main()
