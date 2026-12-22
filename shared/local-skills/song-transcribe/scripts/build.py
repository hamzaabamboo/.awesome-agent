# /// script
# requires-python = ">=3.11"
# dependencies = ["music21==10.5.2", "pretty_midi==0.2.10", "setuptools<81", "numpy>=2", "librosa>=0.11"]
# ///
import argparse
import json
import shutil
import subprocess
from pathlib import Path

import audit
import checks
import curation
import evidence
import harmony
import musicxml_fix
import numpy as np
import playable
import repeats
import scores
import stem_sync
import viewer
import vocal_align
import vocal_onsets
from drums import DrumEvidence, beat_this_rows, complete_beats
from grid import BeatGrid, choose, midi_rows, sheetsage_rows
from keys import key_sequence
from sources import SheetSage, game_notes, muscriptor_midi, muscriptor_tracks, shifted
from vocal_pitch import track_f0

MIN_MELODY_MATCH = 0.85
MIN_CLICK_SHARE = 0.85
MSCORE = shutil.which("mscore") or "/Applications/MuseScore 4.app/Contents/MacOS/mscore"


def audio_duration(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def load_edits(path):
    return json.loads(Path(path).read_text()) if path and Path(path).exists() else {}


def bass_notes(tracks):
    return sorted(n for t in tracks if t.program in scores.BASS_PROGRAMS and not t.is_drum for n in t.notes)


def written_melody(song):
    seconds = lambda beat: song.grid.seconds_at_beat(float(beat))
    return [(seconds(e.start), seconds(e.end), e.pitches[0], 0) for e in song.vocal]


def drum_hits(tracks):
    return np.array(sorted(n[0] for t in tracks if t.is_drum for n in t.notes if n[2] in (35, 36, 38, 40)))


def add_checks(rep, song, raw, bass_audio):
    track = checks.second_pitch_track(raw)
    sections = [(song.grid.seconds_at_beat(float(song.grid.measures[i].start_beat)), label)
                for i, label in song.sections]
    second = checks.melody_by_section(written_melody(song), track, sections) if track else None
    timing = checks.chord_timing([(song.grid.seconds_at_beat(float(b)), c) for b, c in song.chords],
                                 float(song.grid.times[-1]), bass_audio)
    rep["melody_second_tracker"], rep["chord_timing"] = second, timing
    rep["flags"] += checks.flags(second, timing)


def add_audio_chords(rep, song, audio):
    """Beside each chord the melody does not support: how it fits the recording, and the chords that fit best."""
    seconds = lambda beat: song.grid.seconds_at_beat(float(beat))
    starts = [b for b, _ in song.chords] + [song.grid.measures[-1].end_beat]
    spans = {float(b): (seconds(b), seconds(end), c) for (b, c), end in zip(song.chords, starts[1:])}
    for row in rep["weak_chord_spans"]:
        start, end, chord = spans[row["beat"]]
        row["audio_fit"], row["audio_best"] = round(audio.score(chord, start, end), 2), audio.best(start, end)


def sheetsage_drift(ss, sung, bass_audio):
    """SheetSage2's clock drifts against the recording. Its chords are lined up with the separated bass audio; the
    sung melody is the fallback when there is no bass stem, and says nothing where nobody sings."""
    if bass_audio:
        return stem_sync.drift([(a, b, c.bass_pc) for a, b, c in ss.chords() if not c.is_rest], bass_audio), "bass audio"
    return vocal_align.drift_against(ss.melody("vocal"), sung), "vocal"


def chord_chart(song):
    bar_of = (lambda m: m.index) if song.grid.measures[0].pickup else (lambda m: m.index + 1)
    sections = dict(song.sections)
    bars = []
    for m in song.grid.measures:
        chords = [{"beat": float(b - m.start_beat) + 1, "symbol": c.symbol}
                  for b, c in song.chords if m.start_beat <= b < m.end_beat]
        bars.append({"bar": bar_of(m), "section": sections.get(m.index), "chords": chords,
                     "start": float(song.grid.times[m.start_beat]),
                     "end": float(song.grid.times[min(m.end_beat, len(song.grid.times) - 1)])})
    held = None
    for b in bars:
        if b["chords"] and b["chords"][0]["beat"] == 1:
            held = b["chords"][-1]["symbol"]
        else:
            b["held"] = held
            held = b["chords"][-1]["symbol"] if b["chords"] else held
    return bars


def chart_markdown(song, bars):
    lines = [f"# {song.title}", "", f"Key: {' → '.join(key_sequence(song.key_by_measure))}  "
             f"Tempo: {song.grid.tempo:.0f}", ""]
    row = []
    for b in bars:
        if b["section"]:
            if row:
                lines.append("| " + " | ".join(row) + " |")
                row = []
            lines += ["", f"## {b['section']} (bar {b['bar']})"]
        cell = " ".join(c["symbol"] for c in b["chords"]) or "%"
        row.append(cell)
        if len(row) == 4:
            lines.append("| " + " | ".join(row) + " |")
            row = []
    if row:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines) + "\n"


def render_pdfs(files, pdf_dir):
    pdf_dir.mkdir(parents=True, exist_ok=True)
    job = [{"in": str(f), "out": str(pdf_dir / (f.stem + ".pdf"))} for f in files]
    job_path = pdf_dir / "mscore-job.json"
    job_path.write_text(json.dumps(job))
    result = subprocess.run([MSCORE, "-j", str(job_path)], capture_output=True, text=True)
    job_path.unlink()
    missing = [j["out"] for j in job if not Path(j["out"]).exists()]
    if missing:
        raise SystemExit(f"MuseScore failed for {missing}\n{result.stderr[-2000:]}")


def main():
    parser = argparse.ArgumentParser(description="Build lead sheet, parts, chord chart and viewer from model output")
    parser.add_argument("raw", type=Path, help="directory downloaded by run_remote.py")
    parser.add_argument("out", type=Path)
    parser.add_argument("--audio", type=Path, required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--edits", type=Path, help="curation edits JSON")
    parser.add_argument("--known-bpm", type=float)
    parser.add_argument("--no-pdf", action="store_true")
    args = parser.parse_args()

    edits = load_edits(args.edits)
    grid_edits = dict(edits.get("grid") or {})
    bar_lengths = grid_edits.pop("bar_lengths", None)
    ss = SheetSage(args.raw / "out" / "sheetsage2")
    sung = game_notes(args.raw)
    mus = args.raw / "out" / "muscriptor"
    tracks = muscriptor_tracks(mus) if mus.exists() else []
    stems = args.raw / "out" / "stems"
    drum_stem, bass_stem, vocals, other_stem = (next(stems.glob(f"{name}.*"), None)
                                                for name in ("drums", "bass", "vocals", "other"))
    drum_cues = DrumEvidence(drum_stem) if drum_stem else None
    bass_audio = stem_sync.BassStem(bass_stem) if bass_stem else None
    offset = stem_sync.transcription_offset(bass_notes(tracks), drum_hits(tracks), bass_audio, drum_cues)
    tracks = shifted(tracks, offset or 0.0)
    drift, drift_reference = sheetsage_drift(ss, sung, bass_audio)
    moved = (lambda rows: [(a + drift(a), b + drift(b), *rest) for a, b, *rest in rows]) if drift else (lambda rows: rows)
    chord_rows = moved(ss.chords())
    changes = [a for i, (a, _, c) in enumerate(chord_rows) if i == 0 or c.symbol != chord_rows[i - 1][2].symbol]
    duration = audio_duration(args.audio)
    clip = lambda rows: [r for r in rows if r[0] <= duration + 2]
    candidates = [("sheetsage2", BeatGrid.from_rows(clip(sheetsage_rows(ss.root)), edits=grid_edits,
                                                    chord_times=changes))]
    if mus.exists():
        moved_beats = [(t + (offset or 0.0), *rest) for t, *rest in midi_rows(muscriptor_midi(mus))]
        candidates.append(("muscriptor", BeatGrid.from_rows(clip(moved_beats), edits=grid_edits,
                                                            chord_times=changes)))
    tracked, click = beat_this_rows(args.raw), None
    if tracked and drum_cues:
        beats = [r[0] for r in BeatGrid.sanitize([(t, 0, 4, 4) for t in complete_beats(tracked[0], duration)])]
        rows = drum_cues.bar_rows(beats, tracked[1], break_cost=30.0)
        candidates.append(("beat_this", BeatGrid.from_rows(rows, edits=grid_edits, repair=False)))
        times, click_bpm, held = drum_cues.steady_click(beats, duration)
        click = {"tempo": round(click_bpm, 2), "drums_on_it": round(held, 2)}
        if held >= MIN_CLICK_SHARE:
            rows = drum_cues.bar_rows(times, tracked[1], break_cost=30.0)
            candidates.append(("click", BeatGrid.from_rows(rows, edits=grid_edits, repair=False)))
    grid, grid_choice = choose(candidates, drum_hits(tracks), args.known_bpm, drum_cues)
    if bar_lengths:
        grid = grid.with_bar_lengths(bar_lengths)
    f0 = track_f0(vocals, args.raw / "vocal_f0_v2.json") if vocals else None
    melody, retimed, snapped = (sung, None, None) if sung else (ss.melody("vocal"), None, None)
    if sung and f0:
        melody, snapped = vocal_align.snap_to_sung(sung, f0[0], f0[1])
    if vocals and not sung:
        melody, share = vocal_onsets.retime(melody, vocal_onsets.detect(vocals, args.raw / "vocal_onsets.json"))
        retimed = round(share, 2)
    song = scores.SongModel(grid, moved(ss.keys()), chord_rows, moved(ss.sections()), melody,
                            moved(ss.melody("instrumental")), tracks, args.title, f0=f0, retimed=retimed)
    applied = curation.apply(song, args.edits)
    reassigned = playable.fit_to_instruments(song)
    song.end_at_last_note()
    song.respell_chords()

    out = args.out
    score_dir = out / "score"
    (score_dir / "parts").mkdir(parents=True, exist_ok=True)
    written = {"lead_sheet": score_dir / "lead_sheet.musicxml", "full_score": score_dir / "full_score.musicxml"}
    scores.lead_sheet(song).write("musicxml", fp=written["lead_sheet"])
    scores.full_score(song).write("musicxml", fp=written["full_score"])
    for info in song.parts:
        path = score_dir / "parts" / f"{viewer.slug(info['name'])}.musicxml"
        scores.part_score(song, info).write("musicxml", fp=path)
        written[f"part:{info['name']}"] = path

    bars = chord_chart(song)
    (out / "chords.json").write_text(json.dumps(bars, indent=1, ensure_ascii=False))
    (out / "chords.md").write_text(chart_markdown(song, bars))
    (out / "evidence.md").write_text(evidence.markdown(evidence.bar_table(bars, args.raw, args.audio)))
    rep = audit.report(song, args.known_bpm)
    rep["applied_edits"] = applied
    rep["beat_grid"] = {"chosen": grid.source, "candidates": grid_choice, "fixed_click": click}
    if drum_cues:
        windows = drum_cues.backbeat_windows([(t, p, 4, 4) for t, p in zip(grid.times, grid.beat_ids)])
        rep["beat_grid"]["backbeat_on_2_and_4"] = f"{sum(windows)}/{len(windows)} windows of 16 bars"
    covered = ss.coverage_end()
    rep["sheetsage2_coverage_s"] = [round(covered, 1), round(duration, 1)]
    if covered < duration - 15:
        rep["flags"].append(f"SheetSage2 output stops at {covered:.0f} s of {duration:.0f} s: rerun it (melody and chords missing after)")
    rep["vocal_octave_check"] = song.octave_check
    rep["muscriptor_offset_s"] = None if offset is None else round(offset, 2)
    if tracks and offset is None:
        rep["flags"].append("no bass or drum stem: the timing of the instrument parts and chords is unverified")
    rep["melody_source"] = "GAME (vocal stem)" if sung else "SheetSage2"
    if f0:
        on_page = written_melody(song)
        rep["melody_vs_singing"] = {"sheetsage2_raw": vocal_align.accuracy(ss.melody("vocal"), f0[0], f0[1]),
                                    "melody_notes_before_quantize": vocal_align.accuracy(melody, f0[0], f0[1]),
                                    "written_melody": vocal_align.accuracy(on_page, f0[0], f0[1]),
                                    "written_note_cores": vocal_align.core_accuracy(on_page, f0[0], f0[1]),
                                    "notes_snapped_to_sung_pitch": snapped}
        number = (lambda m: m.index) if grid.measures[0].pickup else (lambda m: m.index + 1)
        note_rows = [{"bar": number(grid.measure_at(grid.beat_position(c["start"]))), **c}
                  for c in vocal_align.note_checks(on_page, f0[0], f0[1])]
        (out / "melody_check.json").write_text(json.dumps(note_rows, indent=0))
        rep["melody_vs_singing"]["worst_bars"] = vocal_align.worst_bars(note_rows)
        match = rep["melody_vs_singing"]["written_note_cores"]
        if match is not None and match < MIN_MELODY_MATCH:
            rep["flags"].append(f"The middle of the written notes matches the sung pitch on only {match:.0%} of the "
                                f"singing (needs {MIN_MELODY_MATCH:.0%}): the melody is wrong, fix the source before curating")
    if drift:
        rep["sheetsage2_drift_s"] = {"reference": drift_reference,
                                     "every_30_s": [round(drift(t), 2) for t in np.arange(0, duration, 30)]}
    if song.octave_check is None:
        rep["flags"].append("no vocal stem: melody octave unverified")
    rep["notes_outside_instrument_range"] = reassigned
    for name, bars in playable.off_staff(song).items():
        rep["flags"].append(f"{name} has notes more than five ledger lines off its staff, first in bars "
                            f"{', '.join(str(b) for b in bars)}: give them to the right player")
    add_checks(rep, song, args.raw, bass_audio)
    audio = harmony.HarmonyAudio(bass_audio, other_stem) if bass_audio and other_stem else None
    rep["repeats"] = repeats.compare(song, audio)
    rep["flags"] += repeats.flags(rep["repeats"])
    if audio:
        add_audio_chords(rep, song, audio)

    for name, path in written.items():
        musicxml_fix.fix(path)
        if name.startswith("part:"):
            musicxml_fix.multimeasure_rests(path)
    if not args.no_pdf:
        render_pdfs(list(written.values()), out / "pdf")
        checks.page_images(out / "pdf", out / "pages")
        cut = checks.pdfs_missing_title(out / "pdf", song.title)
        wide = checks.wide_titles([p["name"] for p in song.parts], song.title)
        if wide:
            rep["flags"].append(f"Title wider than the page, shorten the part name: {', '.join(wide)}")
        if cut:
            rep["flags"].append(f"Title not printed in full in: {', '.join(cut)}")
    (out / "report.json").write_text(json.dumps(rep, indent=1, ensure_ascii=False, default=str))

    viewer.write(out, song, written, rep, bars, args.raw, args.audio)
    print(json.dumps({"out": str(out), "flags": rep["flags"], "parts": [p["name"] for p in song.parts]},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
