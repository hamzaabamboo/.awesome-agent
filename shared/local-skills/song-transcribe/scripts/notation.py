import math
from fractions import Fraction

from music21 import (bar, chord, clef, expressions, harmony, instrument, layout, meter, note,
                     stream, tempo, tie)

from keys import spell

ON_BEAT_LENGTHS = [Fraction(x) for x in ("4", "3", "2", "3/2", "1", "3/4", "2/3", "1/2", "1/3", "1/4")]

DRUM_MAP = {
    35: ("F4", "normal", "Kick"), 36: ("F4", "normal", "Kick"),
    37: ("C5", "x", "Side stick"), 38: ("C5", "normal", "Snare"), 40: ("C5", "normal", "Snare"),
    39: ("C5", "x", "Clap"), 41: ("A4", "normal", "Floor tom"), 43: ("A4", "normal", "Floor tom"),
    45: ("D5", "normal", "Mid tom"), 47: ("D5", "normal", "Mid tom"), 48: ("E5", "normal", "High tom"),
    50: ("E5", "normal", "High tom"), 42: ("G5", "x", "Hi-hat"), 44: ("D4", "x", "Pedal hi-hat"),
    46: ("G5", "circle-x", "Open hi-hat"), 49: ("A5", "x", "Crash"), 57: ("A5", "x", "Crash"),
    51: ("F5", "x", "Ride"), 59: ("F5", "x", "Ride"), 53: ("F5", "diamond", "Ride bell"),
    55: ("B5", "x", "Splash"), 52: ("B5", "x", "China"), 54: ("G5", "triangle", "Tambourine"),
    56: ("E5", "triangle", "Cowbell"),
}


def _triplet(x):
    return x.denominator % 3 == 0


def allowed_length(start, length, numerator):
    for c in ON_BEAT_LENGTHS:
        if c > length or start + c > numerator:
            continue
        if c.denominator != 1 and _triplet(c) != _triplet(length):
            continue
        if c >= 2 and start % 2 and numerator != 3:
            continue
        if c in (3, 4) and start != 0:
            continue
        if numerator == 4 and start < 2 < start + c and start != 0:
            continue
        return c
    return length


def syncopated_length(start, length, numerator):
    """Off-beat 8th in 4/4: a quarter or dotted quarter may sound through the beat inside its half bar."""
    if numerator != 4 or start.denominator != 2:
        return None
    half_end = (start // 2 + 1) * 2
    return next((c for c in (Fraction(3, 2), Fraction(1)) if c <= length and start + c <= half_end), None)


def readable_pieces(start, end, numerator, sounding=False):
    pieces, s = [], start
    while s < end:
        synco = syncopated_length(s, end - s, numerator) if sounding else None
        if synco:
            e = s + synco
        elif s.denominator != 1:
            e = min(end, Fraction(math.ceil(s)))
        else:
            e = s + allowed_length(s, end - s, numerator)
        pieces.append((s, e))
        s = e
    return pieces


def _element(pitches, ql, k, drums):
    if pitches is None:
        return note.Rest(quarterLength=ql)
    if drums:
        hits = []
        for p in sorted(set(pitches)):
            step, head, _ = DRUM_MAP.get(p, ("C5", "x", "Perc"))
            u = note.Unpitched(displayName=step, quarterLength=ql)
            u.notehead = head
            u.stemDirection = "up"
            hits.append(u)
        return hits[0] if len(hits) == 1 else _unpitched_chord(hits, ql)
    spelled = [spell(p, k) for p in sorted(set(pitches))]
    if len(spelled) == 1:
        return note.Note(spelled[0], quarterLength=ql)
    return chord.Chord(spelled, quarterLength=ql)


def _unpitched_chord(hits, ql):
    from music21 import percussion
    pc = percussion.PercussionChord(hits)
    pc.quarterLength = ql
    return pc


def _fill_measure(m, events, start_beat, numerator, qpb, k, drums):
    cursor = Fraction(0)
    timeline = []
    for e in events:
        a, b = max(e.start - start_beat, Fraction(0)), min(e.end - start_beat, Fraction(numerator))
        if b <= a or a < cursor:
            continue
        if a > cursor:
            timeline.append((cursor, a, None))
        timeline.append((a, b, e.pitches))
        cursor = b
    if cursor < numerator:
        timeline.append((cursor, Fraction(numerator), None))
    for a, b, pitches in timeline:
        pieces = readable_pieces(a, b, numerator, sounding=pitches is not None)
        for i, (pa, pb) in enumerate(pieces):
            el = _element(pitches, (pb - pa) * qpb, k, drums)
            if pitches is not None and len(pieces) > 1:
                el.tie = tie.Tie("start" if i == 0 else "stop" if i == len(pieces) - 1 else "continue")
            m.insert(pa * qpb, el)


def _events_in(events, a, b):
    return [e for e in events if e.start < b and e.end > a]


def _carry_over(events, a):
    """Events that started before this measure continue into it as tied-in pieces."""
    out = []
    for e in events:
        if e.start < a < e.end:
            out.append(type(e)(a, e.end, e.pitches, e.velocity))
        elif e.start >= a:
            out.append(e)
    return out


def build_measures(part, events, grid, keys, *, drums=False, first_clef=None):
    qpb = grid.quarters_per_beat
    prev_key, prev_ts = None, None
    meters = []
    for m_info in grid.measures:
        number = m_info.index if grid.measures[0].pickup else m_info.index + 1
        m = stream.Measure(number=number)
        k = keys(m_info.start_beat)
        if not drums and (prev_key is None or k.sharps != prev_key.sharps):
            m.insert(0, k)
            prev_key = k
        ts = (m_info.numerator if not m_info.pickup else grid.measures[min(1, len(grid.measures) - 1)].numerator,
              m_info.denominator)
        if ts != prev_ts:
            m.insert(0, meter.TimeSignature(f"{ts[0]}/{ts[1]}"))
            prev_ts = ts
        span = _carry_over(_events_in(events, m_info.start_beat, m_info.end_beat), m_info.start_beat)
        _fill_measure(m, span, m_info.start_beat, m_info.beats, qpb, k, drums)
        if m_info.pickup:
            m.paddingLeft = float((ts[0] - m_info.beats) * qpb)
        if first_clef is not None and m_info.index == 0:
            m.insert(0, first_clef)
        part.append(m)
        meters.append((m, ts))
    _tie_across_barlines(part, events, grid)
    if not drums:
        for m, ts in meters:
            beam_half_bars(m, *ts)
    return part


def beam_half_bars(m, numerator, denominator):
    """Beams per beat; in 4/4 a half bar of four plain 8ths takes one beam (Gould, Behind Bars)."""
    elements = list(m.notesAndRests)
    for el, beams in zip(elements, meter.TimeSignature(f"{numerator}/{denominator}").getBeams(elements)):
        if not el.isRest:
            el.beams = beams if beams is not None else type(el.beams)()
    if (numerator, denominator) != (4, 4):
        return
    for half in (0, 2):
        group = [el for el in m.notesAndRests if half <= el.offset < half + 2]
        if len(group) == 4 and all(el.isNote or el.isChord for el in group) and all(el.quarterLength == 0.5 for el in group):
            for i, el in enumerate(group):
                el.beams.beamsList = []
                el.beams.fill("eighth", type="start" if i == 0 else "stop" if i == 3 else "continue")
    m.streamStatus.beams = True


def _tie_across_barlines(part, events, grid):
    crossing = {m.end_beat for m in grid.measures if any(e.start < m.end_beat < e.end for e in events)}
    measures = list(part.getElementsByClass(stream.Measure))
    for m_info, m in zip(grid.measures, measures):
        if m_info.end_beat not in crossing:
            continue
        sounding = [n for n in m.notes]
        if sounding:
            last = sounding[-1]
            last.tie = tie.Tie("continue" if last.tie and last.tie.type in ("stop", "continue") else "start")
    for m_info, m in zip(grid.measures, measures):
        if m_info.start_beat in crossing:
            first = next(iter(m.notes), None)
            if first is not None:
                first.tie = tie.Tie("continue" if first.tie and first.tie.type in ("start", "continue") else "stop")


def add_chord_symbols(part, chord_rows, grid):
    measures = list(part.getElementsByClass(stream.Measure))
    qpb = grid.quarters_per_beat
    last = None
    for beat, c in chord_rows:
        if c.symbol == last:
            continue
        last = c.symbol
        m_info = grid.measure_at(beat)
        m = measures[m_info.index]
        offset = float((beat - m_info.start_beat) * qpb)
        sym = harmony.NoChord() if c.is_rest else harmony.ChordSymbol(c.figure)
        if not c.is_rest:
            sym.chordKindStr = c.kind_text
        m.insert(offset, sym)


def add_texts(part, rows, grid):
    measures = list(part.getElementsByClass(stream.Measure))
    qpb = grid.quarters_per_beat
    for beat, text in rows:
        m_info = grid.measure_at(beat)
        te = expressions.TextExpression(text)
        te.style.fontStyle = "italic"
        measures[m_info.index].insert(float((beat - m_info.start_beat) * qpb), te)


def add_sections(part, section_rows, grid):
    measures = list(part.getElementsByClass(stream.Measure))
    for measure_index, label in section_rows:
        m = measures[measure_index]
        m.insert(0, expressions.RehearsalMark(label))
        if measure_index > 0:
            measures[measure_index - 1].rightBarline = bar.Barline("double")


def add_tempo(part, bpm):
    first = next(iter(part.getElementsByClass(stream.Measure)))
    first.insert(0, tempo.MetronomeMark(number=round(bpm), referent=note.Note(type="quarter")))


def new_part(name, abbreviation, program=None, drums=False, cls=stream.Part):
    part = cls(id=name)
    inst = instrument.UnpitchedPercussion() if drums else instrument.Instrument()
    inst.partName, inst.partAbbreviation = name, abbreviation
    if program is not None and not drums:
        inst.midiProgram = program
    if drums:
        inst.midiChannel = 9
    part.insert(0, inst)
    part.partName = name
    return part


def staff_group(staves, name, abbreviation):
    return layout.StaffGroup(staves, name=name, abbreviation=abbreviation, symbol="brace")


GUITARS = set(range(24, 32))


def best_clef(events, drums=False, bass=False, program=None):
    if drums:
        return clef.PercussionClef()
    if bass:
        return clef.Bass8vbClef()
    if program in GUITARS:
        return clef.Treble8vbClef()
    pitches = sorted(p for e in events for p in e.pitches)
    if not pitches:
        return clef.TrebleClef()
    median = pitches[len(pitches) // 2]
    if median >= 60:
        return clef.TrebleClef()
    if median >= 52:
        return clef.Treble8vbClef()
    return clef.BassClef()
