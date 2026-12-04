---
name: colab-gpu
description: Run heavy GPU work (Whisper large-v3 ASR, source separation, audio LLMs, 3D reconstruction, NVENC encodes) on Google Colab through the installed `colab` CLI, with every runtime's compute units and hours recorded. Use whenever a job would be slow or impossible on this Mac's MPS, when the user says Colab, GPU, A100, T4 or L4, or before creating, reusing or stopping any Colab session.
---

# Colab GPU

Colab is the approved GPU route. The account holds a finite compute-unit (CU) balance; every runtime spends it whether it computes or idles. Use it when it pays, and record what it costs.

## When to use it

- Use Colab when the local run is measured or documented to take much longer than the Colab run (more than about 3x), or the model does not run on MPS.
- Keep short jobs, CPU-bound work, composition and final encodes local unless a measured Colab run beats them.
- One runtime per task. Reuse a running session for the same task instead of creating another.
- Accelerator: T4 by default. L4 or A100 only when T4 is measured too slow or out of memory for this job; state the measurement when choosing it.
- Never run `colab pay`, buy compute units or change the subscription.

## Track every runtime

Ledger script: `scripts/colab_ledger.py`. It appends balance snapshots to `~/.config/colab-cli/usage-ledger.tsv` and reads session lifetimes from the CLI's own history in `~/.config/colab-cli/history/`.

1. Before `colab new` or `colab run`: `python3 scripts/colab_ledger.py snapshot <session-name>:start`. If the balance is under 50 CU, ask the user before starting a runtime.
2. Name the session after its job (`-s mirapa-asr`), so history and ledger rows map to the task.
3. Give every remote job a bounded lifetime and read its progress from its own output. Never leave a runtime polling or idle.
4. After the results are downloaded and verified locally, `colab stop -s <name>`, confirm it is gone with `colab sessions`, then `python3 scripts/colab_ledger.py snapshot <session-name>:stop`.
5. In the final message for the task, report the CU spent (start minus stop balance) and the runtime hours per accelerator.
6. For a usage question or a daily review, run `python3 scripts/colab_ledger.py report --days N`. It lists every session with accelerator, start, end or RUNNING, and hours, then the balance trend.

## Commands

The CLI needs ADC auth and no telemetry: run it as `DO_NOT_TRACK=1 ~/.local/bin/colab --auth adc <command>`. Pass `--config <path>` only when a task needs an isolated session file. `colab readme` and `colab skill` print the bundled reference.

- `colab usage`: balance, current burn rate, active assignments.
- `colab sessions` and `colab status -s NAME`: what is running.
- `colab new -s NAME --accelerator T4`, `colab run`, `colab exec`, `colab upload`, `colab download`, `colab ssh -s NAME -- CMD`.
- `colab stop -s NAME`: release the VM.

## Shared account rules

- A session you did not create belongs to another thread. Do not stop or reuse it. If it has been RUNNING for hours with no recent history events, report it to the user with its name and hours.
- Upload only the inputs the job needs. Delete remote copies of the user's media before stopping when the job used private material.
