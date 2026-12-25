#!/usr/bin/env python3
"""Stop gate: a turn may not end on a self-imposed block, an answerable question, or unverified work.

In the Sep–Nov 2026 log audit, blocked (224), unverified (127) and question or offer (56)
endings were among the most common replies before 1,541 corrections (classes overlap; see
analysis/agent-log-pain-points/report-2026-11.md). Written rules already forbade them. This hook
rechecks ordinary handoffs once. An explicitly unfinished target is checked on subsequent stops.
"""
import json
import re
import sys

ENDING_CHARS = 400
OPENING_CHARS = 200
REFLEXIVE = re.compile(
    r"(?:^|[\n.!?]\s*)(?:you(?:'re| are) (?:absolutely )?right|good catch|got it|understood|i understand"
    r"|(?:my )?apologies|sorry)\b",
    re.IGNORECASE)
QUOTED = re.compile(r"```.*?```|`[^`\n]*`|\"[^\"\n]*\"|“[^”\n]*”|‘[^’\n]*’", re.DOTALL)
NEGATION = re.compile(r"\b(nothing|none|no|not|never|0|zero)\b[^.\n]{0,20}$", re.IGNORECASE)
FOLLOWING_NONE = re.compile(
    r"\s*[:=]?\s*(none|nothing|no\b|n/a|0\b|zero\b|—|-\s*$"
    r"|(?:(?:are|were|is|was|now|all|both)\s+)*(?:finished|done|closed|resolved|fixed|completed?|cleared)\b)",
    re.IGNORECASE)

UNMET_TARGET = re.compile(
    r"\b(?:goal|target|recovery|task|objective)\s+(?:remains?|is|still is)\s+(?:still\s+)?(?:unmet|incomplete|unfinished)\b", re.IGNORECASE)
STOP_REASON = re.compile(
    r"^(?:External blocker|Needs user|User decision|Safe candidates exhausted|User requested stop):\s*\S.+$",
    re.MULTILINE | re.IGNORECASE)
CAPACITY_LIMIT = re.compile(
    r"\b(?:3/3|all \d+ (?:colab )?runtimes?|slots? (?:are )?(?:full|taken|in use)"
    r"|at capacity|colab (?:is )?full|runtime limit)\b",
    re.IGNORECASE)
OPEN_ENTITY = re.compile(
    r"\b(?:sessions?|threads?|prs?|pull requests?|issues?|tabs?|windows?|ports?|tickets?)\s+(?:is|are|remains?|stays?)\s+$",
    re.IGNORECASE)
EXEMPT_WITH_REASON = {
    "asks permission or offers options",
    "declares itself blocked or waiting on the user",
    "hands back open or remaining items instead of finishing them",
}
EXEMPT_WITH_CAPACITY = {
    "asks permission or offers options",
    "declares itself blocked or waiting on the user",
}
SELF_CONTINUE = re.compile(
    r"\b(?:should i|shall i|may i|want me to|do you want me to|would you like(?: me)? to)\s+"
    r"(?:continue|proceed|keep going|finish|push|deploy|commit)\b",
    re.IGNORECASE)
POLICY_STOP = re.compile(
    r"\b(?:org(?:anization)?(?:'s)? policy|managed policy|company policy|work account)\b[^.\n]{0,180}"
    r"\b(?:cannot continue|can't continue|cannot proceed|can't proceed)\b"
    r"|\b(?:cannot|can't) (?:continue|proceed|finish)\b[^.\n]{0,140}"
    r"\b(?:org(?:anization)?(?:'s)? policy|managed policy|company policy)\b"
    r"|\b(?:org(?:anization)?(?:'s)? policy|managed policy|company policy)\b[^.\n]{0,80}"
    r"\bprevents? (?:me|us) from (?:completing|finishing|continuing)\b"
    r"|\b(?:managed|company|organization) policy\b[^.\n]{0,80}"
    r"\bprevents? (?:this|the) task from (?:being completed|being finished|continuing)\b"
    r"|\b(?:managed|company|organization) policy\b[^.\n]{0,120}[.]\s*"
    r"(?:therefore|so|because of (?:that|this))[,]?\s+(?:(?:I|we)\s+)?(?:cannot|can't) (?:continue|proceed|finish)\b",
    re.IGNORECASE)
POLICY_CHECK = (
    "A policy restriction is being used as a task-wide stopping reason. Check the exact operation and "
    "actual denial before claiming it prevents this task. Complete and verify every independently "
    "permitted in-scope action, and do not abandon the task or deny it speculatively. Mentioning another "
    "provider or account is not itself a violation: any independently authorized task may be "
    "dispatched to an eligible child while the parent continues unaffected work, provided its scope is "
    "authorized, the provider is eligible, the result is verified, and no managed policy is modified and "
    "no restricted data is transferred. Determine whether the restriction applies to this provider or to "
    "the task itself; do not turn one provider's limitation into a task-wide ban. Honor actual permission "
    "boundaries and tool denials. If the exact remaining operation is prohibited for every eligible "
    "provider, report "
    "that operation and its denial once, separately from completed work."
)

PATTERNS = [
    ("asks permission or offers options", False, re.compile(
        r"\b(should i|shall i|may i)\b[^\n?]*\?"
        r"|\b(want me to|do you want me to|would you like( me)? to)\b"
        r"|\bwhich (one|option)\b[^\n?]*\?"
        r"|\bsay if you want\b|\bsay so and i(?:'ll| will)\b|\blet me know if you(?:'d| would)? (?:want|like)\b"
        r"|\b(?:the choice is yours|your call|up to you|pick one|you decide)\b"
        r"|\bdecision (?:requested|needed|required)\b|\bawait(?:s|ing)? (?:the |your |a )?(?:pending )?(?:choice|decision)\b"
        r"|\b(?:choice|decision) (?:stays?|remains?|is still|is) pending\b",
        re.IGNORECASE)),
    ("declares itself blocked or waiting on the user", True, re.compile(
        r"(?:^|[\n.!?]\s*)blocked\s*[:\-—]|(?<!was )(?<!were )\bstill blocked\b"
        r"|\b(?:i am|i'm|we are|we're)(?: still)? blocked\b|\bblocked (?:until|on|by) (?:you|your)\b"
        r"|\bwaiting (on|for) you\b|\bonce you\b[^.\n]*\bi(?:'ll| will)\b|\bneeds? your (approval|input|action)\b",
        re.IGNORECASE)),
    ("reports work as unverified", True, re.compile(
        r"\b(?:is|are|remains?|still|left|marked|stays?)\s+(?:unverified|untested)\b"
        r"|(?:^|[\n.!?]\s*|[-•]\s*)(?:unverified|untested)\s*:"
        r"|\b(?:unverified|untested)\s*[.:]?\s*$|\bnot (?:yet )?(?:verified|tested)\s*(?:[.;:!,)]|$)"
        r"|\bno checks (were )?run\b|\bpass with limitation\b",
        re.IGNORECASE)),
    ("leaves the deliverable stale or unrendered", True, re.compile(
        r"\b(?:is|are|remains?|still|stays?)\s+(?:stale|undelivered|unrendered)\b"
        r"|\bwithout (?:those|these|the) (?:fixes|changes|corrections)\b"
        r"|\bstaged (?:but|and) (?:not|un)(?:delivered|rendered|applied)\b",
        re.IGNORECASE)),
]

WHOLE_MESSAGE_PATTERNS = [
    ("hands back open or remaining items instead of finishing them", True, re.compile(
        r"\bopen items?\b|\bremaining (?:items?|work|tasks?|todos?)\b|\bloose ends?\b|\bstill owed\b"
        r"|\bleft open\b|\bstill open\b",
        re.IGNORECASE)),
    ("reports a defect it noticed but did not fix", True, re.compile(
        r"\b(?:saw|noticed|spotted|found|seen)\b[^.\n]{0,100}?\bbut\b[^.\n]{0,40}?"
        r"\b(?:didn't|did not|haven't|have not|not|never)\s+(?:yet\s+)?(?:fix|fixed|change|changed|address|addressed)\b"
        r"|\b(?:didn't|did not|haven't|have not|couldn't|could not)\s+(?:yet\s+)?fix(?:ed)?\b"
        r"|\bnot (?:yet )?fixed\b|\bunfixed\b|\bworth (?:a look|fixing|checking|a fix)\b",
        re.IGNORECASE)),
]

INSTRUCTION = (
    "Your final message {what}. Before ending: do every in-scope action you can perform yourself, "
    "including verification in the real runtime, then rewrite the final message with the results. "
    "Keep a blocker or question only if it truly needs the user (a physical device, a credential not "
    "on disk, a human approval off this machine, or a decision the request, repo and sensible defaults "
    "cannot settle); state it in one line starting 'External blocker:' or 'Needs user:' naming the single "
    "user action. Do not ask permission for something the user already asked for in this session."
)


def last_assistant_text(transcript_path):
    if not isinstance(transcript_path, str) or not transcript_path:
        return ""
    text = ""
    try:
        with open(transcript_path, encoding="utf-8") as handle:
            for line in handle:
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(record, dict) or record.get("type") != "assistant":
                    continue
                content = (record.get("message") or {}).get("content") or []
                if not isinstance(content, list):
                    continue
                parts = [
                    block.get("text", "")
                    for block in content
                    if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
                ]
                if any(part.strip() for part in parts):
                    text = "\n".join(parts)
    except (OSError, TypeError, ValueError, AttributeError):
        return ""
    return text


def matches(pattern, text, negatable):
    for match in pattern.finditer(text):
        start = match.start()
        while start < match.end() and not text[start].isalnum():
            start += 1
        sentence = re.split(r"[.!?\n]", text[:start])[-1]
        if match.group(0).lower() == "still open" and OPEN_ENTITY.search(sentence):
            continue
        if not negatable or not (NEGATION.search(sentence) or FOLLOWING_NONE.match(text, match.end())):
            return True
    return False


def main():
    try:
        payload = json.load(sys.stdin)
    except ValueError:
        sys.exit(0)
    if not isinstance(payload, dict):
        sys.exit(0)
    message = payload.get("last_assistant_message")
    if not isinstance(message, str) or not message.strip():
        message = last_assistant_text(payload.get("transcript_path"))
    plain = re.sub(r"[*_]+", "", QUOTED.sub(" ", message)).replace("\u2019", "'").replace("\u2018", "'")
    if UNMET_TARGET.search(plain) and not STOP_REASON.search(plain):
        emit_reason = (
            "The target is still open. Take the next authorized action and verify the result. "
            "If the user stopped work, a required external action prevents progress, or all safe candidates "
            "are exhausted, give the actual evidence on a line beginning 'User requested stop:', "
            "'External blocker:', or 'Safe candidates exhausted:'. Respect all existing scope limits."
        )
        print(json.dumps({"decision": "block", "reason": emit_reason}))
        return
    if payload.get("stop_hook_active"):
        return
    if POLICY_STOP.search(plain):
        print(json.dumps({"decision": "block", "reason": POLICY_CHECK}))
        return
    has_stop_reason = bool(STOP_REASON.search(plain))
    has_capacity = bool(CAPACITY_LIMIT.search(plain))
    asks_continue = bool(SELF_CONTINUE.search(plain[-ENDING_CHARS:]))
    hits = [label for label, negatable, pattern in PATTERNS if matches(pattern, plain[-ENDING_CHARS:], negatable)]
    hits += [label for label, negatable, pattern in WHOLE_MESSAGE_PATTERNS if matches(pattern, plain, negatable)]
    if has_stop_reason:
        exempt = EXEMPT_WITH_REASON - ({"asks permission or offers options"} if asks_continue else set())
        hits = [h for h in hits if h not in exempt]
    elif has_capacity:
        exempt = EXEMPT_WITH_CAPACITY - ({"asks permission or offers options"} if asks_continue else set())
        hits = [h for h in hits if h not in exempt]
    if REFLEXIVE.search(plain[:OPENING_CHARS]):
        hits.append("opens with reflexive agreement instead of the concrete mistake and fix")
    if not hits:
        sys.exit(0)
    print(json.dumps({"decision": "block", "reason": INSTRUCTION.format(what=" and ".join(hits))}))


if __name__ == "__main__":
    main()
