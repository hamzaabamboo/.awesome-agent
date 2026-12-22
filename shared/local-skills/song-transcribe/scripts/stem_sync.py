import librosa
import numpy as np

SR, HOP = 22050, 256
FPS = SR / HOP
REACH_S = 1.5


class BassStem:
    """Which pitch classes sound in the separated bass audio over time: the clock everything harmonic is checked on."""

    def __init__(self, stem):
        y, _ = librosa.load(stem, sr=SR, mono=True)
        chroma = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP, fmin=librosa.note_to_hz("C1"), n_octaves=4)
        loud = librosa.feature.rms(y=y, hop_length=HOP)[0][:chroma.shape[1]]
        heard = loud > 0.05 * np.percentile(loud, 95)
        self.share = np.where(heard, chroma / (chroma.sum(0) + 1e-6), 0.0)

    def agreement(self, spans, shift=0.0, begin=0.0, end=float("inf")):
        """Mean share of the bass audio on the given pitch class under the (start, end, pitch class) spans, with
        the spans moved by `shift` seconds. None when they cover under a second."""
        total = frames = 0.0
        for start, stop, pc in spans:
            a, b = max(start, begin) + shift, min(stop, end) + shift
            i, j = max(0, int(a * FPS)), min(self.share.shape[1], int(b * FPS))
            if j > i:
                total += float(self.share[pc, i:j].sum())
                frames += j - i
        return total / frames if frames >= FPS else None


def _standard(curve):
    curve = np.array(curve, dtype=float)
    return (curve - curve.mean()) / (curve.std() or 1)


def transcription_offset(bass_notes, drum_onsets, bass=None, drums=None):
    """Seconds to add to a transcription's times so they match the recording: one constant for the whole song.
    The bass audio settles which beat, the drum audio the exact moment. None without either stem."""
    lags = np.arange(-int(REACH_S * FPS), int(REACH_S * FPS) + 1) / FPS
    curves = []
    if bass and bass_notes:
        spans = [(s, e, p % 12) for s, e, p, _ in bass_notes]
        curves.append(_standard([bass.agreement(spans, lag) or 0.0 for lag in lags]))
    if drums and len(drum_onsets):
        onsets = np.asarray(drum_onsets)
        curves.append(_standard([drums.at(drums.both, onsets + lag, reach=1).mean() for lag in lags]))
    return float(lags[int(np.argmax(sum(curves)))]) if curves else None


def drift(spans, bass, reach=3.0, step=0.05, jump_cost=0.1):
    """Shift over time that lines chord bass notes up with the bass audio, for a source whose clock wanders.
    Viterbi over shifts: a chord gains the bass share it gets under the shifted span, times its length up to 2 s;
    changing the shift costs `jump_cost` per second, and the clock is taken to start on time, so a stretch without
    bass keeps the shift around it. `spans` is a list of (start, end, pitch class). Returns a function of time."""
    spans = sorted(spans)
    if not spans:
        return None
    shifts = np.round(np.arange(-reach, reach + step / 2, step), 3)
    summed = np.concatenate([np.zeros((12, 1)), np.cumsum(bass.share, axis=1)], axis=1)
    last = bass.share.shape[1]
    gain = np.zeros((len(spans), len(shifts)))
    for i, (start, end, pc) in enumerate(spans):
        a = np.clip(((start + shifts) * FPS).astype(int), 0, last)
        b = np.clip(((end + shifts) * FPS).astype(int), 0, last)
        gain[i] = (summed[pc, b] - summed[pc, a]) / np.maximum(b - a, 1) * min(end - start, 2.0)
    jump = jump_cost * np.abs(shifts[:, None] - shifts[None, :])
    total = gain[0] - jump_cost * np.abs(shifts)
    back = np.zeros(gain.shape, dtype=int)
    for i in range(1, len(spans)):
        moved = total[:, None] - jump
        back[i] = np.argmax(moved, axis=0)
        total = moved[back[i], np.arange(len(shifts))] + gain[i]
    path = [int(np.argmax(total))]
    for i in range(len(spans) - 1, 0, -1):
        path.append(int(back[i][path[-1]]))
    curve, starts = shifts[path[::-1]], np.array([s for s, _, _ in spans])
    return lambda t: float(np.interp(t, starts, curve))
