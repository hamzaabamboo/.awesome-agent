import json
import re
import subprocess
import unicodedata

import numpy as np

import vocal_align

MIN_SECTION_MATCH = 0.75
WINDOW_S = 20
MAX_TITLE_WIDTH = 60
SHIFTS = sorted(np.round(np.arange(-1.5, 1.51, 0.05), 2).tolist(), key=abs)
MIN_SHIFT_S = 0.2
MIN_SHIFT_GAIN = 1.25


def second_pitch_track(raw):
    """CREPE's f0 on the vocal stem (the `crepe` step of remote_job.py), or None when that step was not run."""
    path = raw / "out" / "crepe" / "f0.json"
    if not path.exists():
        return None
    track = json.loads(path.read_text())
    return track["times"], track["midi"]


def _match(checks):
    frames = sum(c["frames"] for c in checks)
    return round(sum(c["frames"] * c["match"] for c in checks) / frames, 2) if frames else None


def melody_by_section(on_page, track, sections):
    """Share of the sung frames in the middle of the written notes that match, overall and per section.
    `sections` is a list of (start in seconds, label)."""
    checks = vocal_align.note_checks(on_page, *track)
    ends = [start for start, _ in sections[1:]] + [float("inf")]
    by_section = {label: _match([c for c in checks if start <= c["start"] < end])
                  for (start, label), end in zip(sections, ends)}
    return {"written_note_cores": _match(checks), "sections": by_section}


def chord_timing(chords, end, bass):
    """Per window of the song: how much of the bass audio is on the printed chord's bass note, and the time shift of
    the chords that would raise it most. Measured on the separated bass audio, never on transcribed bass notes: those
    can be late themselves, and chords moved onto them are then late too and still agree with them.
    `chords` is a list of (start in seconds, chord) as printed, `end` the end of the last one."""
    if not chords or bass is None:
        return None
    stops = [t for t, _ in chords[1:]] + [end]
    spans = [(start, stop, c.bass_pc) for (start, c), stop in zip(chords, stops) if not c.is_rest]
    windows = []
    for begin in range(0, int(end) + 1, WINDOW_S):
        inside = [(max(a, begin), min(b, begin + WINDOW_S), pc) for a, b, pc in spans if a < begin + WINDOW_S and b > begin]
        now = bass.agreement(inside)
        if now is None:
            continue
        best, shift = max(((bass.agreement(inside, s) or 0.0, s) for s in SHIFTS), key=lambda x: x[0])
        windows.append({"from_s": begin, "agreement": round(now, 2), "best": round(best, 2), "best_shift_s": shift,
                        "misplaced": bool(abs(shift) >= MIN_SHIFT_S and best >= MIN_SHIFT_GAIN * now)})
    return windows


def _plain(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def pdfs_missing_title(pdf_dir, title):
    """PDFs whose first page does not carry the full title: the engraver drops characters it has no font for or
    misreads as whitespace."""
    missing = []
    for pdf in sorted(pdf_dir.glob("*.pdf")):
        text = subprocess.run(["pdftotext", "-l", "1", str(pdf), "-"], capture_output=True, text=True, check=True).stdout
        if _plain(title) not in _plain(text):
            missing.append(pdf.name)
    return missing


def wide_titles(names, title):
    """Score names whose printed title line is wider than the page (CJK characters count double)."""
    width = lambda text: sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return [name for name in names if width(f'{name} - "{title}"') > MAX_TITLE_WIDTH]


def page_images(pdf_dir, pages_dir):
    """One grey PNG per page of every PDF, for the curator to read."""
    pages_dir.mkdir(parents=True, exist_ok=True)
    for pdf in sorted(pdf_dir.glob("*.pdf")):
        subprocess.run(["pdftoppm", "-r", "90", "-gray", "-png", str(pdf), str(pages_dir / pdf.stem)], check=True)
    return len(list(pages_dir.glob("*.png")))


def flags(second, timing):
    out = []
    if second is None:
        out.append("no second pitch track: run the crepe step, the melody is checked by one tracker only")
    else:
        weak = [f"{label} {match:.0%}" for label, match in second["sections"].items()
                if match is not None and match < MIN_SECTION_MATCH]
        if weak:
            out.append(f"Second pitch tracker (CREPE) disagrees with the written melody in: {', '.join(weak)}")
    moved = [f"{w['from_s']} s ({w['best_shift_s']:+.2f} s)" for w in timing or [] if w["misplaced"]]
    if moved:
        out.append(f"Chords fit the bass audio better when shifted, in the {WINDOW_S} s from: {', '.join(moved)}")
    return out
