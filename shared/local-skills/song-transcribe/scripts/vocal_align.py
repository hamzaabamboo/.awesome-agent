import numpy as np

STEP = 0.02


def _mismatch(times, f0, start, end, pitch):
    window = f0[np.searchsorted(times, start):np.searchsorted(times, end)]
    window = window[~np.isnan(window)]
    if window.size < 3:
        return None
    distance = np.abs((window - pitch + 6) % 12 - 6)
    return float(np.mean(np.clip(distance - 0.3, 0, 1)))


def drift_curve(notes, times, f0, reach=1.2, jump_cost=0.6, unheard_cost=0.5):
    """Per-note time shift that lines the model's pitch sequence up with the sung pitch track.
    Viterbi over shifts: a note's cost is its pitch-class mismatch with the stem's f0 under the shifted span, and
    moving the shift between neighbouring notes costs `jump_cost` per second, so the curve follows slow drift
    rather than chasing single notes."""
    f0 = np.array([np.nan if m is None else m for m in f0], dtype=float)
    times = np.asarray(times)
    shifts = np.arange(-reach, reach + STEP / 2, STEP)
    cost = np.full((len(notes), len(shifts)), unheard_cost)
    heard = np.zeros(len(notes), dtype=bool)
    for i, (start, end, pitch, _) in enumerate(notes):
        for j, s in enumerate(shifts):
            found = _mismatch(times, f0, start + s, end + s, pitch)
            if found is not None:
                cost[i, j], heard[i] = found, True
    jump = jump_cost * np.abs(shifts[:, None] - shifts[None, :])
    total, back = cost[0].copy(), np.zeros(cost.shape, dtype=int)
    for i in range(1, len(notes)):
        step = total[:, None] + jump
        back[i] = np.argmin(step, axis=0)
        total = step[back[i], np.arange(len(shifts))] + cost[i]
    path = [int(np.argmin(total))]
    for i in range(len(notes) - 1, 0, -1):
        path.append(back[i][path[-1]])
    return shifts[path[::-1]]


def shift_at(notes, curve):
    """Shift for any time, interpolated between the aligned notes (for chords and instrumental lines)."""
    starts = np.array([n[0] for n in notes])
    return lambda t: float(np.interp(t, starts, curve))


def align(notes, times, f0):
    notes = sorted(notes)
    if not notes:
        return notes, None
    curve = drift_curve(notes, times, f0)
    aligned = [(s + d, e + d, p, v) for (s, e, p, v), d in zip(notes, curve)]
    return aligned, shift_at(notes, curve)


def note_frames(notes, times):
    frames = np.full(len(times), np.nan)
    for start, end, pitch, _ in notes:
        frames[np.searchsorted(times, start):np.searchsorted(times, end)] = pitch
    return frames


def drift_against(model_notes, reference_notes, step=0.01, reach=2.0, jump_cost=3.0):
    """Time shift of the model's note stream relative to a reference transcription of the same voice. The model's
    chords, keys and sections share its note timestamps, so the same shift corrects them."""
    model_notes = sorted(model_notes)
    if not model_notes or not reference_notes:
        return None
    end = max(n[1] for n in reference_notes + model_notes) + reach
    times = np.arange(0, end, step)
    curve = drift_curve(model_notes, times, note_frames(reference_notes, times), reach=reach, jump_cost=jump_cost)
    return shift_at(model_notes, curve)


def accuracy(notes, times, f0):
    """Share of voiced frames under a note whose pitch class is within a quarter tone of the sung pitch."""
    f0 = np.array([np.nan if m is None else m for m in f0], dtype=float)
    written = np.full(len(times), np.nan)
    for start, end, pitch, _ in notes:
        written[(times >= start) & (times < end)] = pitch
    both = ~np.isnan(f0) & ~np.isnan(written)
    if not both.any():
        return None
    return round(float(np.mean(np.abs((f0[both] - written[both] + 6) % 12 - 6) < 0.5)), 2)


def core_accuracy(notes, times, f0):
    """Share of voiced frames in the middle half of each note whose pitch class is within a quarter tone of the
    written pitch. Slides into and out of notes are left out: they miss any written pitch by design."""
    f0 = np.array([np.nan if m is None else m for m in f0], dtype=float)
    times = np.asarray(times)
    hit = total = 0
    for start, end, pitch, _ in notes:
        segment = f0[np.searchsorted(times, start):np.searchsorted(times, end)]
        quarter = len(segment) // 4
        core = segment[quarter:len(segment) - quarter]
        core = core[~np.isnan(core)]
        hit += int(np.sum(np.abs((core - pitch + 6) % 12 - 6) < 0.5))
        total += len(core)
    return round(hit / total, 2) if total else None


def _f0_array(f0):
    return np.array([np.nan if m is None else m for m in f0], dtype=float)


def sung_target(times, f0, start, end, pitch, min_share=0.6, max_step=2.5):
    """The semitone sung for most of a note's middle half, octave-matched to `pitch`, when it holds at least
    `min_share` of those frames and lies near `pitch`. A scoop or fall into the note leaves the held pitch the mode."""
    segment = f0[np.searchsorted(times, start):np.searchsorted(times, end)]
    quarter = len(segment) // 4
    core = segment[quarter:len(segment) - quarter]
    core = core[~np.isnan(core)]
    if core.size < 3:
        return None
    semitones, counts = np.unique(np.round(core).astype(int), return_counts=True)
    target = int(semitones[np.argmax(counts)])
    if np.mean(np.abs(core - target) < 0.5) < min_share:
        return None
    target += 12 * round((pitch - target) / 12)
    return target if target != pitch and abs(target - pitch) <= max_step else None


def snap_to_sung(notes, times, f0):
    """Set each note to the pitch sung in its steady middle half when that pitch is clear and near the model's.
    Returns the notes and how many changed."""
    f0, times = _f0_array(f0), np.asarray(times)
    out, changed = [], 0
    for start, end, pitch, velocity in notes:
        target = sung_target(times, f0, start, end, pitch)
        if target is not None:
            pitch, changed = target, changed + 1
        out.append((start, end, pitch, velocity))
    return out, changed


def snap_written(events, grid, times, f0):
    """The same check on the written notes, after quantizing moved their spans: returns how many changed."""
    f0, times = _f0_array(f0), np.asarray(times)
    changed = 0
    for e in events:
        target = sung_target(times, f0, grid.seconds_at_beat(float(e.start)), grid.seconds_at_beat(float(e.end)),
                             e.pitches[0])
        if target is not None:
            e.pitches = [target]
            changed += 1
    return changed


def note_checks(notes, times, f0):
    """Per written note: the sung pitch in its middle half (median, spread) and the share of it on the written pitch
    class. Notes with no voiced core are left out."""
    f0, times = _f0_array(f0), np.asarray(times)
    rows = []
    for start, end, pitch, _ in notes:
        segment = f0[np.searchsorted(times, start):np.searchsorted(times, end)]
        quarter = len(segment) // 4
        core = segment[quarter:len(segment) - quarter]
        core = core[~np.isnan(core)]
        if core.size < 3:
            continue
        hit = np.abs((core - pitch + 6) % 12 - 6) < 0.5
        rows.append({"start": round(start, 2), "end": round(end, 2), "written": int(pitch),
                     "sung": round(float(np.median(core)), 2), "spread": round(float(np.std(core)), 2),
                     "frames": int(core.size), "match": round(float(hit.mean()), 2)})
    return rows


def worst_bars(checks, top=12):
    """Bars whose written notes miss the sung pitch for the most sung frames, worst first."""
    missed = {}
    for c in checks:
        missed[c["bar"]] = missed.get(c["bar"], 0) + round(c["frames"] * (1 - c["match"]))
    return [bar for bar, frames in sorted(missed.items(), key=lambda kv: -kv[1])[:top] if frames]


def drop_unsung_leaps(events, grid, times, f0, leap=12):
    """Remove notes with no voiced pitch in their middle half that jump more than an octave from a neighbour: the
    transcriber heard a breath or a backing sound, not the singer. Returns the kept notes and the removed count."""
    f0, times = _f0_array(f0), np.asarray(times)

    def unsung(e):
        segment = f0[np.searchsorted(times, grid.seconds_at_beat(float(e.start))):
                     np.searchsorted(times, grid.seconds_at_beat(float(e.end)))]
        quarter = len(segment) // 4
        return np.count_nonzero(~np.isnan(segment[quarter:len(segment) - quarter])) < 3

    kept = []
    for i, e in enumerate(events):
        near = [n.pitches[0] for n in events[max(0, i - 1):i] + events[i + 1:i + 2]]
        if any(abs(e.pitches[0] - p) > leap for p in near) and unsung(e):
            continue
        kept.append(e)
    return kept, len(events) - len(kept)
