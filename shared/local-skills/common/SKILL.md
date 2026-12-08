---
name: common
description: Common utilities and shared knowledge for all agents.
---

# Common Skills

This skill contains shared knowledge and utilities applicable across different contexts.

## Waiting on GitHub Actions runs

Run `scripts/gh-runs-wait.sh <owner/repo> <full-commit-sha> [timeout-seconds]` with Bash `run_in_background`. It exits once every run for that commit has completed and prints each run's conclusion, or exits 2 on timeout with the pending runs. Pass the full SHA; `gh run list --commit` does not match short SHAs. Do not hand-write polling loops: an inline loop that fails to parse stays silent, and silence looks identical to "still running". When it exits, report the result immediately.
