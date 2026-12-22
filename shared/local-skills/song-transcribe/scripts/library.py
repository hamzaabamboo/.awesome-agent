import argparse
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote

from viewer import ASSETS, SHARED, label, slug, verovio_engine

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Songs</title>
<style>
  @font-face {{ font-family:Accidentals; src:local("Apple Symbols"), local("Segoe UI Symbol"), local("DejaVu Sans"); unicode-range:U+266D, U+266F; }}
  :root {{ --ink:#1d1d1f; --muted:#62626a; --line:#e3e3e6; --fill:#f1f1f3; --accent:#c2410c; }}
  body {{ margin:0; font:15px/1.45 Accidentals, -apple-system, "Hiragino Sans", "Segoe UI", sans-serif; color:var(--ink); background:white; }}
  main {{ max-width:760px; margin:0 auto; padding:40px 16px 60px; }}
  h1 {{ font-size:22px; margin:0 12px 16px; }}
  ul {{ list-style:none; margin:0; padding:0; }}
  li {{ display:flex; align-items:center; gap:8px; border-top:1px solid var(--line); }}
  a {{ color:inherit; text-decoration:none; border-radius:8px; }}
  a:hover {{ background:var(--fill); }}
  a:focus-visible {{ outline:2px solid var(--accent); outline-offset:-2px; }}
  .song {{ flex:1; min-width:0; margin:4px 0; padding:12px; }}
  .song b {{ margin-right:8px; font-size:17px; font-weight:650; }}
  .song span {{ display:inline-block; color:var(--muted); }}
  .song small {{ display:block; font-size:13px; color:var(--muted); }}
  .pdf {{ flex:none; padding:12px; color:var(--accent); }}
</style>
</head>
<body><main><h1>Songs</h1><ul>{songs}</ul></main></body>
</html>
"""

SONG = """<li><a class="song" href="{folder}/Viewer.html"><b>{name}</b><span>{artist}</span><small>{meta}</small></a>
<a class="pdf" href="{folder}/PDF/Lead%20sheet.pdf" aria-label="Lead sheet PDF, {name}">Lead sheet PDF</a></li>"""


def read_song(final):
    text = (final / "viewer" / "data.js").read_text()
    return json.loads(text[text.index("=") + 1:].rstrip().rstrip(";"))


def folder_name(title):
    return re.sub(r'[:*?"<>|]+', "", title.replace("/", "-")).strip() or "Song"


def export(final, dest, engine_rel):
    song = read_song(final)
    if dest.exists():
        shutil.rmtree(dest)
    (dest / "PDF" / "Parts").mkdir(parents=True)
    (dest / "MusicXML").mkdir()
    shutil.copytree(final / "viewer" / "media", dest / "media")
    downloads = []
    for name in song["xml"]:
        nice = label(name)
        pdf_dir = dest / "PDF" / ("Parts" if name.startswith("part:") else "")
        pdf = next((p for p in (final / "pdf").glob("*.pdf") if label_for(p, song) == name), None)
        if pdf:
            shutil.copy(pdf, pdf_dir / f"{nice}.pdf")
            downloads.append({"label": f"{nice} (PDF)", "href": str((pdf_dir / f"{nice}.pdf").relative_to(dest))})
        shutil.copy(score_file(final, name), dest / "MusicXML" / f"{nice}.musicxml")
    shutil.copy(final / "chords.md", dest / "Chords.md")
    shutil.copy(final / "notes.md", dest / "Transcription notes.md")
    downloads += [{"label": f"{label(name)} (MusicXML)", "href": f"MusicXML/{label(name)}.musicxml"} for name in song["xml"]]
    downloads.append({"label": "Chord chart (text)", "href": "Chords.md"})
    song.update(downloads=downloads, verovio=engine_rel, library="../index.html")
    page = (ASSETS / "viewer.html").read_text()
    for name in SHARED:
        page = page.replace(f'"{name}"', f'"../_engine/{name}"')
    (dest / "Viewer.html").write_text(page)
    (dest / "data.js").write_text("window.SONG = " + json.dumps(song, ensure_ascii=False) + ";\n")
    return song


def score_file(final, name):
    if name in ("lead_sheet", "full_score"):
        return final / "score" / f"{name}.musicxml"
    return final / "score" / "parts" / f"{slug(name[5:])}.musicxml"


def label_for(pdf, song):
    for name in song["xml"]:
        if name in ("lead_sheet", "full_score") and pdf.stem == name:
            return name
        if name.startswith("part:") and pdf.stem == slug(name[5:]):
            return name
    return None


def main():
    parser = argparse.ArgumentParser(description="Collect finished songs into one browsable folder")
    parser.add_argument("library", type=Path)
    parser.add_argument("finals", type=Path, nargs="+", help="OUT/SONG/final directories")
    args = parser.parse_args()
    args.library.mkdir(parents=True, exist_ok=True)
    (args.library / "_engine").mkdir(exist_ok=True)
    shutil.copy(verovio_engine(), args.library / "_engine" / "verovio.js")
    for name in SHARED:
        shutil.copy(ASSETS / name, args.library / "_engine" / name)
    cards = []
    for final in args.finals:
        song = read_song(final)
        folder = folder_name(song["title"])
        song = export(final, args.library / folder, "../_engine/verovio.js")
        name, _, artist = song["title"].partition(" / ")
        meta = f"{', '.join(song['keys']).replace('#', '♯')}, {round(song['tempo'])} BPM"
        cards.append(SONG.format(name=html.escape(name), artist=html.escape(artist), meta=html.escape(meta),
                                 folder=html.escape(quote(folder))))
    (args.library / "index.html").write_text(PAGE.format(songs="\n".join(cards)))
    print(args.library / "index.html")


if __name__ == "__main__":
    main()
