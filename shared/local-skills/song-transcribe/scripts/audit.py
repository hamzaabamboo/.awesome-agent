from keys import key_sequence
from collections import Counter
from fractions import Fraction

TENSIONS = {2, 9}
RANGES = {"Vocal": (52, 84)}


def _scale_pcs(k):
    return {p.pitchClass for p in k.getScale().getPitches("C4", "B4")}


def _bar_of(song, beat):
    m = song.grid.measure_at(beat)
    return m.index if song.grid.measures[0].pickup else m.index + 1


def key_fit(song):
    inside = total = Fraction(0)
    for e in song.lead:
        k = song.key_at(e.start)
        total += e.length
        if e.pitches[0] % 12 in _scale_pcs(k):
            inside += e.length
    return float(inside / total) if total else None


def out_of_key_bars(song, top=6):
    """Printed bar numbers with the most melody outside the key, worst first."""
    outside = {}
    for e in song.lead:
        if e.pitches[0] % 12 not in _scale_pcs(song.key_at(e.start)):
            m = song.grid.measure_at(e.start)
            bar = m.index if song.grid.measures[0].pickup else m.index + 1
            outside[bar] = outside.get(bar, 0) + e.length
    return [bar for bar, _ in sorted(outside.items(), key=lambda kv: -kv[1])[:top]]


def chord_fit(song, threshold=0.4):
    spans = list(zip(song.chords, song.chords[1:] + [(Fraction(len(song.grid.times) - 1), None)]))
    weak, scores = [], []
    for (start, chord), (end, _) in spans:
        if chord.is_rest:
            continue
        tones, total, hit = chord.pitch_classes, Fraction(0), Fraction(0)
        for e in song.lead:
            overlap = min(e.end, end) - max(e.start, start)
            if overlap <= 0:
                continue
            total += overlap
            if e.pitches[0] % 12 in tones or (e.pitches[0] - chord.root_pc) % 12 in TENSIONS:
                hit += overlap
        if total >= 1:
            score = float(hit / total)
            scores.append(score)
            if score < threshold:
                weak.append({"bar": _bar_of(song, start), "beat": float(start), "chord": chord.symbol,
                             "fit": round(score, 2)})
    return (sum(scores) / len(scores) if scores else None), weak


def chord_change_beats(song):
    """Share of chord changes on each beat of the bar. Pop harmony changes on beat 1, then 3; another beat in front
    means the chords or the bar lines are off."""
    count = Counter(int(beat - song.grid.measure_at(beat).start_beat) + 1 for beat, _ in song.chords)
    return {beat: round(n / len(song.chords), 2) for beat, n in sorted(count.items())}


def late_chord_stretches(song, bars=16):
    """First bars of the stretches whose most common beat for a chord change is not beat 1."""
    out = []
    for i in range(0, len(song.grid.measures), bars):
        part = song.grid.measures[i:i + bars]
        count = Counter(int(beat - song.grid.measure_at(beat).start_beat) + 1 for beat, _ in song.chords
                        if part[0].start_beat <= beat < part[-1].end_beat)
        if sum(count.values()) >= 6 and count[1] < max(count.values()):
            out.append(_bar_of(song, part[0].start_beat))
    return out


def out_of_key_chords(song):
    out = Counter()
    for beat, chord in song.chords:
        if not chord.is_rest and not chord.pitch_classes <= _scale_pcs(song.key_at(beat)):
            out[chord.symbol] += 1
    return dict(out.most_common())


def melody_stats(song):
    """Range and leaps are judged on the sung line; instrumental fills are reported separately."""
    vocal = song.vocal or song.lead
    pitches = [e.pitches[0] for e in vocal]
    if not pitches:
        return {"notes": 0}
    leaps = [(vocal[i + 1], abs(b - a)) for i, (a, b) in enumerate(zip(pitches, pitches[1:]))
             if abs(b - a) > 12 and vocal[i + 1].start - vocal[i].end < 2]
    lengths = Counter(str(e.length) for e in song.lead)
    per_bar = Counter(_bar_of(song, e.start) for e in song.lead)
    vocal_starts = {e.start for e in song.vocal}
    fills = [e.pitches[0] for e in song.lead if e.start not in vocal_starts]
    return {
        "notes": len(song.lead), "vocal_notes": len(pitches), "lowest": min(pitches), "highest": max(pitches),
        "range_semitones": max(pitches) - min(pitches),
        "fill_notes": len(fills), "fill_range": [min(fills), max(fills)] if fills else None,
        "fill_phrases": len(song.fill_phrases), "fill_phrases_dropped_as_repeats": song.dropped_fills,
        "leaps_over_octave": [{"bar": _bar_of(song, e.start), "interval": d} for e, d in leaps],
        "sixteenth_share": round(sum(e.length == Fraction(1, 4) for e in song.lead) / len(pitches), 2),
        "length_histogram_beats": dict(lengths.most_common(8)),
        "busiest_bars": per_bar.most_common(5),
    }


def bass_root_agreement(song, anticipation=Fraction(1)):
    """Duration-weighted share of bass notes on the chord's bass note / any chord tone.

    A note within `anticipation` beats before a chord change may belong to the next chord (pushed changes).
    """
    bass = next((p for p in song.parts if p["kind"] == "bass"), None)
    if bass is None or not song.chords:
        return None
    starts = [b for b, _ in song.chords]

    def chords_for(beat):
        import bisect
        i = bisect.bisect_right(starts, beat) - 1
        out = [song.chords[i][1]] if i >= 0 else []
        if i + 1 < len(starts) and starts[i + 1] - beat <= anticipation:
            out.append(song.chords[i + 1][1])
        return [c for c in out if not c.is_rest]

    root = tone = total = 0.0
    for e in bass["events"]:
        options = chords_for(e.start)
        if not options:
            continue
        pc, length = e.pitches[0] % 12, float(e.length)
        total += length
        root += length * any(pc == c.bass_pc for c in options)
        tone += length * any(pc in c.pitch_classes for c in options)
    return {"on_bass_note": round(root / total, 2), "chord_tone": round(tone / total, 2)} if total else None


def part_stats(song):
    total_bars = len(song.grid.measures)
    lead_onsets = {(e.start, e.pitches[0] % 12) for e in song.lead}
    rows = []
    for p in song.parts:
        bars = {_bar_of(song, e.start) for e in p["events"]}
        pitches = [x for e in p["events"] for x in e.pitches]
        doubling = sum((e.start, min(e.pitches) % 12) in lead_onsets or (e.start, max(e.pitches) % 12) in lead_onsets
                       for e in p["events"]) / max(len(p["events"]), 1)
        rows.append({"name": p["name"], "kind": p["kind"], "program": p["program"], "events": len(p["events"]),
                     "active_bar_share": round(len(bars) / total_bars, 2),
                     "range": [min(pitches), max(pitches)] if pitches else None,
                     "doubles_lead": round(doubling, 2)})
    return rows


def report(song, known_bpm=None):
    fit, weak = chord_fit(song)
    tempo = song.grid.tempo
    flags = []
    if known_bpm and not (0.97 < tempo / known_bpm < 1.03):
        flags.append(f"Tempo reads {tempo:.0f} BPM but the published tempo is {known_bpm:g}: check for half or double time")
    kf = key_fit(song)
    if kf is not None and kf < 0.85:
        bars = ", ".join(str(b) for b in sorted(out_of_key_bars(song)))
        flags.append(f"{kf:.0%} of the melody is in the written key; most notes outside it are in bars {bars}: "
                     "check those bars for a key change, blue notes or misheard pitches")
    if fit is not None and fit < 0.6:
        flags.append(f"Only {fit:.0%} of melody notes fit their chord: check the chords")
    stats = melody_stats(song)
    if stats.get("range_semitones", 0) > 26:
        flags.append(f"The melody spans {stats['range_semitones']} semitones, more than a singer's usual range: check for octave errors")
    if stats.get("leaps_over_octave"):
        flags.append(f"{len(stats['leaps_over_octave'])} melody jumps of more than an octave: likely octave errors")
    meters = Counter(f"{m.numerator}/{m.denominator}" for m in song.grid.measures if not m.pickup)
    if len(meters) > 1:
        main = meters.most_common(1)[0][0]
        number = lambda m: m.index if song.grid.measures[0].pickup else m.index + 1
        odd = [f"{number(m)} ({m.numerator}/{m.denominator})" for m in song.grid.measures
               if not m.pickup and f"{m.numerator}/{m.denominator}" != main]
        flags.append(f"Bars not in {main}: {', '.join(odd)}")
    late = late_chord_stretches(song)
    if late:
        flags.append(f"Chord changes mostly miss beat 1 in the 16 bars from: {', '.join(str(b) for b in late)}")
    parts = part_stats(song)
    for p in parts:
        if p["active_bar_share"] < 0.08:
            flags.append(f"{p['name']} plays in only {p['active_bar_share']:.0%} of bars: consider leaving the part out")
    return {
        "melody_rhythm": song.melody_rhythm,
        "title": song.title, "tempo_bpm": round(tempo, 1), "bars": len(song.grid.measures),
        "pickup": song.grid.measures[0].pickup, "meters": dict(meters),
        "keys": key_sequence(song.key_by_measure),
        "sections": [{"bar": i if song.grid.measures[0].pickup else i + 1, "label": lab} for i, lab in song.sections],
        "melody_key_fit": round(kf, 2) if kf is not None else None,
        "chord_melody_fit": round(fit, 2) if fit is not None else None,
        "weak_chord_spans": weak, "out_of_key_chords": out_of_key_chords(song),
        "chord_change_beats": chord_change_beats(song),
        "bass_root_agreement": bass_root_agreement(song),
        "melody": stats, "parts": parts, "flags": flags,
    }
