import json
from pathlib import Path

import librosa
import numpy as np

SR, HOP = 22050, 256


class DrumEvidence:
    """Beat and bar cues measured on the separated drum stem: low-band (kick) and high-band (snare) onset strength."""

    def __init__(self, stem):
        y, _ = librosa.load(stem, sr=SR, mono=True)
        spec = np.abs(librosa.stft(y, n_fft=1024, hop_length=HOP))
        freqs = librosa.fft_frequencies(sr=SR, n_fft=1024)
        flux = lambda lo, hi: np.maximum(0, np.diff(np.log1p(spec[(freqs > lo) & (freqs < hi)]), axis=1)).sum(0)
        self.kick, self.snare = flux(30, 150), flux(1500, 6000)
        self.both = self.kick / self.kick.max() + self.snare / self.snare.max()
        self.times = librosa.frames_to_time(np.arange(len(self.kick)) + 1, sr=SR, hop_length=HOP)

    def at(self, env, seconds, reach=3):
        idx = np.searchsorted(self.times, seconds)
        return np.array([env[max(0, i - reach):i + reach + 1].max() if i < len(env) else 0.0 for i in idx])

    def beat_contrast(self, beats):
        """Drum energy on the beats over energy halfway between them; below 1 means the grid sits on the off-beats."""
        beats = np.asarray(beats)
        return float(self.at(self.both, beats[:-1]).mean() / self.at(self.both, (beats[:-1] + beats[1:]) / 2).mean())

    def bar_rows(self, beats, downbeats, meter=4, break_cost=6.0):
        """Viterbi bar positions: snare on the backbeats, kick and tracker downbeats on beat 1."""
        beats = np.asarray(beats)
        z = lambda v: (v - np.convolve(v, np.ones(33) / 33, "same")) / (v.std() or 1)
        snare, kick = z(self.at(self.snare, beats)), z(self.at(self.kick, beats))
        claimed = {int(np.argmin(np.abs(beats - d))) for d in downbeats}
        backbeat = {p for p in range(meter) if p % 2 == 1}

        def emit(i, p):
            return (snare[i] if p in backbeat else -snare[i]) + 0.5 * kick[i] * (p == 0) + (1.0 if i in claimed and p == 0 else 0.0)

        score = [emit(0, p) for p in range(meter)]
        back = []
        for i in range(1, len(beats)):
            row, ptr = [], []
            for p in range(meter):
                best = max(((score[q] - (0 if (q + 1) % meter == p else break_cost), q) for q in range(meter)))
                row.append(best[0] + emit(i, p))
                ptr.append(best[1])
            score, back = row, back + [ptr]
        p = int(np.argmax(score))
        path = [p]
        for ptr in reversed(back):
            p = ptr[p]
            path.append(p)
        path.reverse()
        period = float(np.median(np.diff(beats)))
        times = list(beats)
        while (path[-1] + 1) % meter:
            times.append(times[-1] + period)
            path.append(path[-1] + 1)
        times.append(times[-1] + period)
        path.append(0)
        return [(float(t), p + 1, meter, 4) for t, p in zip(times, path)]

    def backbeat_windows(self, rows, size=64):
        """Per window of `size` beats: does snare energy sit on beats 2 and 4 of the grid's bars?"""
        beats = np.array([r[0] for r in rows])
        pos = np.array([r[1] - 1 for r in rows])
        snare = self.at(self.snare, beats)
        out = []
        for s in range(0, len(rows) - size + 1, size):
            p, e = pos[s:s + size], snare[s:s + size]
            mean = lambda k: e[p == k].mean() if (p == k).any() else 0.0
            out.append(bool(mean(1) + mean(3) > mean(0) + mean(2)))
        return out


def complete_beats(beats, duration):
    """Fill half-time stretches and gaps with evenly spaced beats, and extend the grid over the whole recording."""
    beats = np.asarray(beats, dtype=float)
    period = float(np.median(np.diff(beats)))
    out = [beats[0]]
    for a, b in zip(beats, beats[1:]):
        count = max(1, round((b - a) / period))
        out += [a + (b - a) * k / count for k in range(1, count + 1)]
    while out[0] - period >= -period / 2:
        out.insert(0, out[0] - period)
    while out[-1] < duration:
        out.append(out[-1] + period)
    return np.array(out)


def beat_this_rows(raw):
    path = Path(raw) / "out" / "beat_this" / "beats.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return data["beats"], data["downbeats"]
