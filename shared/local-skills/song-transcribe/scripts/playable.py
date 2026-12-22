import events as ev
import notation as nt

LIMITS = {**{program: (38, 88) for program in nt.GUITARS}, 40: (55, 100), 41: (48, 91), 42: (36, 76),
          **{program: (48, 100) for program in range(44, 52)}}
STAFF = {"TrebleClef": (64, 77), "Treble8vbClef": (52, 65), "BassClef": (43, 57), "Bass8vbClef": (31, 45)}
LEDGER_SEMITONES = 17
MAX_OFF_STAFF = 0.05


def _bars(song, events):
    return {song.grid.measure_at(e.start).index for e in events}


def fit_to_instruments(song):
    """Keep every part inside what its instrument can play. Notes above the top move down by octaves. Notes below the
    bottom belong to the bass: they go to it in bars where it is silent, and are dropped where it already plays.
    Returns {part: notes given to the bass, dropped, lowered}."""
    bass = next((p for p in song.parts if p["kind"] == "bass"), None)
    silent = set(range(len(song.grid.measures))) - _bars(song, bass["events"]) if bass else set()
    given, log = [], {}
    for part in song.parts:
        if part["program"] not in LIMITS or part["kind"] in ("bass", "drums"):
            continue
        low, high = LIMITS[part["program"]]
        count = {"to_bass": 0, "dropped": 0, "lowered": 0}
        for e in part["events"]:
            under = [p for p in e.pitches if p < low]
            if under and song.grid.measure_at(e.start).index in silent:
                given.append(ev.Event(e.start, e.end, [min(under)], e.velocity))
                count["to_bass"] += 1
            else:
                count["dropped"] += len(under)
            kept = {p - 12 * max(0, -(-(p - high) // 12)) for p in e.pitches if p >= low}
            count["lowered"] += sum(p > high for p in e.pitches)
            e.pitches = sorted(kept)
        part["events"] = [e for e in part["events"] if e.pitches]
        if any(count.values()):
            log[part["name"]] = count
    if given:
        bass["events"] = ev.monophonic(sorted(bass["events"] + given, key=lambda e: e.start), lowest=True)
    song.parts = [p for p in song.parts if p["events"]]
    return log


def off_staff(song):
    """Parts where over 5% of the notes need more than five ledger lines, with their first such bars: a player cannot
    read them, and they usually belong to another instrument."""
    out = {}
    for part in song.parts:
        if part["kind"] in ("drums", "keyboard"):
            continue
        clef = type(nt.best_clef(part["events"], bass=part["kind"] == "bass", program=part["program"])).__name__
        low, high = STAFF[clef]
        bad = [e for e in part["events"] if min(e.pitches) < low - LEDGER_SEMITONES or max(e.pitches) > high + LEDGER_SEMITONES]
        if len(bad) > MAX_OFF_STAFF * len(part["events"]):
            shift = 0 if song.grid.measures[0].pickup else 1
            out[part["name"]] = sorted(b + shift for b in _bars(song, bad))[:8]
    return out
