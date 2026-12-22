import json
import math
import os
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

WORK = Path(sys.argv[1] if len(sys.argv) > 1 else "/content/st")
SONG = WORK / "input" / os.environ.get("ST_SONG", "song.mp3")
OUT = WORK / "out"
STATUS = WORK / "status.json"
ENV = WORK / "venv"
PY = ENV / "bin" / "python"
SS2 = WORK / "SheetSage2"
GAME = WORK / "GAME"
GAME_PY = WORK / "game-venv" / "bin" / "python"
GAME_MODEL = "https://github.com/openvpi/GAME/releases/download/v1.0.0/GAME-1.0-large.zip"
BEATS_PY = WORK / "beats-venv" / "bin" / "python"
CREPE_PY = WORK / "crepe-venv" / "bin" / "python"
MUSCRIPTOR_MODEL = os.environ.get("ST_MUSCRIPTOR_MODEL", "large")
STEPS = [s for s in os.environ.get("ST_STEPS", "sheetsage2,muscriptor,stems").split(",") if s]

state = {"steps": {}, "started": time.time()}


def save():
    STATUS.write_text(json.dumps(state, indent=2))


def sh(cmd, log, env=None):
    with open(log, "a") as handle:
        handle.write(f"\n$ {cmd}\n")
        handle.flush()
        return subprocess.run(cmd, shell=True, stdout=handle, stderr=subprocess.STDOUT,
                              env={**os.environ, **(env or {})}).returncode


def step(name, fn):
    log = WORK / f"{name}.log"
    state["steps"][name] = {"state": "running", "started": time.time(), "log": log.name}
    save()
    try:
        code = fn(log)
    except Exception as exc:
        with open(log, "a") as handle:
            handle.write(f"\nEXCEPTION {exc!r}\n")
        code = -1
    entry = state["steps"][name]
    entry.update(state="done" if code == 0 else "failed", code=code, seconds=round(time.time() - entry["started"], 1))
    save()
    return code == 0


def setup_env(log):
    if PY.exists():
        return 0
    steps = [
        "pip install -q uv",
        f"uv venv -p 3.11 {ENV}",
        f"uv pip install -p {PY} torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu126",
        f"uv pip install -p {PY} huggingface-hub==0.36.0",
        f"{PY} -c \"from huggingface_hub import snapshot_download as s; s('m-a-p/SheetSage2', local_dir='{SS2}')\"",
        f"uv pip install -p {PY} -r {SS2}/requirements.txt demucs==4.0.1 soundfile",
    ]
    for cmd in steps:
        code = sh(cmd, log)
        if code:
            return code
    return 0


def padded_input(log):
    """SheetSage2 decodes 300 s windows into a 5120-token context; long or dense songs overflow it silently.
    Padding to 300 + 100*m seconds makes its planner use 100 s hops with ~100 s prefixes instead."""
    duration = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     str(SONG)], capture_output=True, text=True).stdout.strip())
    if duration <= 200:
        return SONG
    target = 300 + 100 * math.ceil((duration - 200) / 100)
    padded = WORK / "padded.wav"
    sh(f"ffmpeg -y -loglevel error -i {SONG} -af apad=whole_dur={target} -ar 44100 -ac 2 {padded}", log)
    return padded


def run_sheetsage2(log):
    dtype = subprocess.run([str(PY), "-c", "import torch;print('bf16' if torch.cuda.get_device_capability()[0] >= 8 else 'fp32')"],
                           capture_output=True, text=True).stdout.strip() or "fp32"
    state["steps"]["sheetsage2"]["dtype"] = dtype
    source = padded_input(log)
    state["steps"]["sheetsage2"]["input"] = source.name
    return sh(f"cd {SS2} && {PY} infer.py {source} --output {OUT}/sheetsage2 --dtype {dtype}", log)


def run_muscriptor(log):
    if sh("command -v uvx || pip install -q uv", log):
        return 1
    target = OUT / "muscriptor"
    target.mkdir(parents=True, exist_ok=True)
    return sh(f"uvx muscriptor transcribe {SONG} --model {MUSCRIPTOR_MODEL} --output {target}/muscriptor.mid", log)


def run_stems(log):
    code = sh(f"{PY} -m demucs -n htdemucs_ft --mp3 --mp3-bitrate 192 -o {OUT}/stems_raw {SONG}", log)
    if code:
        return code
    found = next((OUT / "stems_raw" / "htdemucs_ft").iterdir())
    shutil.move(str(found), OUT / "stems")
    shutil.rmtree(OUT / "stems_raw")
    return 0


def vocal_stem():
    return next((OUT / "stems").glob("vocals.*"), None) or next((WORK / "input").glob("vocals.*"), None)


def run_game(log):
    """Sung notes from the vocal stem with GAME (openvpi, CC BY-NC-SA 4.0), trained on Japanese singing."""
    vocals = vocal_stem()
    if vocals is None:
        return 2
    setup = [
        f"[ -d {GAME} ] || git clone -q --depth 1 https://github.com/openvpi/GAME {GAME}",
        f"[ -x {GAME_PY} ] || (uv venv -p 3.12 {WORK}/game-venv && "
        f"uv pip install -p {GAME_PY} torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu126 && "
        f"uv pip install -p {GAME_PY} -r {GAME}/requirements.txt)",
        f"[ -f {WORK}/game-model/GAME-1.0-large/model.pt ] || (curl -sL -o {WORK}/game.zip {GAME_MODEL} && "
        f"unzip -q -o {WORK}/game.zip -d {WORK}/game-model && rm {WORK}/game.zip)",
    ]
    for cmd in setup:
        if sh(cmd, log):
            return 1
    target = OUT / "game"
    target.mkdir(parents=True, exist_ok=True)
    return sh(f"cd {GAME} && {GAME_PY} infer.py extract {vocals} -m {WORK}/game-model/GAME-1.0-large/model.pt -l ja "
              f"--output-formats mid,txt --pitch-format number --output-dir {target}", log)


def run_beats(log):
    """Beat and downbeat times from the mix with Beat This! (CPJKU, ISMIR 2024)."""
    if sh(f"[ -x {BEATS_PY} ] || (uv venv -p 3.12 {WORK}/beats-venv && "
          f"uv pip install -p {BEATS_PY} torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu126 && "
          f"uv pip install -p {BEATS_PY} beat-this==1.1.0 soxr einops rotary-embedding-torch soundfile)", log):
        return 1
    target = OUT / "beat_this"
    target.mkdir(parents=True, exist_ok=True)
    code = f"""
import json, subprocess, soundfile as sf
from beat_this.inference import Audio2Beats
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "{SONG}", "-ac", "1", "-ar", "22050", "{WORK}/mono.wav"], check=True)
signal, sr = sf.read("{WORK}/mono.wav")
beats, downbeats = Audio2Beats(checkpoint_path="final0", device="cuda", dbn=False)(signal, sr)
open("{target}/beats.json", "w").write(json.dumps({{"beats": [float(b) for b in beats], "downbeats": [float(d) for d in downbeats]}}))
"""
    (WORK / "beats_job.py").write_text(code)
    return sh(f"{BEATS_PY} {WORK}/beats_job.py", log)


def run_crepe(log):
    """A second pitch track of the vocal stem with CREPE, independent of the pYIN track the build corrects against."""
    vocals = vocal_stem()
    if vocals is None:
        return 2
    if sh(f"[ -x {CREPE_PY} ] || (uv venv -p 3.12 {WORK}/crepe-venv && "
          f"uv pip install -p {CREPE_PY} torch==2.8.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu126 && "
          f"uv pip install -p {CREPE_PY} torchcrepe==0.0.24 soundfile)", log):
        return 1
    target = OUT / "crepe"
    target.mkdir(parents=True, exist_ok=True)
    code = f"""
import json, subprocess, numpy as np, soundfile as sf, torch, torchcrepe
subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "{vocals}", "-ac", "1", "-ar", "16000", "{WORK}/vocals16k.wav"], check=True)
signal, sr = sf.read("{WORK}/vocals16k.wav", dtype="float32")
f0, periodicity = torchcrepe.predict(torch.tensor(signal)[None], sr, 160, 65, 1400, "full", batch_size=2048, device="cuda", return_periodicity=True)
f0, periodicity = f0[0].cpu().numpy(), periodicity[0].cpu().numpy()
midi = [round(float(69 + 12 * np.log2(f / 440)), 2) if p > 0.5 else None for f, p in zip(f0, periodicity)]
open("{target}/f0.json", "w").write(json.dumps({{"times": [round(i * 0.01, 2) for i in range(len(midi))], "midi": midi}}))
"""
    (WORK / "crepe_job.py").write_text(code)
    return sh(f"{CREPE_PY} {WORK}/crepe_job.py", log)


def package(log):
    with tarfile.open(WORK / "result.tar.gz", "w:gz") as tar:
        tar.add(OUT, arcname="out")
        for path in WORK.glob("*.log"):
            tar.add(path, arcname=f"logs/{path.name}")
        tar.add(STATUS, arcname="logs/status.json")
    return 0


def main():
    token = WORK / "hf_token"
    if token.exists():
        os.environ["HF_TOKEN"] = token.read_text().strip()
        token.unlink()
    os.environ.update(DO_NOT_TRACK="1", HF_HUB_DISABLE_TELEMETRY="1", MPLBACKEND="Agg")
    shutil.rmtree(OUT, ignore_errors=True)
    for log in WORK.glob("*.log"):
        log.unlink()
    for old in WORK.joinpath("input").iterdir():
        if old.name != SONG.name and not old.name.startswith("vocals."):
            old.unlink()
    OUT.mkdir(parents=True)
    sh("nvidia-smi --query-gpu=name,memory.total --format=csv", WORK / "gpu.log")
    sh("command -v uv || pip install -q uv", WORK / "setup.log")
    if not set(STEPS) & {"sheetsage2", "stems"} or step("setup", setup_env):
        runners = {"sheetsage2": run_sheetsage2, "muscriptor": run_muscriptor, "stems": run_stems,
                   "game": run_game, "beats": run_beats, "crepe": run_crepe}
        for name in STEPS:
            step(name, runners[name])
    step("package", package)
    state["finished"] = time.time()
    save()


if __name__ == "__main__":
    main()
