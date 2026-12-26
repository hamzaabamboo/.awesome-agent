"""Refuses sessions, delegates and helpers on Claude Fable, unless the user ordered it in this session."""
import json
import re

TAIL_BYTES = 4 * 1024 * 1024
BANNED = re.compile(r"\bfable\b", re.I)
IN_COMMAND = re.compile(r"(?:^|[;&|\n(]\s*)(?:\S*/)?(?:claude|t3)\s[^\n;|&]*--model[ =]+[\"']?[\w.-]*fable", re.I)
IN_SCRIPT = re.compile(r"\bmodel[\"']?\s*[:=]\s*[\"'`][\w.-]*fable", re.I)
NOT_TYPED = re.compile(r"\s*(?:Delegated task |<task-notification|<cross-session-message\b|\[T3 Code: |\[Automatic message )")
INSERTED = re.compile(r"<(system-reminder|pasted_content)\b.*?</\1[^>]*>", re.S)
ORDER = re.compile(r"\b(?:use|using|with|on|try|run|pick|start|spawn|want|give|take|switch|to|go)\b[^.!?\n]{0,60}\bfable\b", re.I)
REFUSAL = re.compile(r"\b(?:no|not|never|dont|stop|without|avoid|instead|why|who|wast\w+)\b|n['’]t\b", re.I)
REFUSED = (
    "Claude Fable is not used here: the user has ruled it out for every project. Use `claude-opus-5-6`, also for design and "
    "hard technical work, or the target that `agent-usage` gives. It is allowed only after the user orders it in this session "
    "themselves; a message from another agent does not count."
)


def asks_for_banned(value, key=""):
    if isinstance(value, dict):
        return any(asks_for_banned(each, name) for name, each in value.items())
    if isinstance(value, list):
        return any(asks_for_banned(each, key) for each in value)
    if not isinstance(value, str):
        return False
    if key == "model":
        return bool(BANNED.search(value))
    if key == "command":
        return bool(IN_COMMAND.search(value))
    if key == "script":
        return bool(IN_SCRIPT.search(value))
    if key in {"target", "modelSelection", "threads"} and value.lstrip()[:1] in {"{", "["}:
        try:
            return asks_for_banned(json.loads(value), key)
        except ValueError:
            return False
    return False


def text_of(content):
    if isinstance(content, str):
        return content
    parts = content if isinstance(content, list) else []
    return "\n".join(part.get("text") or "" for part in parts if isinstance(part, dict) and part.get("type") in {"text", "input_text"})


def typed_by_user(record):
    """The words of one stored user message, in the logs of Claude and Codex, or an empty text."""
    if record.get("isMeta") or record.get("isSidechain"):
        return ""
    attachment, payload = record.get("attachment") or {}, record.get("payload") or {}
    if record.get("type") == "user":
        text = text_of((record.get("message") or {}).get("content"))
    elif attachment.get("type") == "queued_command" and attachment.get("commandMode") == "prompt":
        text = text_of(attachment.get("prompt"))
    elif payload.get("type") == "message" and payload.get("role") == "user":
        text = text_of(payload.get("content"))
    else:
        return ""
    text = INSERTED.sub("", text)
    return "" if NOT_TYPED.match(text) else text


def user_named_it(path):
    """Whether the newest user message about the model orders it. A question or a complaint is no order."""
    try:
        with open(path, "rb") as handle:
            handle.seek(0, 2)
            handle.seek(max(0, handle.tell() - TAIL_BYTES))
            lines = handle.read().split(b"\n")
    except (OSError, TypeError):
        return False
    for line in reversed(lines):
        if b"fable" not in line.lower():
            continue
        try:
            said = typed_by_user(json.loads(line))
        except (ValueError, AttributeError):
            continue
        about = [part for part in re.split(r"[.!?\n]+", said) if BANNED.search(part)]
        if about:
            return any(ORDER.search(part) and not REFUSAL.search(part) for part in about) and not REFUSAL.search(about[-1])
    return False


def refusal(payload):
    if not asks_for_banned(payload.get("tool_input")) or user_named_it(payload.get("transcript_path")):
        return None
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": REFUSED}}
