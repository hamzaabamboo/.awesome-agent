---
name: agent-usage
description: Check Codex, Claude and Colab usage against their limit windows and pick the model route that keeps every provider inside its pace. Use before starting a new thread, delegate_task, subagent fan-out, scheduled agent run or Colab runtime, when a provider reports a usage limit, and whenever the user asks about usage, quota, limits, budget or which model to run.
---

# Agent usage

The plans are finite: Codex has a weekly window, Claude has 5-hour and weekly windows, Colab has a compute-unit balance. Spend them at a pace that lasts until each window resets, and move work between providers before one runs out.

## Check

Run `python3 scripts/agent_usage.py` (add `--no-colab` when no GPU work is planned, `--json` for machine output). It writes the latest result to `~/.config/agent-usage/state.json`.

Sources, all local:
- Codex: the `rate_limits` record in the newest `~/.codex/sessions` rollouts (tail only, no conversation content).
- Claude limits: `~/.config/agent-usage/claude.json`, written by the Claude Code status line on each render. T3 and SDK sessions do not render a status line, so this can be stale or missing; the report prints its age.
- Claude burn: billed and cache-read tokens summed from `usage` fields in `~/.claude/projects/*/*.jsonl` over the last 5 hours and 7 days, cached incrementally in `claude-token-cache.json`.
- Colab: `colab usage` through the `colab-gpu` ledger module.

Per window the verdict compares percent used with percent of the window elapsed: `OK` when used is at most elapsed + 10, `AHEAD` above that, `STOP` at 90% used or when the provider reports the limit reached.

## Route

Follow the `routing:` line:

| Claude | Codex | Main thread (thinker) | Side threads, delegates, subagents (writers) |
|---|---|---|---|
| OK or unknown | any | `claude-opus-5-5` medium | `claude-sonnet-5-5` medium |
| AHEAD | any | `claude-opus-5-5` medium | `claude-sonnet-5-5` medium, narrower fan-out |
| STOP | OK | `gpt-6.1-sol` medium | `gpt-6-luna` max |
| STOP | AHEAD or unknown | `gpt-6.1-sol` medium | `gpt-6-luna` medium |
| STOP | STOP | `gemini-4-neon` medium | `gemini-4-hydrogen` medium |

- Apply the route to new threads and delegates. Never restart a running worker to change its model; switch at its next run.
- On Claude `AHEAD`, cut fan-out width: run independent units serially or in fewer children.
- Colab `ASK` (under 50 CU): ask the user before creating a runtime.
- A provider error saying the usage limit was reached overrides the table: rerun the check and route away from that provider at once.

## Report

- Put one usage line in the final message of any task that started threads, delegates, fan-out or Colab runtimes: Codex weekly percent and verdict, Claude data age or token burn, Colab CU spent, and the route used.
- When a route changes because of usage, say which provider moved and why in one line.
