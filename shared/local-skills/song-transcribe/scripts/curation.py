import json
from fractions import Fraction
from pathlib import Path

import events as ev
from chords import Chord
from keys import parse_key


def _measure(song, bar):
    index = bar if song.grid.measures[0].pickup else bar - 1
    return song.grid.measures[index]


def _beat(song, bar, beat=1):
    return Fraction(_measure(song, bar).start_beat) + Fraction(beat) - 1


def _span(song, op):
    start = _beat(song, op.get("from_bar", 1 if not song.grid.measures[0].pickup else 0))
    last = op.get("to_bar")
    end = Fraction(_measure(song, last).end_beat) if last is not None else Fraction(10 ** 9)
    return start, end


def transpose_lead(song, op):
    a, b = _span(song, op)
    for e in song.lead:
        if a <= e.start < b:
            e.pitches = [p + op["semitones"] for p in e.pitches]


def _merged(chords):
    merged = []
    for b, chord in sorted(chords.items()):
        if not merged or merged[-1][1].symbol != chord.symbol:
            merged.append((b, chord))
    return merged


def set_chord(song, op):
    beat = _beat(song, op["bar"], op.get("beat", 1))
    chords = dict(song.chords)
    if op.get("chord") in (None, "delete"):
        chords.pop(beat, None)
    else:
        chords[beat] = Chord.parse(op["chord"])
    song.chords = sorted(chords.items())


def copy_chords(song, op):
    """Write the chords of the passage starting at `source_bar` over from_bar..to_bar, for a repeat read wrongly."""
    start, end = _span(song, op)
    source = _beat(song, op["source_bar"])
    sounding = [c for b, c in song.chords if b <= source]
    copied = {start: sounding[-1]} if sounding else {}
    copied.update({b - source + start: c for b, c in song.chords if source < b < source + end - start})
    after = [c for b, c in song.chords if b <= end]
    chords = {b: c for b, c in song.chords if not start <= b < end} | copied
    if after:
        chords.setdefault(end, after[-1])
    song.chords = sorted(chords.items())


def set_key(song, op):
    a, b = _span(song, op)
    k = parse_key(op["key"])
    for m in song.grid.measures:
        if a <= m.start_beat < b:
            song.key_by_measure[m.index] = k


def set_section(song, op):
    index = _measure(song, op["bar"]).index
    rest = [(i, lab) for i, lab in song.sections if i != index]
    song.sections = sorted(rest + ([(index, op["label"])] if op.get("label") else []))


def clear_sections(song, op):
    song.sections = []


def _find_part(song, name):
    for p in song.parts:
        if p["name"] == name:
            return p
    raise KeyError(f"no part named {name!r}; parts: {[p['name'] for p in song.parts]}")


def rename_part(song, op):
    _find_part(song, op["part"])["name"] = op["name"]


def drop_part(song, op):
    song.parts.remove(_find_part(song, op["part"]))


def merge_parts(song, op):
    parts = [_find_part(song, n) for n in op["parts"]]
    merged = [e for p in parts for e in p["events"]]
    keep = parts[0]
    keep["events"] = ev.chordal(sorted(merged, key=lambda e: e.start))
    keep["name"] = op.get("name", keep["name"])
    if keep["kind"] == "melodic":
        keep["kind"] = "chordal"
    for p in parts[1:]:
        song.parts.remove(p)


def move_part_notes(song, op):
    """Give a stretch of one part to another: the transcriber sometimes hands a player's bars to the wrong name."""
    a, b = _span(song, op)
    source, target = _find_part(song, op["part"]), _find_part(song, op["to"])
    moved = [e for e in source["events"] if a <= e.start < b]
    source["events"] = [e for e in source["events"] if not a <= e.start < b]
    target["events"] = ev.chordal(sorted(target["events"] + moved, key=lambda e: e.start))


def set_part_kind(song, op):
    _find_part(song, op["part"])["kind"] = op["kind"]


def transpose_part(song, op):
    for e in _find_part(song, op["part"])["events"]:
        e.pitches = [p + op["semitones"] for p in e.pitches]


def delete_lead_notes(song, op):
    a, b = _span(song, op)
    song.lead = [e for e in song.lead if not (a <= e.start < b)]


def reorder_parts(song, op):
    order = {name: i for i, name in enumerate(op["order"])}
    song.parts.sort(key=lambda p: order.get(p["name"], len(order)))


def set_title(song, op):
    song.title = op["title"]


OPS = {f.__name__: f for f in (transpose_lead, set_chord, copy_chords, set_key, set_section, clear_sections, rename_part, drop_part, merge_parts, move_part_notes,
                               set_part_kind, transpose_part, delete_lead_notes, reorder_parts, set_title)}


def apply(song, path):
    if not path or not Path(path).exists():
        return []
    log = []
    for op in json.loads(Path(path).read_text()).get("ops", []):
        OPS[op["op"]](song, op)
        log.append(op)
    song.chords = _merged(dict(song.chords))
    return log
