from music21 import key, pitch

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "D-", "D", "E-", "E", "F", "G-", "G", "A-", "A", "B-", "B"]


def parse_key(label):
    """'Eb:major' / 'C#:minor' -> music21 Key; None for unknown labels."""
    label = label.strip()
    if ":" not in label:
        return None
    tonic, mode = label.split(":", 1)
    mode = "minor" if mode.startswith("min") else "major"
    tonic = tonic.replace("b", "-")
    return key.Key(tonic.lower() if mode == "minor" else tonic, mode)


def spell(midi, k):
    """Key-aware spelling: diatonic names from the key, chromatic notes follow the key's side."""
    pc = midi % 12
    names = {p.pitchClass: p.name for p in k.getScale().getPitches("C4", "B4")}
    if pc in names:
        name = names[pc]
    elif k.mode == "minor" and (k.tonic.pitchClass + 11) % 12 == pc:
        name = pitch.Pitch(k.tonic.name).transpose("-m2").name
    else:
        name = (SHARP_NAMES if k.sharps > 0 else FLAT_NAMES)[pc]
    p = pitch.Pitch(name + "4")
    p.octave += (midi - p.midi) // 12
    return p


def pc_name(pc, k, borrowed_flat=False):
    diatonic = {p.pitchClass for p in k.getScale().getPitches("C4", "B4")}
    if borrowed_flat and pc not in diatonic:
        return FLAT_NAMES[pc].replace("-", "b")
    return spell(60 + pc, k).name.replace("-", "b")


def key_label(k):
    return f"{k.tonic.name.replace('-', 'b')} {k.mode}"


def key_sequence(keys):
    out = []
    for k in keys:
        label = key_label(k)
        if not out or out[-1] != label:
            out.append(label)
    return out
