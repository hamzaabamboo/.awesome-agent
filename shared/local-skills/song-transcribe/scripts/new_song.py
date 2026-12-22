#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


def add_song(root, name, audio, title, known_bpm=None):
    """Register a song in ROOT/build-job.json with the standard folders, and start its edits file."""
    job_path = root / "build-job.json"
    job = json.loads(job_path.read_text()) if job_path.exists() else {"library": str(root.parent / "library"), "songs": []}
    if any(song["name"] == name for song in job["songs"]):
        raise SystemExit(f"{name} is already in {job_path}")
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    edits = folder / "edits.json"
    if not edits.exists():
        edits.write_text(json.dumps({"ops": []}, indent=1) + "\n")
    song = {"name": name, "raw": str(folder / "raw"), "audio": str(audio), "title": title,
            "final": str(folder / "final"), "edits": str(edits)}
    if known_bpm:
        song["known_bpm"] = known_bpm
    job["songs"].append(song)
    job_path.write_text(json.dumps(job, indent=1, ensure_ascii=False) + "\n")
    return job_path, song


def main():
    parser = argparse.ArgumentParser(description="Add a song to the build job")
    parser.add_argument("root", type=Path, help="output root, holds build-job.json and one folder per song")
    parser.add_argument("name", help="short ASCII folder name")
    parser.add_argument("audio", type=Path)
    parser.add_argument("--title", required=True, help='printed title, "Song / Artist"')
    parser.add_argument("--known-bpm", type=float)
    args = parser.parse_args()
    if not args.audio.exists():
        raise SystemExit(f"no audio at {args.audio}")
    job_path, song = add_song(args.root.resolve(), args.name, args.audio.resolve(), args.title, args.known_bpm)
    print(f"added {args.name} to {job_path}\nmodel output goes to {song['raw']}")


if __name__ == "__main__":
    main()
