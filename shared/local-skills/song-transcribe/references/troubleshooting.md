# Troubleshooting

Find the symptom, run the check, then apply the fix. Work from the top: a wrong grid causes most of the rows under it. Case numbers refer to `case-studies.md`.

| Symptom | Check | Fix | Case |
|---|---|---|---|
| Tempo is half or double the published BPM | `tempo_bpm`, `beat_grid.candidates` | `"grid": {"beat_scale": 2}` or `0.5` | |
| Everything is syncopated | `beat_contrast` of the chosen grid (below 1 = off-beats) | Rerun the `beats` and `stems` steps if either is missing; the build then picks the grid by drum audio | 1 |
| Every phrase starts a beat late or early | Chorus entries and chord changes against beat 1; `backbeat_on_2_and_4` | `"grid": {"downbeat_shift": N}`. A 2-beat shift does not change the backbeat count, so use the chord changes | 1 |
| Odd bars in a steady song | `meters` flag, `beat_grid.fixed_click`, `repeats.passages[].bar_lines_off` | Fix the grid, not the bars. If a bar really is short, the repeat shows which one: move it with `bar_lengths`. Report it | 2, 17 |
| The highlight and the sound part after a jump | `media/mix.mp3` is at a constant bitrate | Rebuild; `viewer.copy_media` re-encodes the mix | 20 |
| One part highlights the wrong bar | Its long rests; `mapBars` in `assets/viewer.js` | Compare each lit bar with the time, in every view | 21 |
| A chord vanished near an edit | The chart in `final.prev` against the new one | Set it again with `set_chord` | 19 |
| Two choruses with different chords or bar lines | `repeats.passages` | `set_chord` or `copy_chords` from the bar named in `better`; section marks on the paired bars | 18 |
| Section marks or keys a few bars off | Whether the grid changed since `edits.json` was written | Re-place the bar numbers | 11 |
| Melody gate fails | `melody_source`, then `melody_vs_singing.worst_bars` and `melody_check.json` | Source is SheetSage2: run the `game` step. Otherwise fix the worst bars | 3, 4 |
| A section is flagged by the second tracker | `melody_second_tracker.sections`, that section's rows in `melody_check.json` | Fix notes with a clear sung median (low `spread`). Report fast glides as unresolved | 8 |
| Leap over an octave | The note's row in `melody_check.json` | Sung: keep. An octave off: `transpose_lead`. No row and no voice: `delete_lead_notes` | 7 |
| Dotted 16ths, 16th ties, tiny rests | `melody_rhythm.beats`, `onset_lag_beats` | Check the grid first, then the rhythm rules in `build-rules.md` | 6 |
| A page full of triplets | `melody_rhythm.triplets` above about 0.03 | Suspect the grid. A real shuffle or 12/8 song needs its own meter decision; no such song has been tested | 6 |
| Chords early or late, or over beat 2, 3 or 4 | `chord_timing` windows marked `misplaced`, `chord_change_beats`, and the page itself | `sheetsage2_drift_s.reference` must be `bass audio` (needs the `stems` step). If one section is still off, move its chords with `set_chord` | 5, 14 |
| Instrument parts late against the melody | `muscriptor_offset_s` is missing or null | Run the `stems` step; the build measures the delay on the drum and bass audio | 14 |
| Many ledger lines, or a part no player could play | `parts[].range`, the off-staff flag, and which part rests in those bars | `move_part_notes` to the right player; the range rule then hands low notes to the bass | 16 |
| Odd augmented or diminished chord names | The chord that follows | Rename by where it resolves, with `set_chord` | 15 |
| Low bass match that no shift improves | `chord_timing` window: `best` is also low | The chords are wrong: `set_chord` from the bass part | 9 |
| Three or four chords in a bar | The bass part in that bar | `set_chord`, with `"delete"` for the extra ones | 9 |
| Many accidentals in one section | `melody_key_fit`, `out_of_key_chords` | `set_key` from the section's first bar | 10 |
| A bar of one repeated note marked (inst.) | `melody.fill_phrases` | `delete_lead_notes` for that bar | |
| SheetSage2 stops before the song ends | `sheetsage2_coverage_s` flag | Rerun the `sheetsage2` step | |
| Title cut or blank | Title flag | Rebuild on a fresh runtime so the font installs | 12 |
| A rebuild prints `WORSE` | Which measure, and what changed since `final.prev` | Keep it only with a reason you can state; report it either way | 5, 9 |
| Colab upload, download or `exec` hangs | `colab-gpu` skill, Commands | Remote calls stop after 90 s, restart the kernel and retry by themselves; uploads already there are kept. If a build outlives its command, collect it with `remote_build.py JOB --session S --fetch`. Otherwise send smaller files | 13 |
