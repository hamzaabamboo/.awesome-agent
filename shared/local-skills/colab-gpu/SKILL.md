---
name: colab-gpu
description: Run heavy GPU work (Whisper large-v3 ASR, source separation, audio LLMs, 3D reconstruction, NVENC encodes) on Google Colab through the installed `colab` CLI, with every runtime's compute units and hours recorded. Use whenever a job would be slow or impossible on this Mac's MPS, when the user says Colab, GPU, A100, T4 or L4, or before creating, reusing or stopping any Colab session.
---

# Colab GPU

Colab is the approved GPU route. The account holds a finite compute-unit (CU) balance; every runtime spends it whether it computes or idles. Record what each one costs.

## When to use it

- Never run neural-network inference or training (PyTorch, MPS, ONNX models of any size: ASR, separation, transcription, beat tracking) on this Mac. It has 16 GB RAM and a near-full disk, and a local model has crashed it before. Run it on Colab even when it looks small or fast locally. All data crunching goes there too, with no exceptions: audio analysis (librosa, pYIN, onsets) and heavy evaluation scripts. Light work stays on the Mac and takes no runtime: drawing PDFs, packaging, web pages, small scripts over text or JSON. Slots are shared with other threads, so take one only for heavy work and stop it as soon as the results are down.

- Heavy work that needs no GPU (audio analysis) runs on a CPU runtime: `colab new` without `--gpu`.
- One runtime per task. Reuse a running session for the same task instead of creating another.
- Accelerator: T4 by default. L4 or A100 only when T4 is measured too slow or out of memory for this job; state the measurement when choosing it.
- Never run `colab pay`, buy compute units or change the subscription.

## Track every runtime

Ledger script: `scripts/colab_ledger.py`. It appends balance snapshots to `~/.config/colab-cli/usage-ledger.tsv` and reads session lifetimes from the CLI's own history in `~/.config/colab-cli/history/`.

1. Before `colab new` or `colab run`: `python3 scripts/colab_ledger.py snapshot <session-name>:start`. If the balance is under 50 CU, ask the user before starting a runtime.
2. Name the session after its job (`-s mirapa-asr`), so history and ledger rows map to the task.
3. Give every remote job a bounded lifetime and read its progress from its own output. Never leave a runtime polling or idle.
   - Launch any job longer than a few minutes detached (`nohup <cmd> > /content/<job>.log 2>&1 &`) and print per-epoch or per-step timing to that log. A long job inside a `colab exec` cell blocks the kernel, so nothing else can be checked, and piping exec output through `tail` hides all progress until it exits.
   - In the smoke run, measure throughput and GPU utilization (`nvidia-smi`, `top`). If the input pipeline holds the GPU near 0% (the standard T4 has 2 vCPUs), shrink or cache inputs before the full run.
4. After the results are downloaded and verified locally, `colab stop -s <name>`, confirm it is gone with `colab sessions`, then `python3 scripts/colab_ledger.py snapshot <session-name>:stop`.
5. In the final message for the task, report the CU spent (start minus stop balance) and the runtime hours per accelerator.
6. For a usage question or a daily review, run `python3 scripts/colab_ledger.py report --days N`. It lists every session with accelerator, start, end or RUNNING, and hours, then the balance trend.

## Commands

The CLI needs ADC auth and no telemetry: run it as `DO_NOT_TRACK=1 ~/.local/bin/colab --auth adc <command>`. Pass `--config <path>` only when a task needs an isolated session file. `colab readme` and `colab skill` print the bundled reference.

- `colab usage`: balance, current burn rate, active assignments.
- `colab sessions` and `colab status -s NAME`: what is running.
- `colab new -s NAME --gpu T4` (the flag is `--gpu`; `--accelerator` does not exist), `colab run`, `colab exec -s NAME -f script.py`, `colab upload -s NAME LOCAL REMOTE`, `colab download -s NAME REMOTE LOCAL`.
- `colab ssh` needs a local SSH public key; without one, launch detached jobs from a short `colab exec -f` script that calls `subprocess.Popen("nohup ... &", shell=True)`.
- faster-whisper/CTranslate2 on the CUDA 13 runtime (checked 2026-12-19): install `nvidia-cublas-cu12 'nvidia-cudnn-cu12==9.*'` and start the job with `LD_LIBRARY_PATH=/usr/local/lib/python3.13/dist-packages/nvidia/cublas/lib:/usr/local/lib/python3.13/dist-packages/nvidia/cudnn/lib`; pin `'av>=15,<17'` or decode_audio fails on `metadata_errors`. kotoba-whisper-v2.0-faster dumps core with `word_timestamps=True`; use it for text only.
- `colab exec` gives up after 30 s without output: pass `--timeout N`, or detach the job and poll its log.
- A `colab exec` call cut off by its timeout reports no failure, and the next download returns the output of the previous run. Delete the old output before starting, end the log with an exit marker, and check that the result covers the current inputs.
- Large single uploads and downloads time out (seen from about 10 MB): send files one by one, retry, and leave out of the download anything already on the Mac.
- Pack archives on the Mac with `COPYFILE_DISABLE=1 tar ...`; otherwise `._` files land next to every file and break globs.
- No T4 because another thread holds it: `colab new -s NAME --high-mem` gives 8 CPU cores and 50 GB. OpenVINO with `PERFORMANCE_HINT: THROUGHPUT` ran an ONNX speaker model 1.8 times faster there than onnxruntime in 8 processes, with equal output (measured 2026-12-23).
- A poll can fail with a local `RuntimeError: Connection was lost.` while the remote job is fine. Decide that a job crashed from its own log, not from a traceback in the poll output.
- `pkill` can leave a detached job running and using cores. Kill it by PID and confirm with `ps` before starting the next one. `pkill -f name.py` also kills the shell that runs it when `name.py` stands anywhere in the same command, and everything after it is lost without an error: write the pattern as `name.p[y]`, or start the next job in a separate `exec`.
- `colab stop -s NAME`: release the VM.

## Shared account rules

- **3-runtime cap and turn order:** The account allows at most 3 concurrent runtimes. When 3/3 are active, register with `python3 scripts/colab_ledger.py queue join <job>` and stop/yield (`External blocker: Colab is full (3/3 runtimes active); queued at #<pos>.`) instead of polling every minute. Run `colab_ledger.py queue leave <job>` when releasing a slot or abandoning the wait.
- **Do not judge idle state from CLI history:** A session you did not create belongs to another thread; never stop or reuse it. CLI history (`~/.config/colab-cli/history/`) does not record SSH traffic, so an empty or old history does not mean a `RUNNING` runtime is finished — check live remote activity (`ps` / `nvidia-smi`) or ask its owning thread before reporting it idle.
- Upload only the inputs the job needs. Delete remote copies of the user's media before stopping when the job used private material.
