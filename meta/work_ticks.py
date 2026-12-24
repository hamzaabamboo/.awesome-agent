#!/usr/bin/env python3
"""Whether a work timer may run now: work hours, weekends, Japanese holidays and the clocked-off marker.

--gate NAME   for the "Gate script" field of a T3 scheduled task: exit 0 starts the run, 1 skips it without waking the agent.
              A broken policy or calendar also exits 0, so the agent wakes and reports it.
--task-id ... prints the decision as JSON for an agent that is already awake.
"""
import argparse
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
POLICY = ROOT / "shared/work-ticks.local.json"
CALENDAR = ROOT / "shared/work-holidays.json"


def check(policy, calendar, task_id, project_id, environment_id, now, marker):
    if project_id != policy["project_id"] or environment_id != policy["environment_id"]:
        raise ValueError("Work tick scope mismatch")
    if task_id not in policy["tasks"]:
        raise ValueError("Task outside work tick allowlist")
    if now.tzinfo is None:
        raise ValueError("Timezone-aware timestamp required")
    digest = hashlib.sha256(json.dumps(calendar["years"], sort_keys=True, ensure_ascii=False,
                                       separators=(",", ":")).encode()).hexdigest()
    if digest != policy["calendar_sha256"]:
        raise ValueError("Official holiday calendar integrity mismatch")
    local = now.astimezone(ZoneInfo(policy["timezone"]))
    task = policy["tasks"][task_id]
    year = str(local.year)
    if year not in calendar["years"]:
        raise ValueError("Official holiday calendar does not cover this year")
    holidays = calendar["years"][year]
    if not isinstance(holidays, dict) or len(holidays) != calendar["counts"][year] or len(holidays) < 16:
        raise ValueError("Official holiday calendar is incomplete")
    for day, name in holidays.items():
        if str(date.fromisoformat(day).year) != year or not isinstance(name, str) or not name:
            raise ValueError("Invalid official holiday entry")
    current = local.strftime("%H:%M")
    before_end = current <= task["end"] if task["end_inclusive"] else current < task["end"]
    try:
        marker.lstat()
        clocked_off = True
    except FileNotFoundError:
        clocked_off = False
    if clocked_off:
        reason = "clocked off"
    elif local.weekday() >= 5:
        reason = "weekend"
    elif local.date().isoformat() in holidays:
        reason = "Japanese public holiday"
    elif not (task["start"] <= current and before_end):
        reason = "outside work hours"
    else:
        reason = "working hours"
    return {"allow": reason == "working hours", "reason": reason, "checked_at": local.isoformat(),
            "task_id": task_id, "project_id": project_id, "environment_id": environment_id}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--gate", metavar="NAME")
    parser.add_argument("--task-id")
    parser.add_argument("--project-id")
    parser.add_argument("--environment-id")
    args = parser.parse_args(argv)
    if not args.gate and not (args.task_id and args.project_id and args.environment_id):
        parser.error("give --gate, or --task-id, --project-id and --environment-id")
    try:
        policy = json.loads(POLICY.read_text())
        calendar = json.loads(CALENDAR.read_text())
        task_id, project_id, environment_id = args.task_id, args.project_id, args.environment_id
        if args.gate:
            task_id = {task["name"]: key for key, task in policy["tasks"].items()}[args.gate]
            project_id, environment_id = policy["project_id"], policy["environment_id"]
        result = check(policy, calendar, task_id, project_id, environment_id,
                       datetime.now(ZoneInfo("Asia/Tokyo")), Path(policy["clocked_off"]).expanduser())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"allow": False, "error": type(error).__name__, "reason": str(error)}))
        return 0 if args.gate else 2
    print(json.dumps(result))
    return 1 if args.gate and not result["allow"] else 0


if __name__ == "__main__":
    sys.exit(main())
