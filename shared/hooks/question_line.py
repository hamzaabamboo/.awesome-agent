"""Reads what a message asks the user, and tells whether that can be answered without the rest of the message.

The user gets the text under "Needs user:" or "External blocker:" alone: on Discord, in the list at noon and on
the home page of T3. services/needs-you sends it; agent_gates.py checks it before a turn ends.
"""
import re

MARK = re.compile(r"^[\s>#*_+-]*(?:\d+[.)]\s*)?[*_]*(?:needs user|external blocker)\b[*_]*\s*(?:[:,.–—-]|$)[*_\s]*", re.I)
NOTHING = re.compile(r"(?:(?:nothing|none|n/a)\b.{0,30}|no(?: action| decision)?(?: needed)?\W*)$"
                     r"|nothing(?: (?:yet|new|now|right now|for now|from you|at the moment))*\s*[.;(–—]", re.I)
ITEM = re.compile(r"(\s*)(?:[-*+]|\d+[.)])\s")

QUOTED = re.compile(r"```.*?```|`[^`\n]*`|\"[^\"\n]*\"|“[^”\n]*”", re.S)
ELSEWHERE = re.compile(
    r"\b(?:above|below)\b(?!\s*:|\s+(?:the|an?|your|my|it|\d))"
    r"|\b(?:my|the|this|that) (?:last|previous|latest|earlier) (?:report|message|answer|reply|list|note)\b"
    r"|\b(?:sent|said|asked|listed|gave|described|reported|showed|shown)\b[^.\n]{0,20}\bearlier\b"
    r"|\b(?:these|those) (?:two|three|four|five|six|\d+)\b(?! \w)|\bwith (?:this|that|the) result\b|\bthe (?:ones|numbers)\b|\bas (?:listed|described|explained)\b", re.I)
OTHER_SESSION = re.compile(r"\b(?:to|tell|answer|in|for|with) (?:the )?\[?(?:[Rr]eceptionist|[A-Z][\w-]*(?: \w+)? guy)\b")
CODE = re.compile(r"[\"“`]\s*(?:[A-Z]?\d+|[A-Z])\s+(?:yes|no|go|ok)\s*[\"”`]", re.I)
COUNTED = re.compile(r"\b(?:steps?|items?|numbers?|points?)\s+\d+\b", re.I)
LISTED = re.compile(r"^\s*(?:[-*+]\s+)?[*_]*\d+[*_]*[.)]\s", re.M)
CHOICE = re.compile(r"\b(?:\d(?:, \d)*,? or \d|[A-D](?:, [A-D])*,? or [A-D])\b(?![.:]\d| \w+s\b)")
MEANING = re.compile(r"(?:^|[\s(*“\"])(?:[A-D]|\d)[*_]*(?:[:=·]|\s[–—·=]|,?\s+(?:an?|the|to|for|puts?|is)\b|\s\()", re.M)
WORD = re.compile(r"[^\W\d_]{2,}")
FEWEST_WORDS = 6

REWRITE = (
    "The user gets your `Needs user:` line alone, on Discord and on the home page, without the rest of your message, and could not "
    "answer it: it {why}. Rewrite the line so that somebody who has read nothing else can answer: what it is about and why now, "
    "every choice in words with your recommendation, or for an action the exact place, file and step. Two or three short sentences, "
    "or a line ending with a colon and a list. If another session already waits for the same answer, or nothing waits for the user, "
    "write `Needs user: nothing`."
)

LEFT_OPEN = (
    "Your question to the user is still open: \"{question}\" The user sees only what your latest reply asks, so it is gone when this "
    "reply does not repeat it. End with `Needs user:` and the whole question if you still need the answer, or with "
    "`Needs user: nothing` if it is settled or your work has moved on."
)


def blocks(lines):
    """Paragraphs and code fences of a message, each as its list of lines."""
    found, fenced = [[]], False
    for line in lines:
        fence = line.lstrip().startswith("```")
        if fenced or fence:
            if fence and not fenced:
                found.append([])
            found[-1].append(line)
            if fence and fenced:
                found.append([])
            fenced = fenced != fence
        elif not line.strip():
            found.append([])
        else:
            if MARK.match(line) and found[-1]:
                found.append([])
            found[-1].append(line)
    return [block for block in found if block]


def own_lines(block):
    """The lines that belong to a marked line; in a list, the next item is another matter."""
    item = ITEM.match(block[0])
    for number, line in enumerate(block[1:], 1):
        after = item and ITEM.match(line)
        if after and len(after[1]) <= len(item[1]):
            return block[:number]
    return block


def question_in(text):
    """What a message asks under its "Needs user:" or "External blocker:" lines, "" when they take it back, None without such a line."""
    parts, marked, rest = [], False, blocks(text.split("\n"))
    while rest:
        block = own_lines(rest.pop(0))
        if not MARK.match(block[0]):
            continue
        marked = True
        asked = ["\n".join([MARK.sub("", block[0], count=1), *block[1:]]).strip()]
        while rest and not MARK.match(rest[0][0]) and (
                not asked[-1] or asked[-1].endswith(":") or ITEM.match(asked[-1]) and ITEM.match(rest[0][0])):
            asked.append("\n".join(rest.pop(0)).strip())
        whole = "\n".join(filter(None, asked))
        if whole.count("**") % 2:
            whole = "".join(whole.rsplit("**", 1))
        if whole and not NOTHING.match(whole):
            parts.append(whole)
    return "\n\n".join(parts) if marked else None


def unclear(question):
    """Why somebody who sees only this question cannot answer it, or None when nothing speaks against it."""
    plain = QUOTED.sub(" ", question)
    reasons = []
    if ELSEWHERE.search(plain):
        reasons.append("points to something that stands elsewhere")
    if OTHER_SESSION.search(plain):
        reasons.append("wants the answer in another session, which asks for it itself")
    if (CODE.search(question) or COUNTED.search(plain) and not LISTED.search(question)
            or CHOICE.search(plain) and len(MEANING.findall(question)) < 2):
        reasons.append("uses numbers or letters without saying what they stand for")
    if len(WORD.findall(plain)) < FEWEST_WORDS:
        reasons.append("does not say what it is about")
    return " and ".join(reasons) or None


def question_faults(state, message):
    """What to send an agent back for at the end of a turn. `state` keeps its open question until the user writes."""
    if not isinstance(message, str) or len(message.strip()) < 2:
        return []
    question, before = question_in(message), state.get("open_question")
    if question is None and before:
        return [LEFT_OPEN.format(question=before[:300])]
    state["open_question"] = question
    why = question and unclear(question)
    return [REWRITE.format(why=why)] if why else []
