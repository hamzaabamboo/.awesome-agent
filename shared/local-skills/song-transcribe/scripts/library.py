import argparse
import html
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote

from viewer import label, slug, verovio_engine

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Transcriptions</title>
<style>
  :root {{ --ink:#1d1d1f; --muted:#6b6b70; --line:#e4e2dd; --paper:#fbfaf7; --accent:#c2410c; }}
  body {{ margin:0; font:15px/1.45 -apple-system, "Hiragino Sans", "Segoe UI", sans-serif; color:var(--ink); background:var(--paper); }}
  main {{ max-width:880px; margin:0 auto; padding:28px 20px 60px; }}
  h1 {{ font-size:22px; margin:0 0 18px; }}
  .song {{ display:flex; gap:16px; align-items:center; flex-wrap:wrap; background:white; border:1px solid var(--line); border-radius:10px; padding:14px 16px; margin-bottom:10px; }}
  .song .t {{ flex:1; min-width:220px; }}
  .song h2 {{ font-size:17px; margin:0; }}
  .song .m {{ color:var(--muted); font-size:13px; font-variant-numeric:tabular-nums; }}
  .song a {{ text-decoration:none; color:var(--ink); border:1px solid var(--line); border-radius:16px; padding:5px 12px; font-size:14px; }}
  .song a.open {{ background:var(--ink); color:white; border-color:var(--ink); }}
  .song a:hover {{ border-color:var(--accent); }}
</style>
</head>
<body><main><h1>Transcriptions</h1>{songs}</main></body>
</html>
"""

SONG = """<div class="song"><div class="t"><h2>{title}</h2><div class="m">{meta}</div></div>
<a class="open" href="{folder}/Viewer.html">Open</a><a href="{folder}/PDF/Lead%20sheet.pdf">Lead sheet PDF</a><a href="{folder}/PDF">All PDFs</a></div>"""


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
    downloads += [{"label": f"{label(name)} (MusicXML)", "href": f"MusicXML/{label(name)}.musicxml"} for name in song["xml"]]
    downloads.append({"label": "Chord chart (text)", "href": "Chords.md"})
    song.update(downloads=downloads, verovio=engine_rel, library="../index.html")
    shutil.copy(final / "viewer" / "index.html", dest / "Viewer.html")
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
    cards = []
    for final in args.finals:
        song = read_song(final)
        folder = folder_name(song["title"])
        song = export(final, args.library / folder, "../_engine/verovio.js")
        r = song["report"]
        meta = f"{' / '.join(dict.fromkeys(r['keys']))} · ♩ = {round(song['tempo'])} · {r['bars']} bars"
        cards.append(SONG.format(title=html.escape(song["title"]), meta=html.escape(meta),
                                 folder=html.escape(quote(folder))))
    (args.library / "index.html").write_text(PAGE.format(songs="\n".join(cards)))
    print(args.library / "index.html")


if __name__ == "__main__":
    main()
