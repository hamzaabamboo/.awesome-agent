# Case studies

Defects found in real songs, written so the same check works on any song. Open the case that `references/troubleshooting.md` points to. Numbers come from the `report.json` of each build.

Songs: **A** しゅがぴゅあ (200 BPM, E and G major, 188 bars), **B** スターチス (178 BPM, D, B and C major, 139 bars), **C** What is my LIFE? (176 BPM published, F# major, 218 bars).

All three are J-pop at 176-200 BPM in 4/4. Ballads, swing, 6/8 and songs without drums are untested: the thresholds and the drum-based grid checks may not hold there, so check those pages against the evidence before trusting a clean report.

## 1. Every note sits on the off-beat

- **Seen:** song C read as if everything were syncopated.
- **Check:** `beat_grid.candidates[].beat_contrast`, the drum energy on the beats over the energy between them. Below 1 means the grid is on the off-beats.
- **Found:** MuScriptor's grid had the right tempo (176.0) and contrast 0.42. SheetSage2's had 1.05 at 200 BPM, the wrong tempo. Beat This! had 2.36 at 176.5.
- **Cause:** the chooser had trusted drum MIDI from the same model as the grid, so both carried the same offset.
- **Fix:** score every grid on the separated drum audio.
- **Lesson:** never check a model's output against another output of the same model. A matching BPM does not prove the phase.

## 2. Odd 3/4 bars scattered through a 4/4 song

- **Seen:** three 3/4 bars in A and four in B.
- **Check:** `meters`, and whether each odd bar falls where the arrangement breaks or at a random place.
- **Found:** the grid drifted, and a dropped beat hid the drift. With the drum-checked grid, B went from 181.8 to 176.5 BPM with no odd bars, and A kept one (bar 106).
- **Fix:** replace the grid. Editing bars one by one hides the cause.
- **Later:** C's two odd bars were tracking slips and are gone, and A's short bar was in the wrong place. See case 17.

## 3. The page looks clean and the melody is wrong

- **Seen:** B and C shipped with 0 or 1 flags, good engraving and a working viewer. The tune was wrong.
- **Check:** `melody_vs_singing`, the written pitch against the pitch sung on the vocal stem.
- **Found:** SheetSage2's melody matched 36% / 43% / 36% of the sung frames (A / B / C). `stem_pitch_agreement` had been 0.40 / 0.54 / 0.36 in the earlier reports and no flag was raised on it.
- **Fix:** take the melody from GAME on the vocal stem. Note cores then matched 83% / 88% / 90%.
- **Lesson:** rendering and playback prove the file opens. Only a comparison with the recording proves the notes. A low number in a report needs a flag, or it will be skipped.

## 4. The score stays low after the notes are fixed

- **Seen:** correcting every note moved the whole-note match by only 0.01, leaving it at 0.7-0.8.
- **Check:** split each note into its slides and its middle half.
- **Found:** slides into and out of a note match no written pitch, so the measure counted singing style as error.
- **Fix:** score the middle half (`written_note_cores`). The 0.85 threshold was set before the new measure was run.
- **Lesson:** change a measure only when you can show what it counts wrongly, and fix its threshold before you see the new result.

## 5. Chords sit left or right of the music

- **Seen:** A's chords were early in the intro and wandered later on.
- **Check:** `chord_timing`, and `sheetsage2_drift_s`.
- **Found:** the chord clock was aligned to the singing. Where nobody sings there is nothing to align to, so the intro landed about 2 s early.
- **First fix, wrong:** align the chords to the transcribed bass part. Bass on the chord's bass note rose 0.47 -> 0.75 (A), 0.47 -> 0.64 (B), 0.70 -> 0.88 (C), but melody notes fitting their chord fell by 0.02-0.04 in all three. That drop was the warning, and it was reported as a cost instead of investigated. See case 14.
- **Fix:** align the chords to the separated bass audio.
- **Lesson:** align to a source that covers the whole span, and that is the recording itself.

## 6. Phrases full of dotted 16ths, ties and tiny rests

- **Seen:** simple sung phrases printed as dotted-16th ties. Triplets never appeared.
- **Check:** `melody_rhythm.beats`, then the bars on the page.
- **Found:** three causes. The quantizer had no triplets. The singing model marked onsets late by 0.04-0.06 beat. At 176-200 BPM a 16th lasts under 90 ms, inside a singer's timing scatter.
- **Fix:** remove the median lag, choose 8ths, triplets or 16ths per beat, and at 140 BPM and above allow a 16th only where two notes would share an 8th. Triplet beats: 10 / 2 / 13. 16th beats: 1 / 1 / 1.
- **Tried first:** a looser triplet rule wrote 33 triplet beats in A, most of them false.
- **Lesson:** ask whether a performer could mean the rhythm at this tempo before printing it.

## 7. A very high or low note nobody sings

- **Seen:** C bar 98 had an E#5 far above its neighbours.
- **Check:** the note in `melody_check.json`. A note with too few voiced frames in its middle half has no row there.
- **Found:** no sung pitch under it. The large leaps in A bar 10 and B bar 82 do have one, so they are real.
- **Fix:** the build removes a leap over an octave only when no voice is under it (A 4 notes, C 1).
- **Lesson:** a leap flag is a question. Answer it from the pitch track before deleting or transposing.

## 8. The gate passes and a second tracker disagrees

- **Seen:** A passed at exactly 0.85.
- **Check:** `melody_second_tracker.sections` (CREPE).
- **Found:** the notes had been corrected against pYIN and scored against pYIN. CREPE gave 0.79 before and after the correction, with Intro 0.53, Hook 0.65, Bridge 0.63 and Outro 0.63.
- **Fix:** CREPE now runs on every song, and weak sections are flagged.
- **Lesson:** the data used to correct a result cannot also confirm it. Report a marginal pass as marginal.

## 9. Too many chords in a bar

- **Seen:** chorus bars in A with three or four chords.
- **Tried:** at most one chord per half bar. Bass match fell 0.75 -> 0.61 and melody fit 0.73 -> 0.69, so it was reverted.
- **Do instead:** fix single bars with `set_chord`, reading the bass part.
- **Lesson:** a tidier page can be a less correct one. Measure a simplification before keeping it.

## 10. The key changes by section

- **Seen:** one key signature for the song and many accidentals in some sections.
- **Check:** `melody_key_fit`, `out_of_key_chords`, and the sung pitch classes per section.
- **Found:** A alternates E and G major. B moves D, B, D, B, C, D, B.
- **Fix:** `set_key` with `from_bar` and `to_bar`, at the section boundary.

## 11. Edits land on the wrong bars after a rebuild

- **Seen:** section marks and keys one to four bars off after the beat grid changed.
- **Found:** edits are stored by bar number. In A, Chorus 1 moved from bar 49 to 50. In B, Last Chorus moved from 109 to 106 and Outro from 134 to 130.
- **Fix:** settle tempo, meter and bar 1 before any other edit. When the grid changes, back up `edits.json` and re-place every bar number from `evidence.md`.

## 12. The title loses its first or last character

- **Seen:** しゅがぴゅあ printed without its し, いきづらい部 without its 部. Before that, Japanese titles were blank.
- **Found:** the runtime had no Japanese font, and MuseScore's import trims some CJK characters at both ends (musescore/MuseScore#35245).
- **Fix:** install Noto Sans CJK, and wrap the title so it starts and ends in ASCII. The build checks every PDF.

## 13. The laptop crashed

- **Seen:** a kernel panic on a 16 GB Mac.
- **Found:** a singing-transcription model run locally reached 25.5 GB resident.
- **Fix:** all models, analysis and builds run on Colab.
- **Cost for scale:** the rhythm and pitch passes on three songs took 1.40 runtime hours and 0.81 compute units.

## 14. Everything agrees, and the chords still land on beat 2 or 3

- **Seen:** on the page, most chord symbols of all three songs stood over beat 2 or 3, and the bass part changed notes there too. Every number had improved.
- **Check:** `chord_change_beats`, then `muscriptor_offset_s`.
- **Found:** the transcribed instruments were late against the recording by a constant 0.26 s (A), 0.60 s (B) and 0.13 s (C). Drum and bass audio gave the same delay separately, from start to end. The chords had been aligned to that bass part, so both were late together and matched each other.
- **Fix:** measure the delay on the stems and remove it from every transcribed part, then align the chords to the bass audio. The numbers after are in `build-rules.md`.
- **Lesson:** two outputs that agree may share an error. Check at least one of them against the audio. When one measure rises and another falls, find out why before keeping the change.

## 15. An augmented chord with a strange root

- **Seen:** `G7 Ebaug | Cmaj7` in A's choruses, `D#aug` before `E7`.
- **Found:** an augmented triad has the same notes from three roots, and the model picks one of them.
- **Fix:** name it as the dominant of the next chord: `Gaug` before C, `Baug` before E.
- **Lesson:** read each odd chord by where it goes next. A chord can have the right notes and the wrong name.

## 16. A part ten ledger lines below its staff

- **Seen:** C's "Strings" part, bars 7-22, repeated a note far below the treble staff.
- **Check:** the page, each part's `range` in the report, and whether the bass rests in the same bars.
- **Found:** the transcriber put a guitar riff and the bass line together under "String ensemble". The bass part was empty in exactly those bars.
- **First fix, incomplete:** moving the bars to the guitar left the bass notes under the guitar.
- **Fix:** `move_part_notes` gives the riff to the guitar, and the instrument-range rule gives what a guitar cannot play to the bass.
- **Lesson:** instrument labels are guesses. Ask of every bar whether the named player could play it, and check all parts, not only the lead sheet.

## 17. A 5/4 bar and a 3/4 bar that cancel out

- **Seen:** C had a 5/4 bar at 98 and a 3/4 bar at 153. B printed 176.5 BPM.
- **Check:** bar starts against a constant tempo, now `beat_grid.fixed_click`.
- **Found:** all three songs sit on a fixed click (200.0, 178.01, 175.99 BPM) in every 20 s window. The beat tracker had wandered up to 1.3 beats off it in C and come back, and the bar lines absorbed the slip as two odd bars. A does lose one beat, but the two choruses compared beat by beat put it at bar 102 (`F#7`), not at 106, the first bar of the chorus.
- **Fix:** fit one tempo to the drum audio and use it when the drums hold to it. C is 4/4 throughout, B reads 178, and `bar_lengths` moved A's short bar. The first version placed the click 20 ms late in A and the melody gate fell 0.85 -> 0.82; taking the exact moment from the tracked beats restored it.
- **Lesson:** studio pop is usually on a click. Odd bars that cancel out are a tracking slip. When a grid moves, recheck the melody gate, because 20 ms matters on 150 ms notes.

## 18. The same chorus written two ways

- **Seen:** B bar 80 had E where the other choruses had A#7. Choruses 2 and 3 of A and C were marked one or two bars early.
- **Check:** `repeats.passages`.
- **Found:** the model reads each pass on its own and never compares them. At bar 80 the recording fits A#7 at 0.58 and E at 0.23. Bars with the same chords in every pass: 0.75 / 0.76 / 0.87 (A / B / C).
- **Fix:** `set_chord` from the reading the audio prefers, and section marks on the paired bars: 0.87 / 0.97 / 0.97. The rest of A is its second verse, which has a different bass line on purpose.
- **Lesson:** a song checks itself. Compare repeats before judging a chord alone, and leave a difference that the audio supports.

## 19. A chord disappears after an edit next to it

- **Seen:** A bars 26 and 180 lost their E7 and F#7 after `set_chord` deleted the chord before them.
- **Found:** equal neighbouring chords were merged after every op, so removing the chord between two E7s merged the second one away.
- **Fix:** merge once, after the last op.
- **Lesson:** after editing chords, compare the whole chart with the previous one, not only the edited bars.

## 20. The score and the sound part after a jump

- **Seen:** playing from the start stayed in time. After choosing a section or looping, the highlight ran early or late.
- **Check:** decode the audio, play it after a seek, and find where the sound really is.
- **Found:** the mix was a variable-bitrate MP3, which browsers seek by estimate: up to 1.11 s off. The stems, at a constant bitrate, were within 0.02 s.
- **Fix:** the viewer gets a constant-bitrate mix. 18 jumps landed within 0.026 s.
- **Lesson:** test sync after jumps, not only from the start, and measure the sound itself, not the player's clock.

## 21. A part highlights the wrong bar

- **Seen:** the Bass part of C lit bar 46 while bar 42 played. The lead sheet was right.
- **Found:** two causes. Verovio gives a multi-bar rest the time of one bar, or none at the start of a part. And after a jump the browser reports a time just before the bar line, so 118 of 188 chord-bar clicks in A lit the bar before.
- **Fix:** the viewer maps each drawn bar to the recording and allows 20 ms at bar lines. All 3,597 bars in 20 views are right.
- **Lesson:** check every bar of every view at its first moment, not one bar in the middle.

## Add a case

After a song, add a case when a defect was new, or when an existing fix failed. Keep it to one defect and use this shape:

```markdown
## N. What a reader sees on the page

- **Seen:** the symptom, with song and bar.
- **Check:** the report field, file or page that shows it.
- **Found:** the cause, with the numbers before.
- **Fix:** the edit or rule, with the numbers after. Name anything that got worse.
- **Lesson:** what to do on the next song.
```

Then add its symptom to `troubleshooting.md`. If the fix is a rule in the scripts, record the rule in `build-rules.md`.
