import argparse
import json
from pathlib import Path

METRICS = {
    "melody on sung pitch (gate)": ("melody_vs_singing", "written_note_cores"),
    "melody on sung pitch (CREPE)": ("melody_second_tracker", "written_note_cores"),
    "chord changes on beat 1": ("chord_change_beats", "1"),
    "bass on chord's bass note": ("bass_root_agreement", "on_bass_note"),
    "melody fits chord": ("chord_melody_fit",),
    "repeats have same chords": ("repeats", "bars_with_same_chords"),
    "melody in key": ("melody_key_fit",),
}


def value(report, path):
    for key in path:
        report = (report or {}).get(key)
    return report


def table(old, new):
    """Before and after of every quality measure; a drop is marked, so no rebuild trades one for another unseen."""
    rows = []
    for name, path in METRICS.items():
        before, after = value(old, path), value(new, path)
        dropped = before is not None and after is not None and after < before
        rows.append(f"  {name:30s} {before} -> {after}{'  WORSE' if dropped else ''}")
    if any(value(old, p) != value(new, p) for p in (("beat_grid", "chosen"), ("bars",))):
        rows.append("  GRID CHANGED: bar numbers moved, re-place every edit")
    rows += [f"  flag: {flag}" for flag in new["flags"]]
    return "\n".join(rows)


def main():
    parser = argparse.ArgumentParser(description="Compare the reports of two builds of one song")
    parser.add_argument("old", type=Path)
    parser.add_argument("new", type=Path)
    args = parser.parse_args()
    print(table(json.loads(args.old.read_text()), json.loads(args.new.read_text())))


if __name__ == "__main__":
    main()
