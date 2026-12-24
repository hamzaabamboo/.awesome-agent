#!/usr/bin/env python3
"""Shared hook gates for Claude Code, Codex (`prompt|pretool|posttool|stop`) and Antigravity (`agy`).

prompt    inject the hard look-it-up rule on every user prompt, plus every installed skill the user names
          ($name or /name), recorded for the stop gate
pretool   remind once per
          mid-turn message (Claude queued_command) to reply first; load skills it names
posttool  tell the agent to split a code file an edit grew past MAX_LINES
stop      refuse to end a turn whose final message does not report each named skill, and refuse once to end
          a question turn that ran no web lookup and cites no Sources line
agy       Antigravity hooks.json adapter: PreInvocation injects skills and split notices, PostToolUse tracks
          file growth, Stop continues the loop while a named skill is unreported
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
SKILL_ROOTS = [HOME / ".claude/skills", HOME / ".agents/skills", HOME / ".codex/skills"]
STATE_DIR = Path(os.environ.get("AGENT_GATES_STATE", HOME / ".local/state/agent-gates"))
TAIL_BYTES = 4 * 1024 * 1024
INJECT_BYTES = 45000
MAX_LINES = 500
CODE_EXT = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".sh", ".bash", ".go", ".rs", ".rb", ".swift",
    ".kt", ".java", ".vue", ".svelte", ".c", ".cc", ".cpp", ".h", ".hpp", ".cs", ".php", ".lua", ".scala",
}
SKIP_PARTS = {"node_modules", "dist", "build", "vendor", ".venv", "venv", "__pycache__", ".next", "generated"}
SKILL_TOKEN = re.compile(r"(?:^|[\s(\[{\"'])[$/]([a-z][a-z0-9:_-]{1,63})(?=$|[\s)\]}\"'`.,;:!?])", re.MULTILINE)
EXPANDED = re.compile(r"<command-name>/([a-z0-9:_-]+)</command-name>")
NOT_USER = re.compile(
    r"\s*(?:Delegated task (?:node:|\"[^\n]{1,300}\" \[\w+\])|<task-notification|<cross-session-message\b|"
    r"\[T3 Code: [^\]\n]*not the user)"
)
HANDOFF_ITEM = re.compile(r"^\[Historical (\w+);[^\n]*\]\n", re.M)
HANDOFF_RUN = re.compile(r"\brun=run:\S*?:ordinal:(\d+)")
NOT_USER_ITEM = re.compile(r"^\[T3 Code: [^\]]*not the user")
USAGE_SCRIPT = HOME / ".agents/skills/agent-usage/scripts/agent_usage.py"
ACCOUNTS = HOME / ".config/agent-usage/accounts.json"

RESEARCH_RULE = (
    "Look facts up in the user's references, the project's docs and data, and the live web instead of memory; "
    "label anything unsourced as unknown. Read supplied files in full and other sources only where needed, retry a failed search another way, and "
    "stop when each part of the question has a good source."
)
QUESTION = re.compile(r"\?|^\s*(?:why|what|how|is|are|does|do|did|can|could|should|which|where|when|who)\b", re.I)
BRIEF_CHARS = 1200
SOURCES_LINE = re.compile(r"^\W*sources?\W*:", re.I | re.M)
WEB_TOOLS = {"WebSearch", "WebFetch", "web_search", "web_fetch"}
WEB_COMMAND = re.compile(r"\bagent-browser\b|\bcurl\b[^\n]*https?://")
RESEARCH_BLOCK = (
    "HARD RULE: look it up. This turn answers a question without any web lookup and without a Sources line. "
    "Research the subject now (WebSearch, WebFetch or the browser), or, when the answer rests only on local state, "
    "add a Sources: line naming the exact files, logs or tool results it rests on. Do not answer from memory."
)
DIRECT_REPLY = "send_to_user"
PATCH_PATH = re.compile(r"^\*\*\* (?:Add|Update) File: (.+)$", re.MULTILINE)


def skill_file(name):
    for root in SKILL_ROOTS:
        path = root / name / "SKILL.md"
        if path.is_file():
            return path
    return None


def named_skills(text):
    if not isinstance(text, str):
        return []
    found = []
    for name in SKILL_TOKEN.findall(text):
        if name not in found and skill_file(name):
            found.append(name)
    return found


def load_state(session):
    try:
        return json.loads((STATE_DIR / f"{session}.json").read_text())
    except (OSError, ValueError):
        return {}


def save_state(session, state):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    (STATE_DIR / f"{session}.json").write_text(json.dumps(state))


def skill_context(names):
    parts, size = [], 0
    for name in names:
        path = skill_file(name)
        body = path.read_text(errors="replace")
        if size + len(body) > INJECT_BYTES:
            parts.append(f"## Skill `{name}`\nRead {path} completely now; it was too large to inline.")
            continue
        size += len(body)
        parts.append(f"## Skill `{name}` (base directory: {path.parent})\n\n{body}")
    header = (
        "The user named these skills: " + ", ".join(names) + ". Each is a mandatory request. Execute every "
        "required step of each skill's procedure now, before other work. Your final message must report each "
        "skill by name with the steps executed and any unmet gate."
    )
    return header + "\n\n" + "\n\n".join(parts)


def emit(obj):
    print(json.dumps(obj))


def retain_skills(state, names):
    state["turn_skills"] = list(dict.fromkeys(state.get("turn_skills", []) + names))


def user_words(text):
    items = list(HANDOFF_ITEM.finditer(text))
    if not items:
        return text
    kept, run = {}, None
    for item, following in zip(items, items[1:] + [None]):
        started = HANDOFF_RUN.search(item.group(0))
        run = started.group(1) if started else run
        body = text[item.end():following.start() if following else len(text)]
        if item.group(1) != "user":
            body = body.partition("\nUser message:\n")[2]
        if body and not NOT_USER_ITEM.match(body):
            kept.setdefault(run, []).append(body)
    return "\n".join([text[:items[0].start()]] + kept.get(run, []))


def asks_question(text):
    text = text or ""
    if len(text) > BRIEF_CHARS:
        lines = [line for line in text.splitlines() if line.strip()]
        text = "\n".join([lines[0], lines[-1]]) if lines else ""
    return bool(QUESTION.search(text))


def needs_maintenance(text):
    try:
        pattern = json.loads(ACCOUNTS.read_text()).get("maintenance")
        return bool(pattern and re.search(pattern, text or "", re.I))
    except (OSError, ValueError, AttributeError, TypeError, re.error):
        return False


def on_prompt(payload, state):
    text = payload.get("prompt")
    if isinstance(text, str) and NOT_USER.match(text):
        return
    text = user_words(text) if isinstance(text, str) else text
    expanded = set(EXPANDED.findall(text or ""))
    leading = re.match(r"\s*/([a-z0-9:_-]+)", text or "")
    if leading:
        expanded.add(leading.group(1))
    names = list(dict.fromkeys(named_skills(text) + sorted(name for name in expanded if skill_file(name))))
    retain_skills(state, names)
    state["turn_question"] = state.get("turn_question", False) or asks_question(text)
    pending = [name for name in names if name not in expanded]
    usage = current_route(maintenance=needs_maintenance(text))
    route = usage["routing"] if usage else "Use personal defaults."
    state["routing_error"] = usage.get("error") if usage else None
    notice = f"Model selection only. Keep work and parallelism unchanged. {route}"
    context = notice + "\n" + RESEARCH_RULE + ("\n\n" + skill_context(pending) if pending else "")
    emit({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}})


def tail_records(path, marker):
    with open(path, "rb") as handle:
        handle.seek(0, os.SEEK_END)
        size = handle.tell()
        start = max(0, size - TAIL_BYTES)
        handle.seek(start)
        lines = handle.read().split(b"\n")
    for raw in reversed(lines[1:] if start else lines):
        markers = marker if isinstance(marker, tuple) else (marker,)
        if not any(m in raw for m in markers):
            continue
        try:
            record = json.loads(raw)
        except ValueError:
            continue
        if isinstance(record, dict):
            yield record


def answers_user(record):
    content = (record.get("message") or {}).get("content")
    return isinstance(content, list) and any(
        isinstance(b, dict) and (
            b.get("type") == "text" and str(b.get("text", "")).strip()
            or b.get("type") == "tool_use" and str(b.get("name", "")).endswith(DIRECT_REPLY)
        ) for b in content
    )


def unanswered_steers(path):
    for record in tail_records(path, (b"queued_command", b'"assistant"')):
        if record.get("type") == "assistant" and not record.get("isSidechain") and answers_user(record):
            break
        attachment = record.get("attachment")
        if (
            record.get("type") == "attachment"
            and isinstance(attachment, dict)
            and attachment.get("type") == "queued_command"
            and attachment.get("commandMode") == "prompt"
            and not record.get("isSidechain")
        ):
            prompt = attachment.get("prompt")
            text = prompt if isinstance(prompt, str) else json.dumps(prompt)
            if NOT_USER.match(text):
                continue
            yield record.get("uuid") or attachment.get("source_uuid") or text, text


def current_route(*, maintenance=False):
    try:
        command = [sys.executable, str(USAGE_SCRIPT), "--route-only", "--json"]
        if maintenance:
            command.append("--maintenance")
        check = subprocess.run(command,
                               capture_output=True, timeout=8, check=True)
        result = json.loads(check.stdout)
        if not isinstance(result, dict) or not isinstance(result.get("routing"), str) or not all(
            isinstance(result.get(key), dict) and result[key] for key in ("targets", "verdicts")
        ):
            raise ValueError("Invalid routing response")
        return result
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        failure = type(error).__name__
        return {"error": failure, "targets": {}, "verdicts": {}, "routing": (
            f"Routing check failed ({failure}). Preserve the current model and continue the task. "
            "Inspect the checker failure and report it to the user with the next recovery action. "
            "Quota routing is unresolved until the checker succeeds."
        )}


def on_pretool(payload, state):
    path = payload.get("transcript_path")
    if not isinstance(path, str) or not os.path.isfile(path):
        return
    reminded = state.get("reminded", [])
    steers = list(unanswered_steers(path))
    pending = [(key, text) for key, text in steers if key not in reminded]
    if not pending:
        return
    state["reminded"] = [key for key, _ in steers]
    pending.reverse()
    names = list(dict.fromkeys(name for _, text in pending for name in named_skills(text)))
    if names:
        retain_skills(state, names)
    if str(payload.get("tool_name") or "").endswith(DIRECT_REPLY):
        if names:
            emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": skill_context(names)}})
        return
    reason = (
        "The user sent a message mid-turn. Answer it now, in order, before any other tool call: start with "
        "'YES CHEF', then what it changes and what you do next. Use the send_to_user tool when you have it, because "
        "text before a tool call can reach the user only as a rewritten summary; otherwise write visible text. "
        "Record any corrected requirement. Then retry the tool; this reminder fires once per message."
    )
    if names:
        reason += "\n\n" + skill_context(names)
    emit({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": reason}})


def edited_paths(payload):
    tool_input = payload.get("tool_input")
    paths = []
    if isinstance(tool_input, dict):
        for key in ("file_path", "path", "notebook_path"):
            if isinstance(tool_input.get(key), str):
                paths.append(tool_input[key])
        blob = json.dumps(tool_input)
    else:
        blob = str(tool_input or "")
    paths += [p.strip() for p in PATCH_PATH.findall(blob.replace("\\n", "\n"))]
    cwd = payload.get("cwd") or os.getcwd()
    return [Path(cwd, p) for p in dict.fromkeys(paths)]


def oversized_files(paths, state):
    sizes = state.setdefault("lines", {})
    oversized = []
    for path in paths:
        if path.suffix not in CODE_EXT or SKIP_PARTS & set(path.parts) or ".min." in path.name:
            continue
        try:
            count = sum(1 for _ in path.open(errors="replace"))
        except OSError:
            continue
        before = sizes.get(str(path))
        sizes[str(path)] = count
        if count > MAX_LINES and (before is None or count > before):
            oversized.append(f"{path} ({count} lines)")
    return oversized


def split_message(oversized):
    return (
        f"Code file over {MAX_LINES} lines and growing: " + ", ".join(oversized) + ". Before adding more, split it "
        "by responsibility into cohesive modules with explicit imports, remove duplication, keep behavior "
        "identical, and run the project's existing checks. Code that is reused, re-run or committed is "
        "production code: structure it properly, cache expensive repeated work, follow the language's best practices."
    )


def unreported_message(missing):
    return (
        "The user named these skills this turn and your final message lacks individual results for " + ", ".join(missing)
        + ". Execute each one's remaining required steps now, then rewrite the final message reporting each "
        "skill on its own line with the steps executed and any unmet gate. Check the requested outcome "
        "in the affected artifact. A setting or task-record change alone cannot prove behavior."
    )


def on_posttool(payload, state):
    oversized = oversized_files(edited_paths(payload), state)
    if oversized:
        emit({"decision": "block", "reason": split_message(oversized)})


def last_assistant_text(path):
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    for record in tail_records(path, b'"assistant"'):
        content = (record.get("message") or {}).get("content")
        if record.get("type") == "assistant" and isinstance(content, list):
            text = "\n".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")
            if text.strip():
                return text
    return None


def missing_reports(names, message):
    missing = []
    for name in names:
        token = rf"(?<![\w:-]){re.escape(name)}(?![\w-]|:[\w-])"
        reports = [line for line in (message or "").splitlines() if re.search(token, line)]
        if not any(individual_result(line, names) for line in reports):
            missing.append(name)
    return missing


def individual_result(line, names):
    if re.search(r"\b(skipped|omitted)\b", line, re.I):
        return False
    matched = 0
    for name in sorted(names, key=len, reverse=True):
        line, count = re.subn(rf"(?<![\w:-]){re.escape(name)}(?![\w-]|:[\w-])", " ", line)
        matched += bool(count)
    if matched != 1:
        return False
    words = re.findall(r"\w+", line.lower())
    return any(word not in {"and", "done", "executed", "applied", "completed", "loaded", "ran",
                            "verified", "passed", "skipped", "omitted", "used"} for word in words)


CODEX_WEB = {"web_search_call", "web_search_end"}


def codex_kind(record):
    payload = record.get("payload")
    return (record.get("type"), payload.get("type")) if isinstance(payload, dict) else (record.get("type"), None)


def is_turn_start(record):
    if codex_kind(record) == ("event_msg", "user_message"):
        return True
    if record.get("type") != "user" or record.get("isSidechain") or record.get("isMeta"):
        return False
    content = (record.get("message") or {}).get("content")
    if isinstance(content, str):
        return not content.startswith("Stop hook feedback")
    return isinstance(content, list) and not any(
        isinstance(b, dict) and b.get("type") == "tool_result" for b in content
    )


def turn_researched(path):
    if not isinstance(path, str) or not os.path.isfile(path):
        return False
    for record in tail_records(path, (b'"tool_use"', b'"user"', b'"user_message"', b"web_search")):
        if is_turn_start(record):
            return False
        if codex_kind(record)[1] in CODEX_WEB:
            return True
        content = (record.get("message") or {}).get("content")
        if record.get("type") != "assistant" or not isinstance(content, list):
            continue
        for block in content:
            if not isinstance(block, dict) or block.get("type") != "tool_use":
                continue
            name = str(block.get("name", ""))
            command = str((block.get("input") or {}).get("command", ""))
            if name in WEB_TOOLS or "preview_" in name or WEB_COMMAND.search(command):
                return True
    return False


def on_stop(payload, state):
    if state.get("routing_error"):
        usage = current_route()
        state["routing_error"] = usage.get("error") if usage else None
    if payload.get("stop_hook_active"):
        state.pop("turn_skills", None)
        state.pop("turn_question", None)
        if state.get("routing_error"):
            emit({"systemMessage": f"Routing check failed ({state['routing_error']}); recovery remains unresolved."})
        return
    names = state.get("turn_skills") or []
    message = payload.get("last_assistant_message")
    if not isinstance(message, str) or not message.strip():
        message = last_assistant_text(payload.get("transcript_path"))
    if not isinstance(message, str):
        return
    reasons = []
    if state.get("routing_error") and not re.search(r"routing check failed", message, re.I):
        reasons.append(
            f"Routing check failed ({state['routing_error']}). Report this unresolved failure and the "
            "recovery action in the final reply. Continue the requested task on the current model."
        )
    missing = missing_reports(names, message) if names else []
    if missing:
        reasons.append(unreported_message(missing))
    else:
        state["turn_skills"] = []
    question = state.pop("turn_question", False)
    if question and not SOURCES_LINE.search(message) and not turn_researched(payload.get("transcript_path")):
        reasons.append(RESEARCH_BLOCK)
    if reasons:
        emit({"decision": "block", "reason": "\n\n".join(reasons)})


def agy_paths(payload):
    args = (payload.get("toolCall") or {}).get("args") or {}
    paths = [
        value.strip().strip('"') for key, value in args.items()
        if isinstance(value, str) and ("File" in key or "Path" in key)
    ]
    cwd = payload.get("cwd") or os.getcwd()
    return [Path(cwd, p) for p in paths if p]


def agy_final_text(path):
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    for record in tail_records(path, b"PLANNER_RESPONSE"):
        if record.get("type") == "PLANNER_RESPONSE" and str(record.get("content", "")).strip():
            return record["content"]
    return None


def on_agy(payload, state):
    event = payload.get("hookEventName")
    if event == "PreInvocation":
        steps = []
        text = payload.get("lastUserInput")
        if isinstance(text, str) and text != state.get("agy_last_input"):
            state["agy_last_input"] = text
            retain_skills(state, named_skills(text))
            steps.append(RESEARCH_RULE)
            if state["turn_skills"]:
                steps.append(skill_context(state["turn_skills"]))
        if state.get("agy_split"):
            steps.append(split_message(state.pop("agy_split")))
        emit({"injectSteps": [{"systemMessage": {"systemMessage": step}} for step in steps]})
    elif event == "PostToolUse":
        oversized = oversized_files(agy_paths(payload), state)
        if oversized:
            state["agy_split"] = list(dict.fromkeys(state.get("agy_split", []) + oversized))
        emit({})
    elif event == "Stop":
        names = state.get("turn_skills") or []
        message = agy_final_text(payload.get("transcriptPath"))
        missing = missing_reports(names, message)
        if missing and not payload.get("continuationActive"):
            emit({"decision": "continue", "reason": unreported_message(missing)})
        else:
            state["turn_skills"] = []
            emit({})
    else:
        emit({})


HANDLERS = {"prompt": on_prompt, "pretool": on_pretool, "posttool": on_posttool, "stop": on_stop, "agy": on_agy}


def main():
    handler = HANDLERS.get(sys.argv[1] if len(sys.argv) > 1 else "")
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        return
    if not handler or not isinstance(payload, dict):
        return
    raw_session = payload.get("session_id") or payload.get("conversationId") or "default"
    session = re.sub(r"[^A-Za-z0-9_-]", "_", str(raw_session))[:128]
    state = load_state(session)
    try:
        handler(payload, state)
    except (OSError, TypeError, AttributeError, ValueError):
        return
    save_state(session, state)


if __name__ == "__main__":
    main()
