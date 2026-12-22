import json
from pathlib import Path

import numpy as np


def _rms_db(path, bars):
    import librosa
    y, sr = librosa.load(str(path), sr=11025, mono=True)
    out = []
    for b in bars:
        seg = y[int(b["start"] * sr):int(b["end"] * sr)]
        out.append(round(float(20 * np.log10(np.sqrt(np.mean(seg ** 2)) + 1e-9)), 1) if seg.size else None)
    return out


def bar_table(bars, raw_dir, mix_path):
    """Per-bar measurable evidence for section and arrangement curation."""
    raw_dir = Path(raw_dir)
    f0_path = raw_dir / "vocal_f0_v2.json"
    voiced = [None] * len(bars)
    if f0_path.exists():
        data = json.loads(f0_path.read_text())
        times = np.array(data["times"])
        active = np.array([m is not None for m in data["midi"]])
        voiced = [round(float(active[(times >= b["start"]) & (times < b["end"])].mean()), 2)
                  if ((times >= b["start"]) & (times < b["end"])).any() else None for b in bars]
    stems = raw_dir / "out" / "stems"
    columns = {"mix_db": _rms_db(mix_path, bars)}
    for name in ("drums", "bass"):
        found = next(stems.glob(f"{name}.*"), None) if stems.exists() else None
        if found:
            columns[f"{name}_db"] = _rms_db(found, bars)
    rows = []
    for i, b in enumerate(bars):
        row = {"bar": b["bar"], "time": round(b["start"], 1), "section": b.get("section") or "",
               "chords": " ".join(c["symbol"] for c in b["chords"]), "vocal": voiced[i]}
        row.update({k: v[i] for k, v in columns.items()})
        rows.append(row)
    return rows


def markdown(rows):
    keys = list(rows[0].keys())
    lines = ["| " + " | ".join(keys) + " |", "|" + "---|" * len(keys)]
    for r in rows:
        lines.append("| " + " | ".join("" if r[k] is None else str(r[k]) for k in keys) + " |")
    return "\n".join(lines) + "\n"
