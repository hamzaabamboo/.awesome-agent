import json
from pathlib import Path

import librosa
import numpy as np

SR, HOP = 22050, 256


def detect(vocal_stem, cache):
    """Note onsets on the separated vocal track (spectral flux, backtracked to the attack)."""
    cache = Path(cache)
    if cache.exists():
        return np.array(json.loads(cache.read_text()))
    y, _ = librosa.load(vocal_stem, sr=SR, mono=True)
    onsets = librosa.onset.onset_detect(y=y, sr=SR, hop_length=HOP, units="time", backtrack=True)
    cache.write_text(json.dumps([float(t) for t in onsets]))
    return np.asarray(onsets)


def retime(notes, onsets, reach=0.12, min_length=0.05):
    """Move each note start to the nearest sung onset within `reach` seconds; the melody model times notes on its own
    beat grid, the vocal track times them as sung. Returns the notes and the share that moved."""
    if not len(onsets) or not notes:
        return list(notes), 0.0
    out, moved = [], 0
    for start, end, pitch, velocity in notes:
        i = int(np.clip(np.searchsorted(onsets, start), 1, len(onsets) - 1))
        nearest = onsets[i] if abs(onsets[i] - start) < abs(onsets[i - 1] - start) else onsets[i - 1]
        if abs(nearest - start) <= reach:
            start, moved = float(nearest), moved + 1
        out.append((start, max(end, start + min_length), pitch, velocity))
    return out, moved / len(notes)
