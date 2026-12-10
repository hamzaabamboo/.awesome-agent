#!/usr/bin/env python3
import argparse
import glob
import importlib.util
import json
import os
import time
from datetime import datetime, timedelta, timezone

STATE_DIR = os.path.expanduser("~/.config/agent-usage")
CLAUDE_SNAPSHOT = os.path.join(STATE_DIR, "claude.json")
CLAUDE_CACHE = os.path.join(STATE_DIR, "claude-token-cache.json")
STATE = os.path.join(STATE_DIR, "state.json")
CLAUDE_MAX_AGE = 3600
ROUTE_PIN =os.path.join(STATE_DIR, "route-pin.txt")
CODEX_SESSIONS = os.path.expanduser("~/.codex/sessions")
CLAUDE_PROJECTS = os.path.expanduser("~/.claude/projects")
COLAB_LEDGER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "colab-gpu", "scripts", "colab_ledger.py")
JST = timezone(timedelta(hours=9))
PACE_SLACK = 10.0
HARD_STOP = 90.0
TAIL_BYTES = 2_000_000


def pace(used, resets_at, window_minutes):
    window = window_minutes * 60
    if resets_at <= time.time():
        used = 0.0
        resets_at += window * (1 + (time.time() - resets_at) // window)
    elapsed = max(0.0, min(100.0, 100.0 * (time.time() - (resets_at - window)) / window))
    if used >= HARD_STOP:
        verdict = "STOP"
    elif used > elapsed + PACE_SLACK:
        verdict = "AHEAD"
    else:
        verdict = "OK"
    return {"used": used, "elapsed": round(elapsed, 1), "resets": fmt(resets_at), "verdict": verdict}


def fmt(epoch):
    return datetime.fromtimestamp(epoch, JST).strftime("%m-%d %H:%M JST")


def tail_lines(path):
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        handle.seek(max(0, handle.tell() - TAIL_BYTES))
        return handle.read().decode("utf-8", "replace").splitlines()


def codex():
    paths = sorted(glob.glob(os.path.join(CODEX_SESSIONS, "*", "*", "*", "*.jsonl")), key=os.path.getmtime, reverse=True)
    for path in paths[:20]:
        for line in reversed(tail_lines(path)):
            if '"rate_limits"' not in line:
                continue
            try:
                limits = json.loads(line)["payload"]["rate_limits"]
            except (ValueError, KeyError, TypeError):
                continue
            windows = {}
            for key in ("primary", "secondary"):
                window = limits.get(key)
                if window:
                    label = "weekly" if window["window_minutes"] >= 10080 else f"{window['window_minutes'] // 60}h"
                    windows[label] = pace(window["used_percent"], window["resets_at"], window["window_minutes"])
            return {"source": fmt(os.path.getmtime(path)), "plan": limits.get("plan_type"),
                    "reached": limits.get("rate_limit_reached_type"), "windows": windows}
    return None


def claude_limits():
    if not os.path.exists(CLAUDE_SNAPSHOT):
        return None
    with open(CLAUDE_SNAPSHOT, encoding="utf-8") as handle:
        snap = json.load(handle)
    if time.time() - snap["ts"] > CLAUDE_MAX_AGE:
        return {"source": f"{fmt(snap['ts'])} (stale, ignored)", "windows": {}}
    spans = {"five_hour": ("5h", 300), "seven_day": ("weekly", 10080)}
    windows = {}
    for key, (label, minutes) in spans.items():
        window = snap.get("rate_limits", {}).get(key)
        if window and window.get("resets_at"):
            windows[label] = pace(float(window["used_percentage"]), float(window["resets_at"]), minutes)
    return {"source": fmt(snap["ts"]), "windows": windows}


def claude_tokens():
    cache = {}
    if os.path.exists(CLAUDE_CACHE):
        with open(CLAUDE_CACHE, encoding="utf-8") as handle:
            cache = json.load(handle)
    week_ago = time.time() - 7 * 86400
    fresh = {}
    for path in glob.glob(os.path.join(CLAUDE_PROJECTS, "*", "*.jsonl")):
        stat = os.stat(path)
        if stat.st_mtime < week_ago:
            continue
        entry = cache.get(path, {"offset": 0, "last_id": None, "hours": {}})
        if stat.st_size < entry["offset"]:
            entry = {"offset": 0, "last_id": None, "hours": {}}
        with open(path, "rb") as handle:
            handle.seek(entry["offset"])
            for raw in handle:
                if not raw.endswith(b"\n"):
                    break
                entry["offset"] += len(raw)
                if b'"usage"' not in raw:
                    continue
                try:
                    record = json.loads(raw)
                    message = record["message"]
                    usage = message["usage"]
                    hour = record["timestamp"][:13]
                except (ValueError, KeyError, TypeError):
                    continue
                if message.get("id") == entry.get("last_id"):
                    continue
                entry["last_id"] = message.get("id")
                bucket = entry["hours"].setdefault(hour, [0, 0])
                bucket[0] += usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0) + usage.get("output_tokens", 0)
                bucket[1] += usage.get("cache_read_input_tokens", 0)
        fresh[path] = entry
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(CLAUDE_CACHE, "w", encoding="utf-8") as handle:
        json.dump(fresh, handle)
    now = datetime.now(timezone.utc)
    totals = {}
    for label, delta in (("5h", timedelta(hours=5)), ("weekly", timedelta(days=7))):
        cutoff = (now - delta).strftime("%Y-%m-%dT%H")
        billed = cached = 0
        for entry in fresh.values():
            for hour, (b, c) in entry["hours"].items():
                if hour >= cutoff:
                    billed += b
                    cached += c
        totals[label] = {"billed_tokens": billed, "cache_read_tokens": cached}
    return totals


def colab():
    if not os.path.exists(COLAB_LEDGER):
        return None
    spec = importlib.util.spec_from_file_location("colab_ledger", COLAB_LEDGER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        balance, rate, active = module.colab_usage()
    except (SystemExit, Exception) as error:
        return {"error": str(error).splitlines()[0]}
    return {"balance_cu": balance, "rate_cu_per_hr": rate, "active": active, "verdict": "ASK" if balance < 50 else "OK"}


def worst(windows):
    order = {"OK": 0, "AHEAD": 1, "STOP": 2}
    return max((w["verdict"] for w in windows.values()), key=order.get, default="UNKNOWN")


def read_pin():
    try:
        with open(ROUTE_PIN, encoding="utf-8") as handle:
            return handle.read().strip() or None
    except OSError:
        return None


def route(codex_state, claude_state):
    codex_v = worst(codex_state["windows"]) if codex_state else "UNKNOWN"
    if codex_state and codex_state.get("reached"):
        codex_v = "STOP"
    claude_v = worst(claude_state["windows"]) if claude_state else "UNKNOWN"
    pinned = read_pin()
    if pinned:
        return codex_v, claude_v, pinned
    if claude_v in ("OK", "UNKNOWN"):
        return codex_v, claude_v, "main claude-opus-5-5 medium; side claude-sonnet-5-5 medium"
    if claude_v == "AHEAD":
        return codex_v, claude_v, "main claude-opus-5-5 medium; side claude-sonnet-5-5 medium (Claude ahead of pace: narrow fan-out)"
    return codex_v, claude_v, "main gemini-4-neon low; side gemini-4-hydrogen medium (Claude at limit; OpenAI models are never routed)"


def show_windows(name, state):
    if not state or not state.get("windows"):
        print(f"{name}: no limit data")
        return
    for label, w in state["windows"].items():
        print(f"{name} {label}: {w['used']:.0f}% used, {w['elapsed']:.0f}% of window elapsed, resets {w['resets']} -> {w['verdict']}")
    print(f"{name} data as of {state['source']}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-colab", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    codex_state = codex()
    claude_state = claude_limits()
    tokens = claude_tokens()
    colab_state = None if args.no_colab else colab()
    codex_v, claude_v, routing = route(codex_state, claude_state)
    result = {"checked": datetime.now(JST).strftime("%Y-%m-%d %H:%M JST"), "codex": codex_state, "claude": claude_state,
              "claude_tokens": tokens, "colab": colab_state, "verdicts": {"codex": codex_v, "claude": claude_v}, "routing": routing}
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=1)
    if args.json:
        print(json.dumps(result, indent=1))
        return
    show_windows("codex", codex_state)
    show_windows("claude", claude_state)
    for label, t in tokens.items():
        print(f"claude tokens {label}: {t['billed_tokens']:,} billed, {t['cache_read_tokens']:,} cache-read")
    if colab_state:
        if "error" in colab_state:
            print(f"colab: {colab_state['error']}")
        else:
            print(f"colab: {colab_state['balance_cu']:.2f} CU, {colab_state['rate_cu_per_hr']:.2f} CU/hr, {colab_state['active']} active -> {colab_state['verdict']}")
    print(f"routing: {routing}")


if __name__ == "__main__":
    main()
