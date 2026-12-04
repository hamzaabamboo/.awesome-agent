from pathlib import Path
from html import escape
import json
import re
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT.parent


def inline(text):
    tokens = []

    def hold(value):
        tokens.append(value)
        return f"\x00{len(tokens) - 1}\x00"

    text = re.sub(r"`([^`]+)`", lambda m: hold(f"<code>{escape(m[1])}</code>"), text)
    text = re.sub(r"\[([^\]]+)\]\(([^\s)]+)\)", lambda m: hold(link(m[1], m[2])), text)
    text = re.sub(r"https?://[^\s<>]+", lambda m: hold(link(m[0], m[0])), text)
    text = escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: tokens[int(m[1])], text)


def link(label, target):
    if target.endswith('.md') and re.match(r"^\d{4}-\d{2}-\d{2}", target):
        target = '#' + Path(target).stem
    elif not target.startswith(('https://', 'http://', '#')):
        return escape(label)
    if label == target:
        label = urlparse(target).netloc.removeprefix('www.')
    return f'<a href="{escape(target, quote=True)}">{escape(label)}</a>'


def render(text, newspaper=False):
    output, paragraph, listing = [], [], []
    code = None

    def flush():
        if paragraph:
            output.append('<p>' + inline(' '.join(paragraph)) + '</p>')
            paragraph.clear()
        if listing:
            output.append('<ul>' + ''.join('<li>' + inline(s) + '</li>' for s in listing) + '</ul>')
            listing.clear()

    for line in text.splitlines():
        if line.startswith('```'):
            flush()
            if code is None:
                code = []
            else:
                output.append('<pre><code>' + escape('\n'.join(code)) + '</code></pre>')
                code = None
        elif code is not None:
            code.append(line)
        elif re.match(r'^#{1,6} ', line):
            flush()
            level, title = line.split(' ', 1)
            n = 2 if newspaper else max(2, len(level))
            output.append(f'<h{n}>' + inline(title) + f'</h{n}>')
        elif re.match(r'^[-*] ', line):
            if paragraph:
                flush()
            listing.append(line[2:])
        elif not line.strip():
            flush()
        else:
            paragraph.append(line)
    flush()
    if code is not None:
        output.append('<pre><code>' + escape('\n'.join(code)) + '</code></pre>')
    return '\n'.join(output)


editions = []
for path in sorted(REPORTS.glob('????-??-??*.md'), reverse=True):
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:-newspaper)?', path.stem):
        continue
    text = path.read_text()
    newspaper = path.stem.endswith('-newspaper')
    display = text
    if newspaper:
        display = '### ' + text.split('### ', 1)[1]
        display = display.split('### Editorial scope', 1)[0]
    editions.append(dict(id=path.stem, date=path.stem[:10], kind='Newspaper' if newspaper else 'Skills briefing',
                         title=text.splitlines()[0].lstrip('# '), html=render(display, newspaper), text=text))
editions.sort(key=lambda e: (e['date'], e['kind'] == 'Newspaper'), reverse=True)
template = (ROOT / 'reader.html').read_text()
payload = json.dumps(editions, ensure_ascii=False).replace('<', '\\u003c')
(ROOT / 'index.html').write_text(template.replace('__EDITIONS__', payload))
print(f"Built {len(editions)} editions: {ROOT / 'index.html'}")
