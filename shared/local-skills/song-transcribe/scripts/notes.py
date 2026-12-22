from chords import Chord


def _bars(op):
    first, last = op.get("from_bar"), op.get("to_bar")
    if first is None:
        return f"Up to bar {last}" if last is not None else "Whole song"
    if last is None:
        return f"From bar {first}"
    return f"Bar {first}" if first == last else f"Bars {first} to {last}"


def _set_chord(op):
    place = f"Bar {op['bar']}, beat {op.get('beat', 1)}"
    if op.get("chord") in (None, "delete"):
        return f"{place}: chord removed"
    return f"{place}: {Chord.parse(op['chord']).symbol}"


def _set_section(op):
    return f"Bar {op['bar']}: {op['label']}" if op.get("label") else f"Bar {op['bar']}: section mark removed"


DESCRIBE = {
    "set_title": lambda op: f"Title: {op['title']}",
    "set_section": _set_section,
    "clear_sections": lambda op: "Automatic section marks replaced",
    "set_key": lambda op: f"{_bars(op)}: {op['key'].replace(':', ' ')}",
    "set_chord": _set_chord,
    "copy_chords": lambda op: f"{_bars(op)}: chords copied from bar {op['source_bar']}",
    "transpose_lead": lambda op: f"{_bars(op)}: melody moved {op['semitones']:+d} semitones",
    "delete_lead_notes": lambda op: f"{_bars(op)}: melody notes removed",
    "rename_part": lambda op: f"{op['part']} renamed {op['name']}",
    "drop_part": lambda op: f"{op['part']} left out",
    "merge_parts": lambda op: f"{', '.join(op['parts'])} merged into {op.get('name', op['parts'][0])}",
    "move_part_notes": lambda op: f"{_bars(op)}: {op['part']} given to {op['to']}",
    "transpose_part": lambda op: f"{op['part']} moved {op['semitones']:+d} semitones",
    "set_part_kind": lambda op: f"{op['part']} written as {op['kind']}",
    "reorder_parts": lambda op: f"Part order: {', '.join(op['order'])}",
}


def markdown(report):
    """The transcriber's notes for one song: open questions, checks and corrections. Kept beside the scores and out
    of the viewer, which is for playing."""
    percent = lambda x: "not measured" if x is None else f"{x:.0%}"
    melody, bass = report.get("melody_vs_singing") or {}, report.get("bass_root_agreement") or {}
    checks = [("Tempo", f"{report['tempo_bpm']:g} BPM"), ("Bars", report["bars"]),
              ("Melody on the sung pitch", percent(melody.get("written_note_cores"))),
              ("Melody in the written key", percent(report.get("melody_key_fit"))),
              ("Melody fits the chord", percent(report.get("chord_melody_fit"))),
              ("Bass fits the chord", percent(bass.get("chord_tone")))]
    octave = report.get("vocal_octave_check")
    if octave and octave.get("of_notes"):
        checks.append(("Notes checked against the singing", f"{octave['checked']} of {octave['of_notes']}"))
    lines = [f"# {report['title']}", "", "## To check by ear", "", *[f"- {flag}" for flag in report["flags"] or ["Nothing"]],
             "", "## Checks", "", "| Check | Result |", "|---|---|", *[f"| {name} | {value} |" for name, value in checks],
             "", "## Parts", "", "| Part | Plays in |", "|---|---|",
             *[f"| {part['name']} | {percent(part['active_bar_share'])} of bars |" for part in report["parts"]],
             "", "## Corrections", "", *[f"- {DESCRIBE[op['op']](op)}" for op in report["applied_edits"]]]
    return "\n".join(lines) + "\n"
