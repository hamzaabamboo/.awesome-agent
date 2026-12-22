import librosa
import numpy as np

from chords import QUALITIES, Chord
from keys import SHARP_NAMES
from stem_sync import FPS, HOP, SR

BASS_WEIGHT = 0.4
COMMON = ("maj", "min", "7", "maj7", "min7", "dim7", "hdim7", "sus4")


class HarmonyAudio:
    """How well a chord fits the recording: its bass note on the bass stem, its notes on the remaining instruments."""

    def __init__(self, bass, other_stem):
        y, _ = librosa.load(other_stem, sr=SR, mono=True)
        self.bass = bass.share
        self.other = librosa.feature.chroma_cqt(y=y, sr=SR, hop_length=HOP)

    def _heard(self, start, end):
        i, j = max(0, int(start * FPS)), max(int(start * FPS) + 1, int(end * FPS))
        bass, other = self.bass[:, i:j], self.other[:, i:j]
        if not bass.shape[1] or not other.shape[1]:
            return None
        notes = other.mean(1)
        return bass.mean(1), notes / (np.linalg.norm(notes) + 1e-9)

    def score(self, chord, start, end):
        heard = self._heard(start, end)
        if chord is None or chord.is_rest or heard is None:
            return 0.0
        bass, notes = heard
        tones = sorted(chord.pitch_classes)
        return float(BASS_WEIGHT * bass[chord.bass_pc]
                     + (1 - BASS_WEIGHT) * notes[tones].sum() / np.sqrt(len(tones)))

    def best(self, start, end, top=3):
        """The plain root-position chords that fit a span best, as (label, score)."""
        found = [(f"{SHARP_NAMES[root]}:{quality}", self.score(Chord(f"{root}", SHARP_NAMES[root], quality), start, end))
                 for root in range(12) for quality in COMMON if quality in QUALITIES]
        return [(label, round(score, 2)) for label, score in sorted(found, key=lambda x: -x[1])[:top]]
