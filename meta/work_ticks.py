#!/usr/bin/env python3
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
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--environment-id", required=True)
    args = parser.parse_args(argv)
    try:
        policy = json.loads(POLICY.read_text())
        calendar = json.loads(CALENDAR.read_text())
        result = check(policy, calendar, args.task_id, args.project_id, args.environment_id,
                       datetime.now(ZoneInfo("Asia/Tokyo")), Path(policy["clocked_off"]).expanduser())
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(json.dumps({"allow": False, "error": type(error).__name__, "reason": str(error)}))
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
