import re
from dataclasses import dataclass

NO_CHORD = {"N", "X", ""}
LETTER_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
LETTERS = "CDEFGAB"
SCALE = (0, 2, 4, 5, 7, 9, 11)

QUALITIES = {
    "maj": ("", "", (0, 4, 7)),
    "min": ("m", "m", (0, 3, 7)),
    "dim": ("dim", "dim", (0, 3, 6)),
    "aug": ("aug", "+", (0, 4, 8)),
    "7": ("7", "7", (0, 4, 7, 10)),
    "maj7": ("maj7", "maj7", (0, 4, 7, 11)),
    "min7": ("m7", "m7", (0, 3, 7, 10)),
    "dim7": ("dim7", "dim7", (0, 3, 6, 9)),
    "hdim7": ("m7b5", "m7b5", (0, 3, 6, 10)),
    "minmaj7": ("m(maj7)", "mM7", (0, 3, 7, 11)),
    "sus2": ("sus2", "sus2", (0, 2, 7)),
    "sus4": ("sus4", "sus4", (0, 5, 7)),
    "sus4(b7)": ("7sus4", "7sus4", (0, 5, 7, 10)),
    "maj6": ("6", "6", (0, 4, 7, 9)),
    "min6": ("m6", "m6", (0, 3, 7, 9)),
}

BASS_DEGREES = {3: "b3", 4: "3", 7: "5", 10: "b7", 11: "7", 9: "6", 2: "2", 5: "4"}
ROOT_RE = re.compile(r"^([A-G])([#b]*)$")
DEGREE_RE = re.compile(r"^([#b]*)(\d+)$")


def pitch_class(name):
    letter, acc = ROOT_RE.match(name).groups()
    return (LETTER_PC[letter] + acc.count("#") - acc.count("b")) % 12


def bass_name(root, degree_text):
    if ROOT_RE.match(degree_text):
        return degree_text
    acc, degree = DEGREE_RE.match(degree_text).groups()
    degree = int(degree)
    target_pc = (pitch_class(root) + SCALE[(degree - 1) % 7] + acc.count("#") - acc.count("b")) % 12
    letter = LETTERS[(LETTERS.index(root[0]) + degree - 1) % 7]
    diff = (target_pc - LETTER_PC[letter] + 6) % 12 - 6
    return letter + {-2: "bb", -1: "b", 0: "", 1: "#", 2: "##"}[diff]


@dataclass(frozen=True)
class Chord:
    label: str
    root: str | None = None
    quality: str | None = None
    bass: str | None = None

    @classmethod
    def parse(cls, label):
        label = label.strip()
        if label in NO_CHORD:
            return cls(label)
        root, descriptor = label.split(":", 1) if ":" in label else (label, "maj")
        quality, _, degree = descriptor.partition("/")
        if quality not in QUALITIES:
            raise ValueError(f"unsupported chord quality {quality!r} in {label!r}")
        return cls(label, root, quality, bass_name(root, degree) if degree else None)

    @property
    def is_rest(self):
        return self.root is None

    @property
    def symbol(self):
        if self.is_rest:
            return "N.C."
        text = self.root + QUALITIES[self.quality][0]
        return f"{text}/{self.bass}" if self.bass else text

    @property
    def figure(self):
        if self.is_rest:
            return None
        root = self.root.replace("b", "-")
        text = root + QUALITIES[self.quality][1]
        return f"{text}/{self.bass.replace('b', '-')}" if self.bass else text

    @property
    def kind_text(self):
        return "" if self.is_rest else QUALITIES[self.quality][0]

    @property
    def root_pc(self):
        return None if self.is_rest else pitch_class(self.root)

    @property
    def bass_pc(self):
        return None if self.is_rest else pitch_class(self.bass or self.root)

    def respelled(self, name_of):
        if self.is_rest:
            return self
        root = name_of(self.root_pc)
        bass = None
        if self.bass:
            degree = BASS_DEGREES.get((pitch_class(self.bass) - self.root_pc) % 12)
            bass = bass_name(root, degree) if degree else name_of(pitch_class(self.bass))
        return Chord(self.label, root, self.quality, bass)

    @property
    def pitch_classes(self):
        if self.is_rest:
            return set()
        root = pitch_class(self.root)
        tones = {(root + i) % 12 for i in QUALITIES[self.quality][2]}
        return tones | ({pitch_class(self.bass)} if self.bass else set())
