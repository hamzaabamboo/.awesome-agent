---
name: song-transcribe
description: Transcribe a recorded song (J-pop, anime, idol, pop, ballad, any mixed recording) into readable sheet music - lead sheet with melody and chord symbols, chord chart, instrument parts, full score, PDFs, MusicXML and a synced browser viewer - with models on Colab and the agent curating the result until it makes musical sense. Use when the user wants a song, YouTube link or audio file turned into sheet music, a lead sheet, melody line, chords, parts, tabs, a score, or "transcribe this song".
---

# Song transcribe

Turn a recording into music a musician can read. The models produce a draft; you are the curator. Nothing ships until the curation gate below passes on the rendered pages you looked at yourself.

## Pipeline

| Stage | Tool | Where |
|---|---|---|
| Chords, keys, sections, instrumental fills | SheetSage2 (`m-a-p/SheetSage2`, CC BY-NC 4.0) | Colab |
| Instrument parts (36 instrument groups, drums) | MuScriptor large (`muscriptor/muscriptor`, CC BY-NC 4.0) | Colab |
| Stems (vocals, drums, bass, other) | Demucs `htdemucs_ft` | Colab |
| Sung notes (the melody) | GAME (`openvpi/GAME`, CC BY-NC-SA 4.0) on the vocal stem | Colab |
| Beats and downbeats | Beat This! | Colab |
| Second pitch track, to check the melody | CREPE on the vocal stem | Colab |
| Pitch evidence, grid, quantizing, notation, audit, edits | `scripts/build.py` and its modules | Colab |
| Engraving and page images | MuseScore 4.7.8, poppler, `assets/engraving.mss` | Colab in a build; `scripts/engrave.py` on the Mac for a redraw |
| Viewer, library | `assets/viewer.*`, `scripts/viewer.py`, `scripts/library.py` + Verovio 6.5.0 | Colab in a build; on the Mac for a redraw |

Colab is for the models and for `build.py`, which analyses audio. Take a runtime for those only, and stop it as soon as the results are down. A change to the pages or the viewer needs no runtime: run `scripts/engrave.py FINAL...` (PDFs, about 5 s per song), then `scripts/library.py LIBRARY FINAL...`, on the Mac.

Weights are non-commercial: personal use only. SheetSage2 and MuScriptor are gated on Hugging Face; the token lives in `~/.cache/huggingface/token` and `run_remote.py` uploads it to the runtime and deletes it there.

Measured on a T4 (2026-12-21): setup 87 s once per runtime, SheetSage2 about 65-90 s per song (fp32; T4 has no native bf16), MuScriptor large about 1.9x song length, Demucs about 80 s.

## Steps

Do them in order. Each step ends at its **Done when** line. Tell the user which step you are on.

`ROOT` is the project's output folder. `S` is one Colab session name, `song-transcribe-<job>`, used for every step. Follow the `colab-gpu` skill for runtime rules and the compute-unit ledger.

### 1. Get the song

Find the official upload (artist channel, label, lyric video) and pull the audio with `yt-dlp -f bestaudio -x --audio-format mp3 --audio-quality 0`, or use the file the user gave. Look up the published BPM, length and title spelling (label pages, streaming metadata). Register it:

```bash
python3 scripts/new_song.py ROOT NAME SONG.mp3 --title "Song / Artist" --known-bpm 176
```

**Done when** the audio length matches the published length, and `ROOT/build-job.json` lists the song. Leave out `--known-bpm` if no source publishes one.

### 2. Run the models

```bash
python3 scripts/run_remote.py SONG.mp3 ROOT/NAME/raw --session S --keep
```

Default steps: `sheetsage2,muscriptor,stems,game,beats,crepe`. The output directory must be empty. To rerun some, pass `--steps` and a fresh directory, then copy its `out/<step>` into the song's `raw/out/`; `game` and `crepe` accept `--vocals STEM`.

**Done when** it prints `failed steps: none`.

### 3. Build

```bash
python3 scripts/remote_build.py ROOT/build-job.json --session S --keep
```

This builds every song in the job and replaces the library. Each `final/` gets `report.json`, `melody_check.json`, `chords.md`, `evidence.md`, `score/`, `pdf/`, `pages/*.png` and `viewer/`. The replaced build moves to `final.prev`.

**Done when** `final/report.json` and `final/pages/` are new for every song.

### 4. Settle the grid

Do curation items 1 and 2 below, then rebuild. Read `beat_grid.fixed_click` (tempo, and the share of 20 s windows where the drums sit on it) and `repeats.passages[].bar_lines_off`: a repeated passage that starts on another beat means a bar line is wrong between the two. Edits are stored by bar number, so every later edit depends on this one.

**Done when** tempo matches the published BPM, the chosen grid's `beat_contrast` is above 1 and within 5% of the best candidate (the fixed click is kept on a near tie), chorus entries land on beat 1, and no repeated passage has `bar_lines_off`, unless a real break explains it.

### 5. Curate

Work through curation items 3 to 8 and write `ROOT/NAME/edits.json`. For any symptom, look it up in `references/troubleshooting.md` first: it gives the check, the fix and the worked case.

**Done when** every flag, every `weak_chord_spans` entry and every page has been handled.

### 6. Rebuild and compare

Run step 3 again. It prints every quality measure before and after. A line marked `WORSE` needs a reason you can state, or a revert. Repeat steps 5 and 6 until the gate passes.

**Done when** the gate below passes on the latest build.

### 7. Open it as the user will

Open `LIBRARY/index.html` from `file://` in the browser. For each song, in the lead sheet, the chords, the full score and every part: play highlights the right bar, also right after choosing a section and while looping. Speed, muting and free scrolling work during playback, and the download links open. Check a laptop and a phone width.

**Done when** every song in the job has been opened and played.

### 8. Close out

Stop the runtime (`colab stop -s S`, then the ledger snapshot). Add a case to `references/case-studies.md` for any new kind of defect, using the template at its end. Then report.

**Done when** `colab sessions` no longer lists `S` and the report is sent.

## References

- `references/troubleshooting.md`: symptom, check, fix. Open it whenever a flag or a page looks wrong.
- `references/case-studies.md`: worked defects with numbers before and after. Open the case the table names, and read all the lessons before changing a script.
- `references/build-rules.md`: each automatic rule, its measurement and rejected alternatives. Open it before changing a script or overriding a rule.

## Curation: you are the musician

Read `report.json`, `chords.md` and `evidence.md`, then look at every image in `final/pages/`: the lead sheet, the full score and each part.

Check each item against the evidence, not against the model's confidence:

1. **Tempo and feel.** `tempo_bpm` vs the published BPM. A ratio of 0.5 or 2 means half/double time: fix with `"grid": {"beat_scale": 2}` or `0.5`. MuScriptor writes its own tempo into its MIDI; agreement between the two is evidence.
2. **Bar lines.** The song's hits (chorus entry, first vocal note of a phrase, chord changes) should land on beat 1. If every phrase starts one beat late, use `"grid": {"downbeat_shift": 1}`. If the meter itself is wrong (3/4 ballad, 6/8), use `"beats_per_bar"`. A short bar printed in the wrong place moves with `"bar_lengths": {"102": 3, "106": 4}`; keep the sum the same.
3. **Key.** `melody_key_fit` below 0.85 or many `out_of_key_chords` means a wrong key or a modulation (J-pop often modulates up a semitone or whole tone for the last chorus): fix with `set_key` from the bar where it changes.
4. **Sections.** SheetSage2 labels are often wrong. Name them the way the song is built: Intro, Verse (A-melo), Pre-Chorus (B-melo), Chorus (sabi), Interlude, Bridge, Last Chorus, Outro. Decide from `evidence.md` (per bar: chords, vocal activity share from pYIN, mix/drums/bass loudness in dB): the vocal enters where `vocal` rises from ~0, choruses are the loudest repeated blocks whose chord loop and melody recur, interludes have no vocal, and the last chorus is often modulated or doubled. Put every repeat of a section on the bar where `repeats.passages` pairs it with the first one, so Chorus 2 starts where Chorus 1 does musically. Then use `set_section`.
5. **Chords.** Start with `repeats.passages[].chords_differ`: the same passage read two ways, each reading scored on the recording in both places (`fit`). Where `better` names a bar, write its chord in the other one with `set_chord`, or a whole stretch with `copy_chords`. Where it is null, keep the reading most repeats share, or leave both. Then look at the page: symbols should stand over beat 1, or beats 1 and 3. Every `weak_chord_spans` entry is a bar where the melody does not support the chord. `audio_fit` and `audio_best` show how the printed chord and the best plain chords fit the bass and accompaniment stems: when the printed chord leads there, the melody note is a tension, so keep the chord. Otherwise decide from the bass part (`bass_root_agreement`: duration-weighted share on the chord's bass note and on chord tones, counting pushed changes up to a beat early), the piano reduction and the harmonic function in the key whether the chord or the melody is wrong. Chord timing flags mean the chords are early or late there, so check the drift before editing single chords. Fix a wrong chord, or a bar with more chord changes than the bass supports, with `set_chord`. Prefer the simpler common function (IV, V, vi, ii, iii, bVII, secondary dominants) when evidence is split.
6. **Melody.** Range should suit the singer (`melody.lowest/highest`). Leaps over an octave are almost always octave errors: `transpose_lead` that span. Notes the voice does not sing (`unresolved_pitch_disagreements`) are candidates for `delete_lead_notes`. Start with `melody_vs_singing.worst_bars` and look those bars up in `melody_check.json` (sung median, spread and match per written note). `melody_second_tracker.sections` names the sections an independent tracker disagrees with.
7. **Parts.** Every bar must be playable on the named instrument. The build gives notes below an instrument's range to the bass and flags parts far off their staff. Look for bars given to the wrong player, such as a guitar riff in "Strings" (`move_part_notes`). Drop parts that play in under 8% of bars or only add noise, merge doubled parts (`merge_parts`), give each a real name (`rename_part`: "Synth pad", "Electric guitar (clean)", "Strings"), order them score-style (`reorder_parts`: woodwinds, brass, keys, guitars, bass, drums, strings).
8. **Read it.** Each page must be something a player could sight-read: no clusters of tied 16ths in accompaniment, no 16th rests or 16th ties inside sung phrases, triplets under a bracket, no bar of one repeated fill note, no clef thrash, chord symbols above the right beats, rehearsal marks at section starts, and the title printed in full (Japanese included).

The gate passes only when all of these hold:

- `melody_vs_singing.written_note_cores` is at least 0.85. This flag can only be fixed, never explained away. It scores the middle half of each note, because slides into and out of a note miss any written pitch.
- Every other flag in `report.json` is resolved, or explained to the user with its bar number or section.
- You looked at every page after the last rebuild.
- The viewer plays from `file://` with the notes highlighting. Flags, checks and other internal findings stay out of it; they belong in `Transcription notes.md`.

You cannot hear the audio. Say so, and name what is unconfirmed by ear.

## edits.json

```json
{
  "grid": {"beat_scale": 1, "downbeat_shift": 0, "beats_per_bar": 4, "bar_lengths": {"102": 3, "106": 4}},
  "ops": [
    {"op": "set_title", "title": "しゅがぴゅあ"},
    {"op": "set_key", "from_bar": 61, "key": "E:major"},
    {"op": "clear_sections"},
    {"op": "set_section", "bar": 9, "label": "Verse 1"},
    {"op": "set_section", "bar": 5, "label": null},
    {"op": "set_chord", "bar": 12, "beat": 3, "chord": "A:min7"},
    {"op": "set_chord", "bar": 12, "beat": 4, "chord": "delete"},
    {"op": "copy_chords", "from_bar": 80, "to_bar": 86, "source_bar": 40},
    {"op": "transpose_lead", "from_bar": 40, "to_bar": 44, "semitones": -12},
    {"op": "delete_lead_notes", "from_bar": 70, "to_bar": 70},
    {"op": "rename_part", "part": "synth lead", "name": "Synth lead"},
    {"op": "drop_part", "part": "electric bass"},
    {"op": "merge_parts", "parts": ["violin", "viola"], "name": "Strings"},
    {"op": "move_part_notes", "part": "Strings", "to": "Electric guitar", "from_bar": 1, "to_bar": 24},
    {"op": "set_part_kind", "part": "Strings", "kind": "chordal"},
    {"op": "transpose_part", "part": "Strings", "semitones": 12},
    {"op": "reorder_parts", "order": ["Strings", "acoustic piano", "drums"]}
  ]
}
```

Chord labels use Harte syntax: `root:quality[/bass]`, qualities `maj min dim aug 7 maj7 min7 dim7 hdim7 minmaj7 sus2 sus4 sus4(b7) maj6 min6`, bass as degree (`/3`, `/b7`) or note (`/E`). Bars are the printed bar numbers. Ops run in order; equal neighbouring chords are merged once, after the last op. Every applied op is listed in `report.json` and, in words, in the song folder's `Transcription notes.md`. A new op needs a line in `scripts/notes.py`.

## Report to the user

Link `LIBRARY/index.html` once (each song folder holds `Viewer.html`, `PDF/`, `MusicXML/`, `Chords.md` and `Transcription notes.md`), then per song: give tempo/key/bars, the curation edits you made and why (one line each), the measures that got worse, and any defect you could not resolve with its bar number. Report Colab CU spent and runtime hours per the `colab-gpu` skill.
