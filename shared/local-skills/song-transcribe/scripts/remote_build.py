#!/usr/bin/env python3
import argparse
import json
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

from compare import table
from library import folder_name
from run_remote import REMOTE, colab, remote_python, start, stop
from viewer import copy_media, verovio_engine

SKILL = Path(__file__).resolve().parents[1]
BUILD = f"{REMOTE}/build"
MSCORE_URL = ("https://github.com/musescore/MuseScore/releases/download/v4.7.8/"
              "MuseScore-Studio-4.7.8.261202124-x86_64.AppImage")
SETUP = f"""
set -e
command -v uv >/dev/null || pip install -q uv
if [ ! -x {REMOTE}/squashfs-root/AppRun ]; then
  apt-get -qq update && apt-get -qq install -y xvfb xauth libegl1 libopengl0 libxkbcommon-x11-0 libxcb-cursor0 libnss3 libasound2t64 >/dev/null
  mkdir -p {REMOTE}/bin && cd {REMOTE} && curl -sL -o mscore.AppImage {MSCORE_URL}
  chmod +x mscore.AppImage && ./mscore.AppImage --appimage-extract >/dev/null && rm mscore.AppImage
fi
command -v xvfb-run >/dev/null || (apt-get -qq update && apt-get -qq install -y xvfb xauth >/dev/null)
command -v pdftotext >/dev/null || (apt-get -qq update && apt-get -qq install -y poppler-utils >/dev/null)
fc-list | grep -q "Noto Sans CJK" || (apt-get -qq update && apt-get -qq install -y fonts-noto-cjk >/dev/null)
mkdir -p {REMOTE}/bin
printf '#!/bin/sh\\nexec xvfb-run -a {REMOTE}/squashfs-root/AppRun "$@"\\n' > {REMOTE}/bin/mscore
chmod +x {REMOTE}/bin/mscore
"""


def pack(job, staging):
    """Files to upload one by one (the Colab upload times out on archives over ~10 MB): the skill as one small
    archive, then every file a song's build reads."""
    skill = staging / "skill.tar.gz"
    with tarfile.open(skill, "w:gz") as tar:
        tar.add(SKILL / "scripts", arcname="skill/scripts", filter=lambda i: None if "__pycache__" in i.name else i)
        tar.add(SKILL / "assets", arcname="skill/assets")
    files = [(skill, f"{BUILD}/in/skill.tar.gz")]
    for song in job["songs"]:
        base, raw = f"{BUILD}/songs/{song['name']}", Path(song["raw"])
        files += [(f, f"{base}/raw/{f.relative_to(raw)}") for f in sorted(raw.rglob("*")) if f.is_file()]
        files.append((Path(song["audio"]), f"{base}/{Path(song['audio']).name}"))
        if song.get("edits"):
            files.append((Path(song["edits"]), f"{base}/edits.json"))
    return files


def command(job):
    lines = [SETUP, f"export PATH={REMOTE}/bin:$PATH DO_NOT_TRACK=1", f"cd {BUILD}/skill/scripts"]
    finals = []
    for song in job["songs"]:
        name, base = song["name"], f"{BUILD}/songs/{song['name']}"
        args = [f"{base}/raw", f"{BUILD}/out/{name}/final", "--audio", f"{base}/{Path(song['audio']).name}",
                "--title", json.dumps(song["title"], ensure_ascii=False)]
        if song.get("edits"):
            args += ["--edits", f"{base}/edits.json"]
        if song.get("known_bpm"):
            args += ["--known-bpm", str(song["known_bpm"])]
        lines.append(f"echo '== {name}' && uv run -q build.py {' '.join(args)}")
        finals.append(f"{BUILD}/out/{name}/final")
    lines.append(f"uv run -q library.py {BUILD}/out/library {' '.join(finals)}")
    lines.append(f"mkdir -p {BUILD}/result && cd {BUILD}/out && for d in *; do tar czf {BUILD}/result/$d.tgz --exclude=media --exclude=verovio.js $d; done")
    return "\n".join(lines)


def upload(session, local, remote, attempts=4):
    """The Colab upload drops connections now and then; retry before failing the build."""
    for attempt in range(1, attempts + 1):
        try:
            colab("upload", "-s", session, str(local), remote)
            return
        except SystemExit:
            if attempt == attempts:
                raise
            time.sleep(5 * attempt)


def launch(session, job, files):
    folders = sorted({str(Path(remote).parent) for _, remote in files})
    listing = remote_python(session, f"""
import json, os, shutil, subprocess
subprocess.run("pkill -f '{BUILD}/[r]un.sh'; pkill -f '[b]uild.py'", shell=True)
for name in ("in", "skill", "out", "result"):
    shutil.rmtree("{BUILD}/" + name, ignore_errors=True)
for name in ("exit_code", "build.log", "run.sh"):
    if os.path.exists("{BUILD}/" + name):
        os.remove("{BUILD}/" + name)
[os.makedirs(d, exist_ok=True) for d in {folders!r}]
print("HAVE" + json.dumps({{r: os.path.getsize(r) for r in {[r for _, r in files]!r} if os.path.exists(r)}}))
""")
    have = json.loads(listing.split("HAVE", 1)[1].splitlines()[0])
    waiting = [(f, r) for f, r in files if r.endswith(("edits.json", "skill.tar.gz")) or have.get(r) != f.stat().st_size]
    print(f"uploading {len(waiting)} of {len(files)} files", flush=True)
    for local, remote in waiting:
        upload(session, local, remote)
    script = f"cd {BUILD} && tar xzf in/skill.tar.gz && rm -r in\n{command(job)}\n"
    remote_python(session, f"""
import os, subprocess
if not os.path.exists("{BUILD}/run.sh"):
    open("{BUILD}/run.sh", "w").write({script!r})
    quiet = subprocess.DEVNULL
    subprocess.Popen("bash {BUILD}/run.sh > {BUILD}/build.log 2>&1; echo $? > {BUILD}/exit_code", shell=True,
                     stdin=quiet, stdout=quiet, stderr=quiet, start_new_session=True)
print("launched")
""")


def remote_text(session, path):
    """A small remote file, or None when it is missing. Read as a file transfer: that keeps working while the
    runtime's kernel is busy or hung, and running code there does not."""
    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / "file"
        try:
            colab("download", "-s", session, path, str(local), check=False, limit=60)
        except subprocess.TimeoutExpired:
            return None
        return local.read_text() if local.exists() else None


def wait(session, timeout_min, interval):
    deadline = time.time() + timeout_min * 60
    while time.time() < deadline:
        code = (remote_text(session, f"{BUILD}/exit_code") or "").strip()
        log = remote_text(session, f"{BUILD}/build.log") or ""
        songs = [line for line in log.splitlines() if line.startswith("== ")]
        print(f"[{time.strftime('%H:%M:%S')}] {code or 'running'} {songs[-1] if songs else ''}", flush=True)
        if code:
            return code, log[-3000:]
        time.sleep(interval)
    raise SystemExit(f"remote build exceeded {timeout_min} min; session left running, collect it later with --fetch")


def keep_previous(final):
    previous = final.with_name(final.name + ".prev")
    shutil.rmtree(previous, ignore_errors=True)
    shutil.move(str(final), previous)
    shutil.rmtree(previous / "viewer", ignore_errors=True)


def fetch(session, job):
    """Results come back without audio and the Verovio engine (both already on this machine, and the Colab download
    times out on large files); they are copied back in here."""
    with tempfile.TemporaryDirectory() as tmp:
        for name in [song["name"] for song in job["songs"]] + ["library"]:
            archive = Path(tmp) / f"{name}.tgz"
            colab("download", "-s", session, f"{BUILD}/result/{name}.tgz", str(archive))
            with tarfile.open(archive) as tar:
                tar.extractall(tmp, filter="data")
            archive.unlink()
        library = Path(job["library"])
        if library.exists():
            shutil.rmtree(library)
        shutil.move(str(Path(tmp) / "library"), library)
        shutil.copy(verovio_engine(), library / "_engine" / "verovio.js")
        for song in job["songs"]:
            final = Path(song["final"])
            fresh = Path(tmp) / song["name"] / "final"
            if (final / "report.json").exists():
                print(f"{song['name']}, previous build -> this build")
                print(table(*(json.loads((d / "report.json").read_text()) for d in (final, fresh))))
            if final.exists():
                keep_previous(final)
            shutil.move(str(fresh), final)
            copy_media(Path(song["raw"]), Path(song["audio"]), final / "viewer")
            shutil.copy(verovio_engine(), final / "viewer" / "verovio.js")
            title = json.loads((final / "report.json").read_text())["title"]
            shutil.copytree(final / "viewer" / "media", library / folder_name(title) / "media")


def main():
    parser = argparse.ArgumentParser(description="Build scores, PDFs, viewers and the library on Colab")
    parser.add_argument("job", type=Path, help='JSON: {"library": DIR, "songs": [{"name", "raw", "audio", "title", '
                                                '"final", "edits"?, "known_bpm"?}]}')
    parser.add_argument("--session", default="song-transcribe")
    parser.add_argument("--gpu", help="accelerator; omitted, a CPU runtime (builds use no GPU)")
    parser.add_argument("--timeout-min", type=float, default=60)
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--fetch", action="store_true", help="collect the build already running or finished on the session")
    args = parser.parse_args()
    job = json.loads(args.job.read_text())
    if not args.fetch:
        start(args.session, args.gpu)
        with tempfile.TemporaryDirectory() as tmp:
            launch(args.session, job, pack(job, Path(tmp)))
    code, log = wait(args.session, args.timeout_min, args.interval)
    if code != "0":
        raise SystemExit(f"remote build failed (exit {code}):\n{log}")
    fetch(args.session, job)
    print("downloaded finals and library")
    if not args.keep:
        stop(args.session)


if __name__ == "__main__":
    main()
