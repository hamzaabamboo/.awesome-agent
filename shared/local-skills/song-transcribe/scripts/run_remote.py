#!/usr/bin/env python3
import argparse
import json
import os
import subprocess
import sys
import tarfile
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
LEDGER = SCRIPTS.parents[1] / "colab-gpu" / "scripts" / "colab_ledger.py"
COLAB = [os.path.expanduser("~/.local/bin/colab"), "--auth", "adc"]
REMOTE = "/content/st"
HF_TOKEN = Path.home() / ".cache" / "huggingface" / "token"
ENV = dict(os.environ, DO_NOT_TRACK="1")


EXEC_LIMIT_S = 90


def colab(*args, stdin=None, check=True, limit=900):
    result = subprocess.run([*COLAB, *args], input=stdin, capture_output=True, text=True, env=ENV, timeout=limit)
    if check and result.returncode:
        raise SystemExit(f"colab {' '.join(args)} failed:\n{result.stdout}\n{result.stderr}")
    return result.stdout


def remote_python(session, code, attempts=3):
    """Short remote code only; it may run twice, because a kernel that stops answering is restarted and asked again.
    Detached jobs and uploaded files survive the restart."""
    for attempt in range(1, attempts + 1):
        try:
            return colab("exec", "-s", session, stdin=code, limit=EXEC_LIMIT_S)
        except (subprocess.TimeoutExpired, SystemExit) as error:
            if attempt == attempts:
                raise SystemExit(f"runtime {session} does not answer after {attempts} tries: {error}")
            print(f"[{time.strftime('%H:%M:%S')}] runtime not answering, restarting its kernel", flush=True)
            colab("restart-kernel", "-s", session, check=False, limit=EXEC_LIMIT_S)


def ledger(label):
    subprocess.run([sys.executable, str(LEDGER), "snapshot", label], check=True, env=ENV)


def session_exists(session):
    return session in colab("sessions", check=False)


def start(session, gpu):
    if session_exists(session):
        print(f"reusing session {session}")
        return
    ledger(f"{session}:start")
    colab("new", "-s", session, *(["--gpu", gpu] if gpu else []))


def launch(session, song, steps, model, vocals=None):
    remote_python(session, f"import os, glob; os.makedirs('{REMOTE}/input', exist_ok=True); "
                           f"[os.remove(f) for f in glob.glob('{REMOTE}/input/vocals.*')]")
    colab("upload", "-s", session, str(song), f"{REMOTE}/input/{song.name}")
    if vocals:
        colab("upload", "-s", session, str(vocals), f"{REMOTE}/input/vocals{vocals.suffix}")
    colab("upload", "-s", session, str(SCRIPTS / "remote_job.py"), f"{REMOTE}/remote_job.py")
    if HF_TOKEN.exists():
        colab("upload", "-s", session, str(HF_TOKEN), f"{REMOTE}/hf_token")
    env = {"ST_SONG": song.name, "ST_STEPS": steps, "ST_MUSCRIPTOR_MODEL": model}
    remote_python(session, f"""
import os, subprocess
subprocess.run("pkill -f remote_job.py; pkill -f 'muscriptor transcribe'; pkill -f 'demucs'; pkill -f 'infer.py extract'", shell=True)
env = dict(os.environ, **{json.dumps(env)})
for name in ("status.json", "result.tar.gz"):
    if os.path.exists("{REMOTE}/" + name):
        os.remove("{REMOTE}/" + name)
subprocess.Popen("nohup python3 {REMOTE}/remote_job.py {REMOTE} > {REMOTE}/job.log 2>&1 &", shell=True, env=env)
print("launched")
""")


def status(session):
    out = remote_python(session, f"""
import os
p = "{REMOTE}/status.json"
print(open(p).read() if os.path.exists(p) else "{{}}")
""")
    start_idx = out.find("{")
    return json.loads(out[start_idx:out.rfind("}") + 1]) if start_idx >= 0 else {}


def wait(session, timeout_min, interval):
    deadline = time.time() + timeout_min * 60
    last = None
    while time.time() < deadline:
        state = status(session)
        line = " ".join(f"{k}:{v['state']}{'/' + str(v.get('seconds')) + 's' if 'seconds' in v else ''}"
                        for k, v in state.get("steps", {}).items())
        if line != last:
            print(f"[{time.strftime('%H:%M:%S')}] {line or 'starting'}", flush=True)
            last = line
        if "finished" in state:
            return state
        time.sleep(interval)
    raise SystemExit(f"remote job exceeded {timeout_min} min; session left running for inspection")


def fetch(session, out_dir):
    if out_dir.exists() and any(out_dir.iterdir()):
        raise SystemExit(f"{out_dir} is not empty; pick a fresh directory so runs never mix")
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / "result.tar.gz"
    colab("download", "-s", session, f"{REMOTE}/result.tar.gz", str(archive))
    with tarfile.open(archive) as tar:
        tar.extractall(out_dir, filter="data")
    archive.unlink()


def stop(session):
    remote_python(session, f"import shutil; shutil.rmtree('{REMOTE}', ignore_errors=True)")
    colab("stop", "-s", session)
    if session_exists(session):
        raise SystemExit(f"session {session} still listed after stop")
    ledger(f"{session}:stop")


def main():
    parser = argparse.ArgumentParser(description="Run song-transcribe models on a Colab GPU")
    parser.add_argument("song", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--session", default="song-transcribe")
    parser.add_argument("--gpu", default="T4")
    parser.add_argument("--steps", default="sheetsage2,muscriptor,stems,game,beats,crepe",
                        help="any of sheetsage2,muscriptor,stems,game,beats,crepe; game and crepe need stems or --vocals")
    parser.add_argument("--vocals", type=Path, help="existing vocal stem for the game and crepe steps")
    parser.add_argument("--muscriptor-model", default="large")
    parser.add_argument("--timeout-min", type=float, default=60)
    parser.add_argument("--interval", type=float, default=30)
    parser.add_argument("--keep", action="store_true", help="leave the runtime up for another song")
    args = parser.parse_args()
    start(args.session, args.gpu)
    launch(args.session, args.song.resolve(), args.steps, args.muscriptor_model,
           args.vocals.resolve() if args.vocals else None)
    state = wait(args.session, args.timeout_min, args.interval)
    fetch(args.session, args.out)
    failed = [k for k, v in state["steps"].items() if v["state"] != "done"]
    print(f"downloaded to {args.out}; failed steps: {failed or 'none'}")
    if not args.keep:
        stop(args.session)


if __name__ == "__main__":
    main()
