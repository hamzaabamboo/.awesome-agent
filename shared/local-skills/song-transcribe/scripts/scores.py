import copy
from collections import Counter
from dataclasses import replace
from fractions import Fraction

from music21 import bar, chord, expressions, harmony, metadata, note, stream

import events as ev
import notation as nt
import vocal_align
from keys import SHARP_NAMES, parse_key, pc_name
from vocal_pitch import correct_octaves

KEYBOARD_PROGRAMS = set(range(0, 8)) | set(range(16, 24))
VOICE_PROGRAMS = {52, 53, 54, 85, 91}
BASS_PROGRAMS = set(range(32, 40))
BASS_CEILING = 67
FAST_TEMPO = 140
SECTION_NAMES = {"intro": "Intro", "verse": "Verse", "chorus": "Chorus", "bridge": "Bridge", "outro": "Outro",
                 "inst": "Interlude", "solo": "Solo", "pre-chorus": "Pre-Chorus", "prechorus": "Pre-Chorus",
                 "break": "Break", "end": "End"}


LEADING_TONE_QUALITIES = {"dim", "dim7", "hdim7"}


def is_tune(phrase):
    """A fill worth printing in the lead: three or more pitches, none taking over half the notes. Pedal notes and
    riff repeats read as a wall of one note above the chords."""
    pitches = [e.pitches[0] for e in phrase]
    return len(set(pitches)) >= 3 and Counter(pitches).most_common(1)[0][1] <= len(pitches) / 2


def resolve_augmented(chords):
    """An augmented triad has the same notes from three roots, so a model's root is arbitrary. Name it as the
    dominant of the chord it moves to when one of the three is that dominant: G+ before C, not Eb+."""
    out = []
    for (beat, chord), (_, after) in zip(chords, chords[1:] + [(None, None)]):
        if chord.quality == "aug" and not chord.bass and after and not after.is_rest:
            dominant = (after.root_pc + 7) % 12
            if dominant in chord.pitch_classes:
                chord = replace(chord, root=SHARP_NAMES[dominant])
        out.append((beat, chord))
    return out


def chords_on_bass(chords, bass, downbeats, reach=2):
    """Move each chord change to the beat where the bass arrives on its bass note, when that is within `reach`
    beats and keeps the chords in order. The players change together; the model's change can be a beat or two off.
    A chord already on beat 1 stays: a syncopated bass that rests there would pull it off."""
    arrivals = [(b.start, b.pitches[0] % 12) for a, b in zip([None] + bass[:-1], bass)
                if a is None or a.pitches[0] % 12 != b.pitches[0] % 12]
    out = []
    for i, (beat, chord) in enumerate(chords):
        floor = out[-1][0] if out else Fraction(-1)
        ceiling = chords[i + 1][0] if i + 1 < len(chords) else beat + reach + 1
        near = [] if chord.is_rest or beat in downbeats else [Fraction(int(at + Fraction(1, 2))) for at, pc in arrivals
                                         if pc == chord.bass_pc and abs(at - beat) <= reach]
        near = [at for at in near if floor < at < ceiling]
        out.append((min(near, key=lambda at: abs(at - beat)) if near else beat, chord))
    return out


def is_voice(track):
    return not track.is_drum and (track.program in VOICE_PROGRAMS or "voice" in track.name.lower())


class SongModel:
    """Everything the score builders need, on one beat grid."""

    def __init__(self, grid, key_rows, chord_rows, section_rows, vocal, instrumental, tracks, title, f0=None, retimed=None):
        self.grid, self.title = grid, title
        self.key_by_measure = self._keys(key_rows)
        self.chords = self._chords(chord_rows)
        self.sections = self._sections(section_rows)
        fast = grid.tempo >= FAST_TEMPO
        sung, rhythm = ev.rhythm(vocal, grid, fast)
        self.vocal = ev.drop_short_isolated(ev.monophonic(sung))
        fills = ev.quantize_notes(instrumental, grid, division=2) if fast else ev.rhythm(instrumental, grid)[0]
        self.instrumental = ev.drop_short_isolated(ev.monophonic(fills))
        self.melody_rhythm = {"retimed_to_vocal": retimed, **rhythm,
                              "sixteenths": round(ev.sixteenth_share(self.vocal), 2),
                              "triplets": round(ev.triplet_share(self.vocal), 2)}
        self.octave_check = correct_octaves(self.vocal, grid, *f0, key_at=self.key_at) if f0 else None
        if f0:
            self.octave_check["written_notes_snapped_to_sung_pitch"] = vocal_align.snap_written(self.vocal, grid, *f0)
            self.vocal, self.octave_check["unsung_leaps_removed"] = vocal_align.drop_unsung_leaps(self.vocal, grid, *f0)
        self.lead = self._lead()
        self.parts = [self._part(t) for t in tracks if not is_voice(t)]
        bass = next((p["events"] for p in self.parts if p["kind"] == "bass"), None)
        if bass:
            self.chords = chords_on_bass(self.chords, bass, {m.start_beat for m in grid.measures})

    def _keys(self, rows):
        out = []
        for m in self.grid.measures:
            t = self.grid.seconds_at_beat(m.start_beat + m.beats / 2)
            label = next((lab for a, b, lab in rows if a <= t < b), rows[-1][2] if rows else "C:major")
            out.append(parse_key(label))
        for i in range(1, len(out) - 1):
            if out[i - 1].sharps == out[i + 1].sharps != out[i].sharps:
                out[i] = out[i - 1]
        return out

    def key_at(self, beat):
        return self.key_by_measure[self.grid.measure_at(beat).index]

    def end_at_last_note(self):
        """Drop the silent bars after the last note of any part, so every score and the chord chart end together."""
        last = max((e.end for events in [self.lead, *(p["events"] for p in self.parts)] for e in events), default=None)
        if last is None:
            return
        kept = [m for m in self.grid.measures if m.start_beat < last]
        self.grid.measures = kept
        self.chords = [(b, c) for b, c in self.chords if b < kept[-1].end_beat]
        self.sections = [(i, label) for i, label in self.sections if i <= kept[-1].index]
        self.key_by_measure = self.key_by_measure[:len(kept)]

    def respell_chords(self):
        if self.chords and self.chords[0][1].is_rest:
            self.chords = self.chords[1:]
        self.chords = resolve_augmented(self.chords)
        self.chords = [(b, c.respelled(lambda pc, k=self.key_at(b), flat=c.quality not in LEADING_TONE_QUALITIES:
                                       pc_name(pc, k, flat))) for b, c in self.chords]

    def _chords(self, rows):
        snapped = {}
        for start, _end, chord in rows:
            beat = Fraction(round(self.grid.beat_position(start)))
            if beat >= 0:
                snapped[beat] = chord
        merged = []
        for beat, chord in sorted(snapped.items()):
            if not merged or merged[-1][1].symbol != chord.symbol:
                merged.append((beat, chord))
        return merged

    def _sections(self, rows):
        starts = [self.grid.times[m.start_beat] for m in self.grid.measures]
        counts, out, last = {}, [], None
        for start, _end, label in rows:
            index = min(range(len(starts)), key=lambda i: abs(starts[i] - start))
            name = SECTION_NAMES.get(label.lower(), label.title())
            if name == last or any(i == index for i, _ in out):
                continue
            counts[name] = counts.get(name, 0) + 1
            out.append((index, name))
            last = name
        totals = {n: c for n, c in counts.items()}
        seen = {}
        labelled = []
        for index, name in out:
            seen[name] = seen.get(name, 0) + 1
            labelled.append((index, f"{name} {seen[name]}" if totals[name] > 1 and name not in ("Intro", "Outro") else name))
        return labelled

    def _lead(self):
        busy = [(e.start - 2, e.end + 2) for e in self.vocal]
        fills = [e for e in self.instrumental if not any(a < e.end and e.start < b for a, b in busy)]
        self.fill_phrases, self.dropped_fills = [], 0
        if self.vocal and fills:
            vocal_mid = sorted(e.pitches[0] for e in self.vocal)[len(self.vocal) // 2]
            moved = []
            for phrase in ev.phrases(fills):
                if not is_tune(phrase):
                    self.dropped_fills += 1
                    continue
                mid = sorted(e.pitches[0] for e in phrase)[len(phrase) // 2]
                shift = 12 * round((vocal_mid - mid) / 12)
                moved += [ev.Event(e.start, e.end, [p + shift for p in e.pitches], e.velocity) for e in phrase]
                self.fill_phrases.append(phrase[0].start)
            fills = moved
        return ev.monophonic(self.vocal + fills)

    def _part(self, track):
        rhythm_division = 2 if self.grid.tempo >= FAST_TEMPO else None
        quantized = ev.quantize_notes(track.notes, self.grid)
        if track.is_drum or track.program in BASS_PROGRAMS:
            quantized = ev.quantize_notes(track.notes, self.grid, division=rhythm_division)
        if track.is_drum:
            return {"name": track.name, "kind": "drums", "program": None, "events": ev.chordal(quantized)}
        if track.program in BASS_PROGRAMS:
            low = [e for e in quantized if e.pitches[0] <= BASS_CEILING]
            return {"name": track.name, "kind": "bass", "program": track.program,
                    "events": ev.fold_octaves(ev.drop_short_isolated(ev.monophonic(low, lowest=True)))}
        line = ev.chordal(quantized)
        polyphony = sum(len(e.pitches) for e in line) / max(len(line), 1)
        kind = "keyboard" if track.program in KEYBOARD_PROGRAMS and polyphony > 1.2 else \
            "chordal" if polyphony > 1.15 else "melodic"
        if kind == "melodic":
            events = ev.drop_short_isolated(ev.monophonic(quantized))
        else:
            events = ev.quantize_notes(track.notes, self.grid, division=2)
        return {"name": track.name, "kind": kind, "program": track.program, "events": events}


def _decorate_lead(part, song, with_chords=True, fills=False):
    nt.add_tempo(part, song.grid.tempo)
    if fills:
        nt.add_texts(part, [(beat, "(inst.)") for beat in getattr(song, "fill_phrases", [])], song.grid)
    nt.add_sections(part, song.sections, song.grid)
    if with_chords:
        nt.add_chord_symbols(part, song.chords, song.grid)


def lead_part(song, name="Melody"):
    part = nt.new_part(name, name[:3] + ".", program=0)
    nt.build_measures(part, song.lead, song.grid, song.key_at, first_clef=nt.best_clef(song.lead))
    _decorate_lead(part, song, fills=True)
    return part


def instrument_staves(song, part_info):
    name, kind, events = part_info["name"], part_info["kind"], part_info["events"]
    abbreviation = name[:4] + "."
    if kind == "keyboard":
        upper, lower = ev.split_by_pitch(events, 60)
        upper, lower = ev.reduction(upper, keep_top=4), ev.reduction(lower, keep_bottom=2)
        rh = nt.new_part(name, abbreviation, part_info["program"], cls=stream.PartStaff)
        lh = nt.new_part(name, abbreviation, part_info["program"], cls=stream.PartStaff)
        nt.build_measures(rh, upper, song.grid, song.key_at, first_clef=nt.best_clef(upper or events) if upper else None)
        nt.build_measures(lh, lower, song.grid, song.key_at, first_clef=nt.best_clef(lower) if lower else None)
        return [rh, lh], nt.staff_group([rh, lh], name, abbreviation)
    drums = kind == "drums"
    if kind == "chordal":
        events = ev.reduction(events, keep_top=4)
    part = nt.new_part(name, abbreviation, part_info["program"], drums=drums)
    nt.build_measures(part, events, song.grid, song.key_at, drums=drums,
                      first_clef=nt.best_clef(events, drums, bass=kind == "bass", program=part_info["program"]))
    return [part], None


def _score(song, subtitle):
    score = stream.Score()
    md = metadata.Metadata()
    md.title = md.movementName = f'{subtitle} \u2013 "{song.title}"'
    md.composer = " "
    score.insert(0, md)
    return score


def lead_sheet(song):
    score = _score(song, "Lead sheet")
    score.insert(0, trim_tail(lead_part(song)))
    return score


def trim_tail(part):
    """Drop the silent bars after the last note, so the lead sheet ends where the music does."""
    measures = list(part.getElementsByClass(stream.Measure))
    silent = lambda m: not any(isinstance(x, expressions.RehearsalMark)
                               or (isinstance(x, harmony.ChordSymbol) and not isinstance(x, harmony.NoChord))
                               or isinstance(x, (note.Note, chord.Chord)) and not isinstance(x, harmony.ChordSymbol)
                               for x in m.recurse())
    while len(measures) > 1 and silent(measures[-1]) and silent(measures[-2]):
        part.remove(measures.pop())
    measures[-1].rightBarline = bar.Barline("final")
    return part


def full_score(song):
    score = _score(song, "Full score")
    score.insert(0, lead_part(song, "Vocal"))
    for info in song.parts:
        staves, group = instrument_staves(song, info)
        for staff in staves:
            score.insert(0, staff)
        if group is not None:
            score.insert(0, group)
    return score


def part_score(song, info):
    score = _score(song, info["name"])
    staves, group = instrument_staves(song, info)
    _decorate_lead(staves[0], song, with_chords=info["kind"] != "drums")
    for staff in staves:
        score.insert(0, staff)
    if group is not None:
        score.insert(0, group)
    return score


def clone(score):
    return copy.deepcopy(score)
