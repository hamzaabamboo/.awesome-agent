from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import numpy as np


@dataclass(frozen=True)
class Measure:
    index: int
    start_beat: int
    end_beat: int
    numerator: int
    denominator: int
    pickup: bool

    @property
    def beats(self):
        return self.end_beat - self.start_beat


class BeatGrid:
    """Beat times from SheetSage2 mapped to musical positions in quarter notes."""

    def __init__(self, rows, division=4):
        self.times = np.array([r[0] for r in rows], dtype=float)
        self.beat_ids = [int(r[1]) for r in rows]
        self.numerators = [int(r[2]) for r in rows]
        self.denominators = [int(r[3]) for r in rows]
        self.division = division
        self.measures = self._measures()

    @classmethod
    def load(cls, sheetsage_dir, division=4, edits=None, chord_times=()):
        return cls.from_rows(sheetsage_rows(sheetsage_dir), division, edits, chord_times)

    @classmethod
    def from_rows(cls, rows, division=4, edits=None, chord_times=(), repair=True):
        """repair: fix the beat list and relabel bars here; off for rows whose bars were already decided."""
        if repair:
            rows = cls.sanitize(rows)
            times = np.array([r[0] for r in rows])
            changes = {int(np.argmin(np.abs(times - t))) for t in chord_times}
            rows = cls.regularize(rows, changes)
        grid = cls(cls.reshape(rows, **(edits or {})), division)
        grid.source = "sheetsage2"
        return grid

    @staticmethod
    def regularize(rows, chord_changes=frozenset(), break_cost=20.0):
        """Viterbi relabel of bar positions from model downbeats and chord-change positions.

        One meter is kept unless the evidence disagrees for many bars. A chord change costs nothing on
        beat 1, a little on the half bar and a full point elsewhere.
        """
        downs = [i for i, r in enumerate(rows) if r[1] == 1]
        lengths = [b - a for a, b in zip(downs, downs[1:])]
        if not lengths:
            return rows
        n = max(set(lengths), key=lengths.count)
        is_down = [r[1] == 1 for r in rows]
        half = n // 2 if n % 2 == 0 else None

        def emit(i, p):
            cost = 0.0 if (p == 0) == is_down[i] else 1.0
            if i in chord_changes:
                cost += 0.0 if p == 0 else 0.3 if p == half else 1.0
            return cost

        cost = [[emit(0, p) for p in range(n)]]
        back = []
        for i in range(1, len(rows)):
            row, ptr = [], []
            for p in range(n):
                if p == 0:
                    options = [(cost[-1][q] + (0 if q == n - 1 else break_cost), q) for q in range(n)]
                else:
                    options = [(cost[-1][p - 1], p - 1)]
                best = min(options)
                row.append(best[0] + emit(i, p))
                ptr.append(best[1])
            cost.append(row)
            back.append(ptr)
        p = min(range(n), key=lambda s: cost[-1][s])
        path = [p]
        for ptr in reversed(back):
            p = ptr[p]
            path.append(p)
        path.reverse()
        den = rows[downs[0]][3]
        out = [(r[0], s + 1, n, den) for r, s in zip(rows, path)]
        period = float(np.median(np.diff([r[0] for r in rows])))
        while out[-1][1] != 1:
            out.append((out[-1][0] + period, out[-1][1] % n + 1, n, den))
        return out

    @staticmethod
    def sanitize(rows, short=0.85):
        """Repair the beat list against the median period: fill missed beats, re-space runs of extra beats.

        Inserted beats carry no downbeat claim; the meter Viterbi relabels bar positions afterwards.
        """
        period = float(np.median(np.diff([r[0] for r in rows])))
        out = [rows[0]]
        i = 0
        while i < len(rows) - 1:
            j = i + 1
            while j < len(rows) - 1 and rows[j][0] - rows[j - 1][0] < short * period:
                j += 1
            span = rows[j][0] - rows[i][0]
            count = max(1, round(span / period))
            if j - i == count:
                out += rows[i + 1:j + 1]
            else:
                step = span / count
                keep = rows[i + 1:j]
                for k in range(1, count):
                    t = rows[i][0] + k * step
                    near = min(keep, key=lambda r: abs(r[0] - t)) if keep else None
                    down = 1 if near and near[1] == 1 and abs(near[0] - t) < step / 2 else 0
                    out.append((t, down, rows[i][2], rows[i][3]))
                out.append(rows[j])
            i = j
        return out

    @staticmethod
    def reshape(rows, beat_scale=1, downbeat_shift=0, beats_per_bar=None):
        """Curation fixes for the beat grid: double/half time, moved barlines, forced meter."""
        times = [r[0] for r in rows]
        first_down = next(i for i, r in enumerate(rows) if r[1] == 1)
        numerator, denominator = rows[first_down][2], rows[first_down][3]
        if beat_scale == 2:
            times = [t for a, b in zip(times, times[1:]) for t in (a, (a + b) / 2)] + times[-1:]
            first_down *= 2
        elif beat_scale == 0.5:
            times = times[first_down % 2::2]
            first_down //= 2
        if beat_scale == 1 and not downbeat_shift and beats_per_bar is None:
            return rows
        numerator = beats_per_bar or numerator
        first_down = (first_down + downbeat_shift) % numerator
        return [(t, (i - first_down) % numerator + 1, numerator, denominator) for i, t in enumerate(times)]

    def with_bar_lengths(self, lengths):
        """Curation fix for a short or long bar in the wrong place: printed bar number -> beats. Later bars keep
        their own lengths, so give two bars whose sum stays the same to leave the rest alone."""
        first = 0 if self.measures[0].pickup else 1
        beats = [int(lengths.get(str(m.index + first), m.beats)) for m in self.measures]
        starts, total = [], 0
        for n in beats:
            starts.append((total, n))
            total += n
        period = float(np.median(np.diff(self.times)))
        times = list(self.times[:total + 1])
        while len(times) < total + 1:
            times.append(times[-1] + period)
        rows = [(float(times[s + k]), k + 1, n, self.denominators[0]) for s, n in starts for k in range(n)]
        if self.measures[0].pickup:
            rows = [(t, k + 2 if i < beats[0] else k, n, d) for i, (t, k, n, d) in enumerate(rows)]
        fixed = BeatGrid(rows + [(float(times[total]), 1, self.numerators[-1], self.denominators[0])], self.division)
        fixed.source = self.source
        return fixed

    def _measures(self):
        downbeats = [i for i, b in enumerate(self.beat_ids) if b == 1]
        spans = []
        if downbeats[0] > 0:
            spans.append((0, downbeats[0], True))
        spans += [(a, b, False) for a, b in zip(downbeats, downbeats[1:])]
        if downbeats[-1] < len(self.times) - 1:
            spans.append((downbeats[-1], len(self.times) - 1, False))
        return [Measure(i, a, b, b - a, self.denominators[a], pickup) for i, (a, b, pickup) in enumerate(spans)]

    @property
    def tempo(self):
        return float(60 / np.median(np.diff(self.times)))

    def beat_position(self, seconds):
        """Fractional beat index; extrapolates linearly outside the grid."""
        t, n = self.times, len(self.times)
        if seconds <= t[0]:
            return (seconds - t[0]) / (t[1] - t[0])
        if seconds >= t[-1]:
            return n - 1 + (seconds - t[-1]) / (t[-1] - t[-2])
        i = int(np.searchsorted(t, seconds, side="right")) - 1
        return i + (seconds - t[i]) / (t[i + 1] - t[i])

    def quantize(self, seconds, division=None):
        """Nearest grid step, as an exact Fraction of beats from the first beat."""
        division = division or self.division
        return Fraction(round(self.beat_position(seconds) * division), division)

    @property
    def quarters_per_beat(self):
        return Fraction(4, self.denominators[0])

    def measure_at(self, beat):
        for m in self.measures:
            if m.start_beat <= beat < m.end_beat:
                return m
        return self.measures[-1] if beat >= self.measures[-1].end_beat else self.measures[0]

    def seconds_at_beat(self, beat):
        whole = min(max(int(beat), 0), len(self.times) - 2)
        return float(self.times[whole] + (beat - whole) * (self.times[whole + 1] - self.times[whole]))

    def measure_times(self):
        return [{"index": m.index, "start": float(self.times[m.start_beat]),
                 "end": float(self.times[min(m.end_beat, len(self.times) - 1)]),
                 "meter": f"{m.numerator}/{m.denominator}", "pickup": m.pickup} for m in self.measures]


def sheetsage_rows(sheetsage_dir):
    path = Path(sheetsage_dir) / "notation" / "song_beats.txt"
    if not path.exists():
        path = Path(sheetsage_dir) / "beat.lab"
    rows = [line.split("\t") for line in path.read_text().splitlines() if line.strip()]
    return [(float(r[0]), int(r[1]), int(r[2]), int(r[3])) for r in rows]


def midi_rows(midi):
    """Beat rows from a MIDI tempo map (MuScriptor writes Beat This! beats and meter into it)."""
    beats = midi.get_beats()
    downs = set(np.round(midi.get_downbeats(), 4))
    numerator = midi.time_signature_changes[0].numerator if midi.time_signature_changes else 4
    rows, position = [], 0
    for t in beats:
        position = 1 if round(float(t), 4) in downs else position + 1
        rows.append((float(t), position, numerator, 4))
    return rows


def drum_fit(grid, onsets, tolerance=0.05):
    """Share of kick/snare onsets within tolerance of the grid's 8th-note positions."""
    t = grid.times
    points = np.sort(np.concatenate([t, (t[:-1] + t[1:]) / 2]))
    inside = onsets[(onsets >= t[0]) & (onsets <= t[-1])]
    if not inside.size:
        return 0.0
    idx = np.clip(np.searchsorted(points, inside), 1, len(points) - 1)
    nearest = np.minimum(np.abs(points[idx] - inside), np.abs(points[idx - 1] - inside))
    coverage = inside.size / onsets.size
    return float(np.mean(nearest < tolerance) * coverage)


PREFERRED_GRIDS, PREFERENCE = ("click", "beat_this"), 1.05


def choose(candidates, onsets=None, known_bpm=None, drums=None):
    """Pick the grid the recording supports, then the published tempo.

    With a drum stem the measure is drum energy on the beats over energy between them, taken from the audio;
    otherwise transcribed kick/snare hits on the 8th grid (which shares any timing offset of its transcription).
    The fixed click, then Beat This!, keeps near ties: its bar lines come from the drum audio, and a grid that flips between builds moves
    every bar number the curation edits refer to.
    """
    scored = []
    for name, grid in candidates:
        if drums is not None:
            fit = drums.beat_contrast(grid.times)
        else:
            fit = drum_fit(grid, onsets) if onsets is not None and onsets.size else 0.0
        bpm_error = abs(grid.tempo / known_bpm - 1) if known_bpm else 0.0
        scored.append((fit - 2 * bpm_error, name, grid, round(fit, 3), round(bpm_error, 3)))
    best = max(scored, key=lambda x: x[0])
    trusted = next((s for name in PREFERRED_GRIDS for s in scored if s[1] == name), None)
    if trusted and best[0] < PREFERENCE * trusted[0]:
        best = trusted
    best[2].source = best[1]
    measure = "beat_contrast" if drums is not None else "drum_fit"
    return best[2], [{"source": n, measure: f, "bpm_error": e, "tempo": round(g.tempo, 1)} for _, n, g, f, e in scored]
