#!/usr/bin/env python3
import argparse
import glob
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone

STATE_DIR = os.path.expanduser("~/.config/agent-usage")
STATE = os.path.join(STATE_DIR, "state.json")
DRAIN = os.path.join(STATE_DIR, "drain.json")
ACCOUNTS = os.path.join(STATE_DIR, "accounts.json")
PERSONAL = "claudeAgent"
CLAUDE_MAX_AGE = 3600
CODEX_SESSIONS = os.path.expanduser("~/.codex/sessions")
T3_PROVIDER_LOGS = os.path.expanduser("~/.t3/userdata/logs/provider")
T3_MAX_AGE = 3 * 3600
T3_LOG_SCAN = 40
CLAUDE_ACCOUNTS = {
    "default": (os.path.expanduser("~/.claude/projects"), os.path.join(STATE_DIR, "claude-token-cache.json")),
    "work": (os.path.expanduser("~/.claude-work/projects"), os.path.join(STATE_DIR, "claude-work-token-cache.json")),
}
AGY_CACHE = os.path.join(STATE_DIR, "antigravity.json")
AGY_MAX_AGE = 1800
AGY_REFRESH_AGE = 300
AGY_TOKENS = ("jetski-standalone-oauth-token", "antigravity-oauth-token")
COLAB_LEDGER = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", "colab-gpu", "scripts", "colab_ledger.py")
JST = timezone(timedelta(hours=9))
TIERS = {
    "claude": ("claude-fable-5-2", "claude-opus-5-6", "claude-sonnet-5-6"),
    "codex": ("gpt-6.3-astra", "gpt-6.1-sol", "gpt-6.1-terra"),
    "antigravity": ("gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen"),
}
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
            if not isinstance(limits, dict) or not limits:
                continue
            windows = {}
            reached = limits.get("rate_limit_reached_type")
            expired = set()
            for key in ("primary", "secondary"):
                window = limits.get(key)
                if not isinstance(window, dict) or not window.get("resets_at"):
                    continue
                if window["resets_at"] <= time.time():
                    expired.add(key)
                else:
                    label = "weekly" if window["window_minutes"] >= 10080 else f"{window['window_minutes'] // 60}h"
                    windows[label] = pace(window["used_percent"], window["resets_at"], window["window_minutes"])
            if reached in expired or (expired and not windows):
                reached = None
            return {"source": fmt(os.path.getmtime(path)), "plan": limits.get("plan_type"),
                    "reached": reached, "windows": windows}
    return None


def claude_limits(account):
    try:
        state = read_claude_limits(account)
        if state and (state.get("reached") or state.get("windows")):
            return state
        return t3_claude_limits(account) or state
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError) as error:
        return {"source": account, "error": type(error).__name__, "windows": {}}


def t3_claude_limits(account):
    marker = f"provider-instance:{account}:"
    paths = sorted(glob.glob(os.path.join(T3_PROVIDER_LOGS, "events.*")), key=os.path.getmtime, reverse=True)
    newest, latest = None, time.time() - T3_MAX_AGE
    for path in paths[:T3_LOG_SCAN]:
        if os.path.getmtime(path) <= latest:
            break
        for line in reversed(tail_lines(path)):
            if '"rate_limit_info"' not in line or marker not in line:
                continue
            try:
                info = json.loads(line[line.index("{"):])["event"]["payload"]["rate_limit_info"]
                seen = datetime.fromisoformat(line[1:line.index("]")].replace("Z", "+00:00")).timestamp()
            except (ValueError, KeyError, TypeError):
                continue
            if seen <= latest:
                break
            spans = {"five_hour": ("5h", 300), "seven_day": ("weekly", 10080)}
            windows = {label: pace(100.0 * float(w["utilization"]), float(w["resetsAt"]), minutes)
                       for key, (label, minutes) in spans.items()
                       if (w := info.get("unifiedWindows", {}).get(key)) and float(w.get("resetsAt") or 0) > time.time()}
            rejected = info.get("status") == "rejected" and float(info.get("resetsAt") or "inf") > time.time()
            latest = seen
            newest = {"source": f"{fmt(seen)} (T3 log)", "reached": rejected,
                      "overage": info.get("overageStatus"), "windows": windows}
            break
    return newest


def read_claude_limits(account):
    path = os.path.join(STATE_DIR, account + ".json")
    try:
        with open(os.path.join(STATE_DIR, account + ".stop"), encoding="utf-8") as handle:
            until = float(handle.read())
        if until > time.time():
            return {"source": "provider limit", "reached": True, "resets": fmt(until), "windows": {}}
    except FileNotFoundError:
        pass
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        snap = json.load(handle)
    if time.time() - snap["ts"] > CLAUDE_MAX_AGE:
        return {"source": f"{fmt(snap['ts'])} (stale, ignored)", "windows": {}}
    spans = {"five_hour": ("5h", 300), "seven_day": ("weekly", 10080)}
    windows = {}
    for key, (label, minutes) in spans.items():
        window = snap.get("rate_limits", {}).get(key)
        if window and float(window.get("resets_at") or 0) > time.time():
            windows[label] = pace(float(window["used_percentage"]), float(window["resets_at"]), minutes)
    return {"source": fmt(snap["ts"]), "windows": windows}


def claude_tokens(projects, cache_path):
    cache = {}
    if os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as handle:
            cache = json.load(handle)
    week_ago = time.time() - 7 * 86400
    fresh = {}
    for path in glob.glob(os.path.join(projects, "*", "*.jsonl")):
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
    save(cache_path, fresh)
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


def parse_agy_groups(groups, ts):
    spans = {"5h": ("5h", 300), "weekly": ("weekly", 10080)}
    pools = {}
    for group in groups or []:
        if not isinstance(group, dict):
            continue
        gname = str(group.get("name") or "").strip()
        windows = {}
        for bucket in group.get("buckets") or []:
            if not isinstance(bucket, dict):
                continue
            spec = spans.get(str(bucket.get("window") or "").strip().lower())
            if not spec:
                continue
            raw_reset = str(bucket.get("reset_time") or "").strip()
            try:
                reset_epoch = datetime.fromisoformat(raw_reset.replace("Z", "+00:00")).timestamp()
                used = round(max(0.0, min(100.0, (1.0 - float(bucket["remaining_fraction"])) * 100.0)), 1)
            except (ValueError, KeyError, TypeError):
                continue
            if reset_epoch > time.time():
                windows[spec[0]] = pace(used, reset_epoch, spec[1])
        if gname and windows:
            pools[gname] = windows
    primary = pools.get("Gemini Models") or next(iter(pools.values()), {})
    return {"source": fmt(ts), "windows": primary, "pools": pools}


def query_agy_groups():
    agy = shutil.which("agy")
    if not agy:
        return None
    cli_dir = os.path.expanduser("~/.gemini/antigravity-cli")
    token = next((os.path.join(cli_dir, n) for n in AGY_TOKENS if os.path.isfile(os.path.join(cli_dir, n))), None)
    with tempfile.TemporaryDirectory(prefix="agy_usage_") as td:
        iso_home = os.path.join(td, "home")
        iso_cli = os.path.join(iso_home, ".gemini", "antigravity-cli")
        os.makedirs(iso_cli, exist_ok=True)
        if token:
            os.symlink(token, os.path.join(iso_cli, os.path.basename(token)))
        keychains = os.path.expanduser("~/Library/Keychains")
        if os.path.isdir(keychains):
            os.makedirs(os.path.join(iso_home, "Library"), exist_ok=True)
            os.symlink(keychains, os.path.join(iso_home, "Library", "Keychains"), target_is_directory=True)
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ANTIGRAVITY_", "AGY_", "GEMINI_HOME", "SSH_CONNECTION", "SSH_CLIENT", "SSH_TTY"))}
        env.update({"HOME": iso_home, "DO_NOT_TRACK": "1", "AGY_CLI_DISABLE_AUTO_UPDATE": "true"})
        res = subprocess.run([agy, "-p", "/usage", "--output-format", "json"], cwd=td, env=env,
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=8)
        if res.returncode != 0:
            return None
        data = json.loads(res.stdout)
        return ((data.get("command") or {}).get("data") or {}).get("groups")


def antigravity_limits(route_only=False):
    max_age = AGY_MAX_AGE if route_only else AGY_REFRESH_AGE
    snap = None
    try:
        with open(AGY_CACHE, encoding="utf-8") as handle:
            snap = json.load(handle)
        if time.time() - float(snap.get("ts", 0)) <= max_age:
            return parse_agy_groups(snap.get("groups"), float(snap["ts"]))
    except (OSError, ValueError, TypeError):
        snap = None
    if route_only:
        return {"source": f"{fmt(float(snap['ts']))} (stale, ignored)", "windows": {}} if snap and snap.get("ts") else None
    try:
        groups = query_agy_groups()
        if groups:
            now = time.time()
            os.makedirs(STATE_DIR, exist_ok=True)
            save(AGY_CACHE, {"ts": now, "groups": groups})
            return parse_agy_groups(groups, now)
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        pass
    return {"source": f"{fmt(float(snap['ts']))} (stale, ignored)", "windows": {}} if snap and snap.get("ts") else None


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


def verdict(state):
    if not state:
        return "UNKNOWN"
    return "STOP" if state.get("reached") else worst(state["windows"])


def target(provider, model, effort="medium"):
    key = {"codex": "reasoningEffort", "antigravity": "thought_level"}.get(provider, "effort")
    return {"providerInstanceId": provider, "model": model, "options": {key: effort}}


def overshoot(state):
    return max((w["used"] - w["elapsed"] for w in (state or {}).get("windows", {}).values()), default=0.0)


def managed_account():
    try:
        with open(ACCOUNTS, encoding="utf-8") as handle:
            return json.load(handle).get("managed")
    except FileNotFoundError:
        return None


def drain(accounts):
    try:
        with open(DRAIN, encoding="utf-8") as handle:
            order = json.load(handle)
        return order if order["account"] in accounts and order["until"] > time.time() else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def spendable(state):
    if not state or state.get("reached") or not state.get("windows"):
        return False
    ceiling = 95.0 if state.get("overage") == "allowed" else 100.0
    return all(w["used"] < ceiling for w in state["windows"].values())


def drain_route(verdicts, order, accounts, managed, *, maintenance=False):
    for account in sorted(accounts, key=lambda a: a != order["account"]):
        if verdicts[account] != "STOP" and not (maintenance and account == managed):
            flagship, mid, _ = (target(account, model, "high") for model in TIERS["claude"])
            return {"flagship": flagship, "main": mid, "side": mid, "small": mid}
    return None


def route(verdicts, overshoots, managed, *, maintenance=False):
    rank = {"OK": 0, "UNKNOWN": 1, "AHEAD": 2, "STOP": 3}
    if managed and not maintenance and verdicts[managed] != "STOP":
        account = managed
    else:
        others = [a for a in (PERSONAL, "codex") if verdicts[a] != "STOP"]
        account = min(others, key=lambda a: (rank[verdicts[a]], overshoots[a])) if others else "antigravity"
    family = "claude" if account in (managed, PERSONAL) else account
    effort = "high" if overshoots.get(account, 0.0) < 0 else "medium"
    flagship, mid, low = (target(account, model, effort) for model in TIERS[family])
    return {"flagship": flagship, "main": mid, "side": low, "small": low}


def save(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=STATE_DIR, delete=False) as handle:
        json.dump(data, handle)
    os.replace(handle.name, path)


def show_windows(name, state):
    if state and state.get("error"):
        print(f"{name}: invalid quota data ({state['error']}) -> UNKNOWN")
        return
    if state and state.get("reached"):
        print(f"{name}: STOP until {state.get('resets', 'provider reset')}")
        return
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
    parser.add_argument("--route-only", action="store_true")
    parser.add_argument("--maintenance", action="store_true")
    args = parser.parse_args()
    managed = managed_account()
    accounts = [account for account in (managed, PERSONAL) if account]
    states = {"codex": codex(), PERSONAL: claude_limits(PERSONAL), "antigravity": antigravity_limits(route_only=args.route_only)}
    if managed:
        states[managed] = claude_limits(managed)
    tokens = {} if args.route_only else {name: claude_tokens(*paths) for name, paths in CLAUDE_ACCOUNTS.items()
                                         if managed or name == "default"}
    colab_state = None if args.no_colab or args.route_only else colab()
    verdicts = {name: verdict(state) for name, state in states.items()}
    for account in accounts:
        if verdicts[account] == "OK" and "weekly" not in states[account]["windows"]:
            verdicts[account] = "UNKNOWN"
    overshoots = {name: overshoot(state) for name, state in states.items()}
    order = drain(accounts)
    if order:
        for account in accounts:
            if verdicts[account] == "STOP" and spendable(states[account]):
                verdicts[account] = "OK"
    targets = (order and drain_route(verdicts, order, accounts, managed, maintenance=args.maintenance)) or route(
        verdicts, overshoots, managed, maintenance=args.maintenance)
    routing = "; ".join(f"{role} {t['model']} {next(iter(t['options'].values()))} @{t['providerInstanceId']}"
                        for role, t in targets.items())
    result = {"checked": datetime.now(JST).strftime("%Y-%m-%d %H:%M JST"), "codex": states["codex"],
              "claude": states[PERSONAL], "work": states.get(managed), "antigravity": states["antigravity"],
              "claude_tokens": tokens, "colab": colab_state, "verdicts": verdicts,
              "targets": targets, "routing": routing, "maintenance": args.maintenance, "drain": order}
    os.makedirs(STATE_DIR, exist_ok=True)
    save(os.path.join(STATE_DIR, "route.json") if args.route_only else STATE, result)
    if args.json:
        print(json.dumps(result, indent=1))
        return
    for name, state in states.items():
        show_windows(name, state)
    for name, state in states.items():
        if name in accounts and state and state.get("overage") == "allowed":
            print(f"{name}: overage billing allowed past 100%")
    for account, totals in tokens.items():
        for label, t in totals.items():
            print(f"claude {account} tokens {label}: {t['billed_tokens']:,} non-cache-read, {t['cache_read_tokens']:,} cache-read")
    if colab_state:
        if "error" in colab_state:
            print(f"colab: {colab_state['error']}")
        else:
            print(f"colab: {colab_state['balance_cu']:.2f} CU, {colab_state['rate_cu_per_hr']:.2f} CU/hr, {colab_state['active']} active -> {colab_state['verdict']}")
    if order:
        print(f"drain: {order['account']} until {fmt(order['until'])}. User order: until then the routing line below replaces "
              "any default child model or effort in a task prompt. For a job the managed account cannot run (see this "
              "machine's rules), rerun with --maintenance and use that line.")
    print(f"routing: {routing}")


if __name__ == "__main__":
    main()
