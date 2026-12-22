import json
from collections import Counter
from pathlib import Path

import numpy as np

HOP = 512
SR = 22050


def track_f0(stem_path, cache_path):
    cache_path = Path(cache_path)
    if cache_path.exists():
        data = json.loads(cache_path.read_text())
        return np.array(data["times"]), np.array(data["midi"])
    import librosa
    y, _ = librosa.load(str(stem_path), sr=SR, mono=True)
    f0, voiced, _ = librosa.pyin(y, fmin=70, fmax=1400, sr=SR, hop_length=HOP, frame_length=2048)
    times = librosa.times_like(f0, sr=SR, hop_length=HOP)
    midi = np.where(voiced, librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0)), np.nan)
    cache_path.write_text(json.dumps({"times": times.round(4).tolist(),
                                      "midi": [None if np.isnan(m) else round(float(m), 2) for m in midi]}))
    return times, midi


def _note_f0(times, midi, start, end):
    window = midi[(times >= start) & (times < end)]
    window = window[~np.isnan(window)]
    if window.size < 3:
        return None
    core = window[window.size // 4: max(window.size * 3 // 4, window.size // 4 + 1)]
    return float(np.median(window)), float(np.std(core))


def correct_octaves(lead, grid, times, midi, key_at=None, min_beats=1, max_std=0.35, max_step=2.5, max_share=0.15):
    """Global octave from the stem's f0, then per-note octave slips and stable pitch errors."""
    midi = np.array([np.nan if m is None else m for m in midi], dtype=float)
    pairs = []
    for e in lead:
        found = _note_f0(times, midi, grid.seconds_at_beat(float(e.start)), grid.seconds_at_beat(float(e.end)))
        if found is not None:
            pairs.append((e, *found))
    if not pairs:
        return {"checked": 0}
    shifts = Counter(round((f0 - e.pitches[0]) / 12) for e, f0, _ in pairs)
    global_shift = shifts.most_common(1)[0][0]
    for e in lead:
        e.pitches = [p + 12 * global_shift for p in e.pitches]
    order = {id(e): i for i, e in enumerate(lead)}

    def context(e, radius=4):
        i = order[id(e)]
        near = [n.pitches[0] for n in lead[max(0, i - radius):i] + lead[i + 1:i + 1 + radius]]
        return float(np.median(near)) if near else e.pitches[0]

    slips, candidates, disagree = 0, [], 0
    for e, f0, std in pairs:
        diff = f0 - e.pitches[0]
        moved = e.pitches[0] + 12 * round(diff / 12)
        if abs(abs(diff) - 12) < 1.0 and std < max_std and abs(moved - context(e)) < abs(e.pitches[0] - context(e)):
            e.pitches = [p + 12 * round(diff / 12) for p in e.pitches]
            slips += 1
            diff = f0 - e.pitches[0]
        if abs(diff) < 0.75:
            continue
        target = round(f0)
        in_key = key_at is None or target % 12 in {p.pitchClass for p in key_at(e.start).getScale().getPitches("C4", "B4")}
        if e.length >= min_beats and std < max_std and abs(diff) <= max_step and in_key:
            candidates.append((e, target))
        elif abs(diff) > 1.5:
            disagree += 1
    agreement = sum(abs(f0 - e.pitches[0]) < 0.75 for e, f0, _ in pairs) / len(pairs)
    trusted = len(candidates) <= max_share * len(pairs)
    fixed = []
    if trusted:
        for e, target in candidates:
            fixed.append({"beat": float(e.start), "from": e.pitches[0], "to": target})
            e.pitches = [target]
    return {"checked": len(pairs), "of_notes": len(lead), "global_octave_shift": global_shift,
            "per_note_octave_fixes": slips, "stem_pitch_agreement": round(agreement, 2),
            "pitch_fixes_from_f0": len(fixed), "pitch_fix_candidates": len(candidates),
            "pitch_fixes_trusted": trusted, "unresolved_pitch_disagreements": disagree, "fixes": fixed}
