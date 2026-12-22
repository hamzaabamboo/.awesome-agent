import math
from dataclasses import dataclass, field
from fractions import Fraction

import numpy as np

STEP = Fraction(1, 4)


@dataclass
class Event:
    start: Fraction
    end: Fraction
    pitches: list = field(default_factory=list)
    velocity: int = 80

    @property
    def length(self):
        return self.end - self.start


def quantize_notes(notes, grid, division=None):
    """notes: iterable of (start_s, end_s, pitch, velocity) -> Events on the beat grid."""
    events = []
    step = Fraction(1, division or grid.division)
    for start, end, pitch, velocity in notes:
        a, b = grid.quantize(start, division), grid.quantize(end, division)
        if b <= a:
            b = a + step
        events.append(Event(a, b, [int(pitch)], int(velocity)))
    return sorted(events, key=lambda e: (e.start, -e.pitches[0]))


SUBDIVISION_COST = {2: 0.0, 3: 0.02, 4: 0.0375}
FAST_SIXTEENTH_COST = 0.07
COLLISION_COST = 1.0


def _beat_of(position):
    return math.floor(position + 1 / 8)


def _snap(position, beat, division):
    return beat + Fraction(round((position - beat) * division), division)


def onset_lag(positions):
    """Median lag, in beats, of onsets behind the nearest 8th: transcribers mark a sung note after its attack."""
    near = [(p * 2 - round(p * 2)) / 2 for p in positions if abs(p * 2 - round(p * 2)) < 0.3]
    return float(np.median(near)) if near else 0.0


def beat_subdivisions(positions, costs=SUBDIVISION_COST):
    """Per beat, the subdivision (2 = 8ths, 3 = 8th triplets, 4 = 16ths) that places its onsets with the least
    squared error plus a reading cost. A triplet needs onsets on both inner triplet slots, or more onsets than the
    8ths can hold (three notes in a beat); a lone onset near a triplet slot is a late or early 8th."""
    by_beat = {}
    for p in positions:
        by_beat.setdefault(_beat_of(p), []).append(p)
    chosen = {}
    for beat, ps in by_beat.items():
        def cost(d):
            slots = [_snap(p, beat, d) for p in ps]
            error = sum((float(s) - p) ** 2 for s, p in zip(slots, ps))
            return error + costs[d] + COLLISION_COST * (len(slots) - len(set(slots)))
        options = [2, 4]
        eighths = [_snap(p, beat, 2) for p in ps]
        if {_snap(p, beat, 3) - beat for p in ps} >= {Fraction(1, 3), Fraction(2, 3)} or len(set(eighths)) < len(eighths):
            options.append(3)
        chosen[beat] = min(options, key=cost)
    return chosen


def rhythm(notes, grid, fast=False):
    """Sung notes onto readable rhythm: onsets corrected for the transcriber's lag, then snapped per beat to 8ths,
    8th triplets or 16ths; note ends snap to the 8th (the triplet in a triplet beat), so phrases carry no 16th
    rests that nobody sings. Fast songs (`fast`) take a lone 16th only when two notes would share an 8th: a 16th
    there lasts under 110 ms, inside the timing scatter of the singing."""
    notes = list(notes)
    if not notes:
        return [], {"onset_lag_beats": 0.0, "beats": {}}
    lag = onset_lag([grid.beat_position(n[0]) for n in notes])
    starts = [grid.beat_position(n[0]) - lag for n in notes]
    ends = [grid.beat_position(n[1]) - lag for n in notes]
    divisions = beat_subdivisions(starts, {**SUBDIVISION_COST, 4: FAST_SIXTEENTH_COST} if fast else SUBDIVISION_COST)
    events = []
    for (_, _, pitch, velocity), s, e in zip(notes, starts, ends):
        onset_division = divisions[_beat_of(s)]
        a = _snap(s, _beat_of(s), onset_division)
        end_beat = _beat_of(e)
        b = _snap(e, end_beat, 3 if divisions.get(end_beat) == 3 else 2)
        if b <= a:
            b = a + Fraction(1, onset_division)
        events.append(Event(a, b, [int(pitch)], int(velocity)))
    counts = {name: sum(d == k for d in divisions.values()) for k, name in ((2, "8th"), (3, "triplet"), (4, "16th"))}
    events.sort(key=lambda ev: (ev.start, -ev.pitches[0]))
    return events, {"onset_lag_beats": round(lag, 3), "beats": counts}


def sixteenth_share(events):
    """Share of onsets on a 16th between the 8ths."""
    return sum(1 for e in events if e.start.denominator == 4) / len(events) if events else 0.0


def triplet_share(events):
    return sum(1 for e in events if e.start.denominator % 3 == 0) / len(events) if events else 0.0


def monophonic(events, fill_gap=Fraction(1, 2), lowest=False):
    """One line: highest (or lowest) note wins at shared onsets, overlaps clipped, tiny gaps closed."""
    by_onset = {}
    for e in events:
        best = by_onset.get(e.start)
        if best is None or (e.pitches[0] < best.pitches[0] if lowest else e.pitches[0] > best.pitches[0]):
            by_onset[e.start] = e
    line = [Event(e.start, e.end, list(e.pitches), e.velocity) for _, e in sorted(by_onset.items())]
    for cur, nxt in zip(line, line[1:]):
        gap = nxt.start - cur.end
        if gap < 0 or gap < fill_gap:
            cur.end = nxt.start
    return [e for e in line if e.length > 0]


def fold_octaves(line, window=6, above=9, below=14):
    """Move single notes that jump out of the line's register (harmonics read as notes) back by octaves."""
    pitches = [ev.pitches[0] for ev in line]
    for i, ev in enumerate(line):
        near = sorted(pitches[max(0, i - window):i] + pitches[i + 1:i + 1 + window])
        if not near:
            continue
        median = near[len(near) // 2]
        p = ev.pitches[0]
        while p - median > above:
            p -= 12
        while median - p > below:
            p += 12
        ev.pitches = [p]
    return line


def chordal(events, fill_gap=STEP):
    """Block-chord line: notes sharing an onset form a chord held to the next onset at most."""
    groups = {}
    for e in events:
        groups.setdefault(e.start, []).append(e)
    line = []
    for start in sorted(groups):
        notes = groups[start]
        ends = sorted(n.end for n in notes)
        line.append(Event(start, ends[len(ends) // 2], sorted({p for n in notes for p in n.pitches}),
                          max(n.velocity for n in notes)))
    for cur, nxt in zip(line, line[1:]):
        if cur.end > nxt.start or nxt.start - cur.end < fill_gap:
            cur.end = nxt.start
    return [e for e in line if e.length > 0]


def drop_short_isolated(events, min_length=STEP, min_neighbors_gap=Fraction(2)):
    """Remove grace-like blips: shortest notes far from any neighbour."""
    kept = []
    for i, e in enumerate(events):
        prev_gap = e.start - events[i - 1].end if i else min_neighbors_gap
        next_gap = events[i + 1].start - e.end if i + 1 < len(events) else min_neighbors_gap
        if e.length <= min_length and prev_gap >= min_neighbors_gap and next_gap >= min_neighbors_gap:
            continue
        kept.append(e)
    return kept


def split_by_pitch(events, split=60):
    upper = [Event(e.start, e.end, [p for p in e.pitches if p >= split], e.velocity) for e in events]
    lower = [Event(e.start, e.end, [p for p in e.pitches if p < split], e.velocity) for e in events]
    return [e for e in upper if e.pitches], [e for e in lower if e.pitches]


def reduction(events, keep_top=None, keep_bottom=None, fill_gap=Fraction(1, 2), max_length=Fraction(2)):
    """Readable accompaniment: one chord per onset, voicing capped, legato up to the next onset."""
    line = chordal(events, fill_gap=fill_gap)
    for e in line:
        if keep_top:
            e.pitches = e.pitches[-keep_top:]
        if keep_bottom:
            e.pitches = e.pitches[:keep_bottom]
        e.end = min(e.end, e.start + max_length)
    return line


def phrases(events, gap=Fraction(1)):
    """Split a sorted line into phrases at rests of at least `gap` beats."""
    out = []
    for e in sorted(events, key=lambda x: x.start):
        if out and e.start - out[-1][-1].end < gap:
            out[-1].append(e)
        else:
            out.append([e])
    return out
