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
- Claude limits: `~/.config/agent-usage/claude.json`, written by the Claude Code status line on each render. T3 and SDK sessions do not render a status line, so this can be stale or missing; the report prints its age, and a snapshot older than one hour is ignored (Claude reads as unknown) so a stale percentage never moves routing.
- Claude burn: billed and cache-read tokens summed from `usage` fields in `~/.claude/projects/*/*.jsonl` over the last 5 hours and 7 days, cached incrementally in `claude-token-cache.json`.
- Colab: `colab usage` through the `colab-gpu` ledger module.

Per window the verdict compares percent used with percent of the window elapsed: `OK` when used is at most elapsed + 10, `AHEAD` above that, `STOP` at 90% used or when the provider reports the limit reached.

## Route

Follow the `routing:` line:

| Claude | Codex | Main thread (thinker) | Side threads, delegates, subagents (writers) |
|---|---|---|---|
| OK or unknown | any | `claude-opus-5-5` medium | `claude-sonnet-5-5` medium |
| AHEAD | any | `claude-opus-5-5` medium | `claude-sonnet-5-5` medium, narrower fan-out |
| STOP | any | `gemini-4-neon` low | `gemini-4-hydrogen` medium |

OpenAI models (Codex Sol, Luna, any `gpt-*`) are never routed, as main, side or fallback. The Codex window is still read and reported.

- A user order to hold a model (for example Sonnet while Codex is low) is written as one routing line in `~/.config/agent-usage/route-pin.txt`. The check and the delegate hook then use that line instead of the table, and still print the real verdicts. Delete the file to unpin. Say in the usage line when a pin overrides a STOP. An order to switch "all working sessions" covers delegates and side threads; mains stay on the main-thread model unless the order names them. Execute a switch or stop order at once across every unsettled thread, idle and running: interrupt each active turn on the wrong model, switch it, send it one message to continue where it stopped, and never answer the order with a menu of options. Never quote a usage percentage without its age; unknown beats stale.
- A T3 run keeps the model selected when it was queued and reapplies it when it starts, so runs queued before a switch revert the thread. After a model switch, read the thread's model back again once every queued run has started, and repeat the switch if it reverted.
- Apply the route to new threads and delegates. Without a user order, never restart a running worker to change its model; switch at its next run.
- On Claude `AHEAD`, cut fan-out width: run independent units serially or in fewer children.
- Colab `ASK` (under 50 CU): ask the user before creating a runtime.
- A provider error saying the usage limit was reached overrides the table: rerun the check and route away from that provider at once.

## Report

- Put one usage line in the final message of any task that started threads, delegates, fan-out or Colab runtimes: Codex weekly percent and verdict, Claude data age or token burn, Colab CU spent, and the route used.
- When a route changes because of usage, say which provider moved and why in one line.
