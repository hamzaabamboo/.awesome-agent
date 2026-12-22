import io
import json
import re
import shutil
import subprocess
import tarfile
import urllib.request
from pathlib import Path

VEROVIO_VERSION = "6.5.0"
VEROVIO_URL = f"https://registry.npmjs.org/verovio/-/verovio-{VEROVIO_VERSION}.tgz"
CACHE = Path.home() / ".cache" / "song-transcribe" / f"verovio-{VEROVIO_VERSION}" / "verovio-toolkit-wasm.js"
ASSETS = Path(__file__).resolve().parent.parent / "assets"
SHARED = ("viewer.css", "viewer.js")


def verovio_engine():
    """Pinned Verovio toolkit (single file, wasm inlined), downloaded once into the user cache."""
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        archive = tarfile.open(fileobj=io.BytesIO(urllib.request.urlopen(VEROVIO_URL, timeout=120).read()))
        CACHE.write_bytes(archive.extractfile("package/dist/verovio-toolkit-wasm.js").read())
    return CACHE


HARMONY = re.compile(r"<harmony\b.*?</harmony>", re.S)
DEGREE = re.compile(r"\s*<degree>.*?</degree>", re.S)
TEMPO = re.compile(r"\s*<direction\b(?:(?!</direction>).)*?<metronome\b.*?</direction>", re.S)


def for_browser(xml):
    """Verovio prints a chord's <kind text> and then its degrees again ("B7sus4(4no3)"); keep only the text there.
    It also draws the tempo mark over the first chord; the player shows the tempo instead."""
    xml = TEMPO.sub("", xml)
    return HARMONY.sub(lambda m: DEGREE.sub("", m.group(0)) if "<kind text=" in m.group(0) else m.group(0), xml)


def copy_media(raw, song_audio, viewer):
    """The mix is re-encoded at a constant bitrate: browsers seek a variable-bitrate MP3 by estimate and land up to
    1.3 s from the time they report, so the score and the sound part after every jump."""
    media = viewer / "media"
    media.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(song_audio), "-vn", "-map_metadata", "-1", "-c:a", "libmp3lame",
                    "-b:a", "256k", str(media / "mix.mp3")], check=True)
    stems = {}
    stem_dir = raw / "out" / "stems"
    if stem_dir.exists():
        for f in sorted(p for p in stem_dir.iterdir() if p.is_file()):
            shutil.copy(f, media / f.name)
            stems[f.stem] = f"media/{f.name}"
    return {"mix": "media/mix.mp3", "stems": stems}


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
    shutil.copy(ASSETS / "viewer.html", viewer / "index.html")
    for name in SHARED:
        shutil.copy(ASSETS / name, viewer / name)
    shutil.copy(verovio_engine(), viewer / "verovio.js")
    data = {"title": song.title, "tempo": song.grid.tempo, "beats": [float(t) for t in song.grid.times],
            "measures": song.grid.measure_times(), "pickup": song.grid.measures[0].pickup,
            "quarters_per_beat": float(song.grid.quarters_per_beat),
            "xml": {name: for_browser(path.read_text()) for name, path in written.items()},
            "media": copy_media(raw, audio, viewer), "downloads": downloads(written, out, viewer),
            "chart": chart, "keys": list(dict.fromkeys(report["keys"])), "verovio": "verovio.js", "library": None}
    (viewer / "data.js").write_text("window.SONG = " + json.dumps(data, ensure_ascii=False, default=str) + ";\n")
    return viewer
