from bisect import bisect_right
from fractions import Fraction

import numpy as np

MIN_BEATS = 32
THRESHOLD = 0.5
CLEAR_MARGIN = 0.03


def _chord_at(song, beat):
    i = bisect_right([b for b, _ in song.chords], beat) - 1
    return song.chords[i][1] if i >= 0 else None


def _is_minor(chord):
    return (chord.root_pc + 3) % 12 in chord.pitch_classes


def _beat_table(song):
    """Per beat: chord root, minor or not, and the pitch class sung on each of its two 8ths (-1 for none)."""
    count = song.grid.measures[-1].end_beat
    root, minor, sung = np.full(count, -1), np.zeros(count, bool), np.full((count, 2), -1)
    for beat in range(count):
        chord = _chord_at(song, beat)
        if chord and not chord.is_rest:
            root[beat], minor[beat] = chord.root_pc, _is_minor(chord)
    for e in song.vocal:
        for slot in range(int(np.ceil(e.start * 2)), int(np.ceil(e.end * 2))):
            if 0 <= slot < count * 2:
                sung[slot // 2, slot % 2] = e.pitches[0] % 12
    return root, minor, sung


def _similarity(table, lag, semitones):
    root, minor, sung = table
    a, b = slice(None, -lag), slice(lag, None)
    same_root = (root[a] >= 0) & ((root[a] + semitones) % 12 == root[b])
    chord = 0.5 * same_root + 0.5 * (same_root & (minor[a] == minor[b]))
    heard = (sung[a] >= 0) | (sung[b] >= 0)
    same_note = (sung[a] >= 0) & (sung[b] >= 0) & ((sung[a] + semitones) % 12 == sung[b])
    notes = np.where(heard.any(1), same_note.sum(1) / np.maximum(heard.sum(1), 1), chord)
    return (chord + notes) / 2


def _best_run(score):
    total = np.concatenate([[0.0], np.cumsum(score)])
    low = np.minimum.accumulate(total)
    end = int(np.argmax(total - low))
    start = int(np.argmin(total[:end + 1]))
    return start, end, float(total[end] - total[start])


def _runs(score, offset=0):
    if len(score) < MIN_BEATS:
        return
    start, end, gain = _best_run(score)
    if end - start < MIN_BEATS or gain < 0.15 * MIN_BEATS:
        return
    yield offset + start, offset + end, gain
    yield from _runs(score[:start], offset)
    yield from _runs(score[end:], offset + end)


def find(song):
    """Passages that come back, as (first beat, end beat, lag in beats, semitones), strongest first. The lag is in
    beats, so a repeat that starts on another beat of the bar is found too: it means the bar lines are wrong."""
    table = _beat_table(song)
    count = len(table[0])
    found = [(gain, start, end, lag, semitones)
             for lag in range(MIN_BEATS, count - MIN_BEATS) for semitones in range(12)
             for start, end, gain in _runs(_similarity(table, lag, semitones) - THRESHOLD)]
    kept = []
    for gain, start, end, lag, semitones in sorted(found, reverse=True):
        clash = any(min(end, e) - max(start, s) > 0 and abs(lag - g) <= MIN_BEATS for s, e, g, _ in kept)
        if not clash:
            kept.append((start, end, lag, semitones))
    return kept


def _bar(song, measure):
    return measure.index if song.grid.measures[0].pickup else measure.index + 1


def _reading(song, start, beats):
    """The chords over a stretch as (offset in beats, chord), the one already sounding first."""
    inside = [(b - start, c) for b, c in song.chords if start < b < start + beats]
    first = _chord_at(song, start)
    return ([(Fraction(0), first)] if first else []) + inside


def _moved(reading, semitones):
    return [(at, None if c.is_rest else ((c.root_pc + semitones) % 12, c.quality, (c.bass_pc + semitones) % 12))
            for at, c in reading]


def _transposed(chord, semitones):
    from keys import SHARP_NAMES
    if chord.is_rest or not semitones:
        return chord
    bass = SHARP_NAMES[(chord.bass_pc + semitones) % 12] if chord.bass else None
    return type(chord)(chord.label, SHARP_NAMES[(chord.root_pc + semitones) % 12], chord.quality, bass)


def _fit(song, audio, reading, start, beats, semitones):
    seconds = lambda beat: song.grid.seconds_at_beat(float(beat))
    stops = [at for at, _ in reading[1:]] + [Fraction(beats)]
    return sum(float(stop - at) * audio.score(_transposed(c, semitones), seconds(start + at), seconds(start + stop))
               for (at, c), stop in zip(reading, stops)) / beats


def _text(reading):
    return " ".join(f"{float(at) + 1:g}:{c.symbol}" for at, c in reading)


def compare(song, audio=None):
    """Every repeated passage, where its bar lines fall differently, and the bars whose chords differ. With the
    audio, both readings of a bar are scored on both places it is played: `better` names the bar to copy from."""
    passages, same, total = [], 0, 0
    for start, end, lag, semitones in find(song):
        off_bar, chords, melody = [], [], []
        for m in song.grid.measures:
            if m.start_beat < start or m.end_beat > end:
                continue
            twin = song.grid.measure_at(m.start_beat + lag)
            if twin.start_beat != m.start_beat + lag or twin.beats != m.beats:
                off_bar.append([_bar(song, m), _bar(song, twin), m.start_beat + lag - twin.start_beat])
            first, second = _reading(song, m.start_beat, m.beats), _reading(song, m.start_beat + lag, m.beats)
            total += 1
            if _moved(first, semitones) == _moved(second, 0):
                same += 1
                continue
            row = {"bars": [_bar(song, m), _bar(song, twin)], "chords": [_text(first), _text(second)]}
            if audio:
                fits = [_fit(song, audio, first, m.start_beat, m.beats, 0)
                        + _fit(song, audio, first, m.start_beat + lag, m.beats, semitones),
                        _fit(song, audio, second, m.start_beat, m.beats, -semitones)
                        + _fit(song, audio, second, m.start_beat + lag, m.beats, 0)]
                row["fit"] = [round(f / 2, 2) for f in fits]
                gap = (fits[0] - fits[1]) / 2
                row["better"] = None if abs(gap) < CLEAR_MARGIN else row["bars"][0 if gap > 0 else 1]
            chords.append(row)
        number = lambda beat: _bar(song, song.grid.measure_at(beat))
        passages.append({"bars": [number(start), number(end - 1)], "again_at": [number(start + lag), number(end - 1 + lag)],
                         "semitones": semitones, "bar_lines_off": off_bar, "chords_differ": chords})
    return {"bars_with_same_chords": round(same / total, 2) if total else None, "passages": passages}


def flags(result):
    shifted = [f"{a} and {b} ({off} beats)" for p in result["passages"] for a, b, off in p["bar_lines_off"][:1]]
    return [f"A repeated passage falls on other beats of the bar, from bars: {', '.join(shifted[:6])}"] if shifted else []
