import json
from dataclasses import dataclass, replace
from pathlib import Path

import pretty_midi

from chords import Chord


@dataclass
class Track:
    name: str
    program: int
    is_drum: bool
    notes: list


def read_lab(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        parts = line.split("\t")
        if len(parts) >= 3:
            rows.append((float(parts[0]), float(parts[1]), parts[2]))
    return rows


def display_name(name):
    return name[:1].upper() + name[1:]


def midi_tracks(path):
    midi = pretty_midi.PrettyMIDI(str(path))
    return [Track(display_name(inst.name or pretty_midi.program_to_instrument_name(inst.program)), int(inst.program), bool(inst.is_drum),
                  [(n.start, n.end, n.pitch, n.velocity) for n in inst.notes])
            for inst in midi.instruments if inst.notes]


class SheetSage:
    def __init__(self, root):
        self.root = Path(root)

    def melody(self, which):
        return midi_tracks(self.root / f"melody_{which}.mid")[0].notes if (self.root / f"melody_{which}.mid").exists() else []

    def chords(self):
        return [(a, b, Chord.parse(label)) for a, b, label in read_lab(self.root / "chord.lab")]

    def keys(self):
        return read_lab(self.root / "key.lab")

    def sections(self):
        return read_lab(self.root / "structure.lab")

    def coverage_end(self):
        """Time of the last decoded musical event (melody or chord change)."""
        events = json.loads((self.root / "events.json").read_text())["events"]
        timed = [float(e["time"]) for e in events if "melody" in e["values"] or "chord" in e["values"]]
        return max(timed, default=0.0)


def game_notes(raw):
    """Sung notes from GAME run on the vocal stem (seconds, as sung)."""
    found = sorted((Path(raw) / "out" / "game").glob("*.mid"))
    return sorted(n for t in midi_tracks(found[0]) for n in t.notes) if found else []


def muscriptor_path(root):
    root = Path(root)
    return root / "muscriptor.mid" if root.is_dir() else root


def muscriptor_midi(root):
    return pretty_midi.PrettyMIDI(str(muscriptor_path(root)))


def muscriptor_tracks(root):
    return midi_tracks(muscriptor_path(root))


def shifted(tracks, seconds):
    return [replace(t, notes=[(a + seconds, b + seconds, p, v) for a, b, p, v in t.notes if a + seconds >= 0])
            for t in tracks]
