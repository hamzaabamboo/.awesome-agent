"""Folders the service may read, and removal of secrets from anything it stores or prints."""
import os
import re
from pathlib import Path

HOME = Path(os.environ.get("RECALL_HOME", Path.home()))
ROOTS = [HOME / ".awesome-agent", HOME / "code", HOME / "fun"]
HIDDEN = "[redacted]"
# In these files a value stands without quotes, so `password: abc` is a secret and not a type or a variable.
PLAIN_KINDS = {".md", ".mdx", ".yaml", ".yml", ".toml", ".sh", ".zsh", ".bash", ".fish", ".tf"}

TOKEN_SHAPES = re.compile(r"""
    -----BEGIN[ ][A-Z ]*PRIVATE[ ]KEY-----.*?(?:-----END[ ][A-Z ]*PRIVATE[ ]KEY-----|\Z)
  | \b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}
  | \bgh[pousr]_[A-Za-z0-9]{20,} | \bgithub_pat_[A-Za-z0-9_]{20,} | \bglpat-[\w-]{16,}
  | \bxox[abeprs]-[A-Za-z0-9-]{10,} | \bnpm_[A-Za-z0-9]{30,} | \bhf_[A-Za-z0-9]{20,}
  | \bAIza[\w-]{30,} | \bya29\.[\w-]{20,} | \bGOCSPX-[\w-]{10,} | \b(?:AKIA|ASIA)[A-Z0-9]{16}\b
  | \btskey-[\w-]{10,} | \bsbp_[A-Za-z0-9]{20,} | \bSG\.[\w-]{16,}\.[\w-]{16,} | \bdop_v1_[a-f0-9]{30,}
  | \bhooks\.slack\.com/(?:services|workflows|triggers)/[^\s"'<>)]+
  | \bdiscord(?:app)?\.com/api/webhooks/[^\s"'<>)]+
  | (?<![\w.-])[MNO][\w-]{22,27}\.[\w-]{6,7}\.[\w-]{27,45}(?![\w-])
  | \beyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]*
""", re.X | re.S)
URL_LOGIN = re.compile(r"(\b[a-z][a-z0-9+.-]{0,20}://)[^\s/:@]{0,200}:[^\s/@]{1,200}@", re.I)
BEARER = re.compile(r"(\b(?:Bearer|Basic)\s+)[A-Za-z0-9._~+/=-]{12,}", re.I)
DISCORD_SETUP = re.compile(r"(/discord:configure[ \t]+)[^\n]+")
KEY_BLOCK = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)
LONG_MIXED = re.compile(r"(?<![\w/.-])(?=[A-Za-z0-9_]*[0-9])(?=[A-Za-z0-9_]*[A-Za-z])(?![0-9a-f]{40}(?![\w]))[A-Za-z0-9_]{32,}(?![\w/.-])")

STRONG = (r"(?:pass(?:word|wd|phrase|code)|secret|token|credential"
          r"|(?:api|access|private|auth|signing|encryption)[\s_-]?key)s?")
NAME = (rf"(?:(?<![a-z0-9_-])[a-z0-9_-]{{0,80}}{STRONG}|(?<![a-z])(?:pass|pwd|pin|otp))(?:[_-][a-z0-9]+){{0,4}}"
        r"|パスワード|パスコード|暗証番号|秘密鍵|トークン|認証コード|APIキー")
GAP = r"[\"'`*_」』)\]]*\s*(?:[:=：＝]|\bis\b|は|を)\s*[:：]?[\s\"'`*_「『(\[]*"
QUOTED = re.compile(rf"(?P<name>{NAME})(?P<gap>[\"']?\s*[:=]\s*)(?P<open>[\"'`])(?P<value>[^\"'`\s]{{6,}})(?P=open)", re.I)
# A passphrase can hold spaces.
PHRASE = re.compile(r"(?P<name>(?<![a-z])[a-z0-9_-]{0,80}pass(?:word|wd|phrase|code)?|パスワード)(?P<gap>[^A-Za-z0-9\n]{1,6}?(?:is[ :]{1,3})?)"
                    r"(?P<open>[\"'`「『])(?P<value>[^\"'`」』\n]{4,200})(?=[\"'`」』])", re.I)
PLAIN = re.compile(rf"(?P<name>{NAME})(?P<gap>{GAP})(?P<value>[^\s\"'`,;「」『』()\[\]*]+)", re.I)
# `--password abc` and fish's `set -gx API_KEY abc` have no sign between name and value.
SPACED = re.compile(rf"(?P<name>\bset\s+(?:-\w+\s+){{1,3}}[a-z0-9_-]{{0,40}}{STRONG}(?:[_-][a-z0-9]+){{0,4}}|(?<![\w-])--?[a-z0-9_-]{{0,40}}{STRONG})"
                    r"(?P<gap>\s+|=)(?P<value>[^\s\"'`;]+)", re.I)
KEYISH = re.compile(r"(?P<name>(?<![\w-])[\w-]{0,60}key)(?P<gap>[\"']?\s*[:=]\s*)(?P<open>[\"'`])"
                    r"(?P<value>(?=[^\"'`]*[0-9])(?=[^\"'`]*[a-z])[\w+/=.-]{20,})(?P=open)", re.I)
LONG_QUOTED = re.compile(r"([\"'`])(?=[^\"'`]*[0-9])(?=[^\"'`]*[A-Za-z])(?!(?:[0-9a-f]{40}|[0-9a-f]{64})\1)[A-Za-z0-9+/=_]{32,}\1")
COMMENT = re.compile(r"(?:^|(?<=[ \t]))(?://|#|/?\*|--|<!--)[ \t][^\n]*", re.M)
HARMLESS = re.compile(r"(?i:true|false|null|none|undefined|yes|no|string|number)|\d{1,7}|\$|\$\{.*|\$[A-Z_][A-Z0-9_]*|<.*|\{\{.*|%[A-Z_]+%")
ALWAYS = re.compile(r"pass|pwd|pin|otp|パス|暗証|認証", re.I)


def hide(match):
    value = match["value"]
    harmless = HARMLESS.fullmatch(value) and not (ALWAYS.search(match["name"]) and value.isdigit())
    if harmless or value.strip("[]") == HIDDEN.strip("[]"):
        return match[0]
    start, end = (place - match.start() for place in match.span("value"))
    return match[0][:start] + HIDDEN + match[0][end:]


def redact_shapes(text):
    text = TOKEN_SHAPES.sub(lambda match: HIDDEN + "\n" * match[0].count("\n"), text)
    text = URL_LOGIN.sub(rf"\1{HIDDEN}@", text)
    text = BEARER.sub(rf"\1{HIDDEN}", text)
    text = DISCORD_SETUP.sub(rf"\1{HIDDEN}", text)
    return SPACED.sub(hide, PHRASE.sub(hide, text))


def redact_code(text, kind=""):
    """Removes secrets from a source file. The number of lines stays the same."""
    text = LONG_QUOTED.sub(rf"\1{HIDDEN}\1", KEYISH.sub(hide, QUOTED.sub(hide, redact_shapes(text))))
    if kind in PLAIN_KINDS:
        return PLAIN.sub(hide, text)
    return COMMENT.sub(lambda comment: PLAIN.sub(hide, comment[0]), text)



def redact_lines(text, kind, wanted):
    """{number: line} for the wanted lines of a source file, as redact_code would leave them, without cleaning all of it.

    Only a private key spans many lines. Any other secret stands right after its name, with signs, spaces and at most five
    short words between, so cleaning from six lines with words above it gives the same result.
    """
    if "-----BEGIN" in text:
        text = KEY_BLOCK.sub(lambda match: HIDDEN + "\n" * match[0].count("\n"), text)
    lines, parts = text.splitlines(), []
    for number in sorted(number for number in set(wanted) if number <= len(lines)):
        start, words = number - 1, 0
        while start > 0 and words < 6:
            start -= 1
            words += bool(re.search(r"\w", lines[start]))
        if parts and start <= parts[-1][1]:
            parts[-1][1] = number
        else:
            parts.append([start, number])
    found = dict.fromkeys(wanted, "")
    for start, end in parts:
        clean = redact_code("\n".join(lines[start:end]), kind).splitlines()
        found.update({number: line for number, line in enumerate(clean, start + 1) if number in found})
    return found


def redact(text):
    return LONG_MIXED.sub(HIDDEN, PLAIN.sub(hide, redact_shapes(text)))


def project_folder(path):
    path = Path(path)
    if ".." in path.parts:
        return None
    if path == ROOTS[0] or ROOTS[0] in path.parents:
        return ROOTS[0]
    for root in ROOTS[1:]:
        if root in path.parents:
            return root / path.relative_to(root).parts[0]
    return None


def inside(folder):
    real = Path(os.path.realpath(folder))
    return any(real == base or base in real.parents for base in (Path(os.path.realpath(root)) for root in ROOTS))


def project_name(path):
    folder = project_folder(path) if path else None
    return folder.name if folder else None
