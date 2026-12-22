import io
import json
import re
import shutil
import tarfile
import urllib.request
from pathlib import Path

VEROVIO_VERSION = "6.5.0"
VEROVIO_URL = f"https://registry.npmjs.org/verovio/-/verovio-{VEROVIO_VERSION}.tgz"
CACHE = Path.home() / ".cache" / "song-transcribe" / f"verovio-{VEROVIO_VERSION}" / "verovio-toolkit-wasm.js"
ASSET = Path(__file__).resolve().parent.parent / "assets" / "viewer.html"


def verovio_engine():
    """Pinned Verovio toolkit (single file, wasm inlined), downloaded once into the user cache."""
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        archive = tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(VEROVIO_URL, timeout=120).read()))
        CACHE.write_bytes(archive.extractfile("package/dist/verovio-toolkit-wasm.js").read())
    return CACHE


HARMONY = re.compile(r"<harmony\b.*?</harmony>", re.S)
DEGREE = re.compile(r"\s*<degree>.*?</degree>", re.S)


def for_browser(xml):
    """Verovio prints a chord's <kind text> and then its degrees again ("B7sus4(4no3)"); keep only the text there."""
    return HARMONY.sub(lambda m: DEGREE.sub("", m.group(0)) if "<kind text=" in m.group(0) else m.group(0), xml)


def copy_media(raw, song_audio, viewer):
    media = viewer / "media"
    media.mkdir(parents=True, exist_ok=True)
    shutil.copy(song_audio, media / ("mix" + song_audio.suffix))
    stems = {}
    stem_dir = raw / "out" / "stems"
    if stem_dir.exists():
        for f in sorted(p for p in stem_dir.iterdir() if p.is_file()):
            shutil.copy(f, media / f.name)
            stems[f.stem] = f"media/{f.name}"
    return {"mix": f"media/mix{song_audio.suffix}", "stems": stems}


def slug(text):
    return re.sub(r"[^0-9A-Za-z]+", "-", text).strip("-").lower() or "part"


def label(name):
    if name == "lead_sheet":
        return "Lead sheet"
    if name == "full_score":
        return "Full score"
    return f"{name[5:]} part"


def downloads(written, out, viewer):
    rel = lambda p: Path("..") / p.relative_to(out)
    items = []
    for name, path in written.items():
        pdf = out / "pdf" / (path.stem + ".pdf")
        if pdf.exists():
            items.append({"label": f"{label(name)} (PDF)", "href": str(rel(pdf))})
    items += [{"label": f"{label(name)} (MusicXML)", "href": str(rel(path))} for name, path in written.items()]
    items.append({"label": "Chord chart (text)", "href": str(rel(out / "chords.md"))})
    return items


def write(out, song, written, report, chart, raw, audio):
    """Self-contained viewer: opens from disk by double-click; scores embedded, engine and audio alongside."""
    viewer = out / "viewer"
    if (viewer / "scores").exists():
        shutil.rmtree(viewer / "scores")
    viewer.mkdir(parents=True, exist_ok=True)
    shutil.copy(ASSET, viewer / "index.html")
    shutil.copy(verovio_engine(), viewer / "verovio.js")
    data = {"title": song.title, "tempo": song.grid.tempo, "beats": [float(t) for t in song.grid.times],
            "measures": song.grid.measure_times(), "pickup": song.grid.measures[0].pickup,
            "quarters_per_beat": float(song.grid.quarters_per_beat),
            "xml": {name: for_browser(path.read_text()) for name, path in written.items()},
            "media": copy_media(raw, audio, viewer), "downloads": downloads(written, out, viewer),
            "chart": chart, "report": report, "verovio": "verovio.js", "library": None}
    (viewer / "data.js").write_text("window.SONG = " + json.dumps(data, ensure_ascii=False, default=str) + ";\n")
    return viewer
