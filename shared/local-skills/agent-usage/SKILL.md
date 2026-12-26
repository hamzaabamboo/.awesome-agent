---
name: agent-usage
description: Check Codex, Claude and Colab usage against their limit windows and pick the model route that keeps every provider inside its pace. Use before starting a new thread, delegate_task, subagent fan-out, scheduled agent run or Colab runtime, when a provider reports a usage limit, and whenever the user asks about usage, quota, limits, budget or which model to run.
---

# Agent usage

The plans are finite: Codex has a weekly window, Claude has a weekly window and sometimes a 5-hour one, Colab has a compute-unit balance. Spend them at a pace that lasts until each window resets, and move work between providers before one runs out.

## Check

Run `python3 scripts/agent_usage.py` (add `--no-colab` when no GPU work is planned, `--json` for machine output). It writes the latest result to `~/.config/agent-usage/state.json`.

Sources, all local:
- Codex: the `rate_limits` record in the newest `~/.codex/sessions` rollouts (tail only, no conversation content).
- Claude limits: `~/.config/agent-usage/<providerInstanceId>.json`, written by the Claude Code status line on each render. T3 and SDK sessions do not render a status line, so this can be stale or missing; the report prints its age, and a snapshot older than one hour is ignored (Claude reads as unknown) so a stale percentage never moves routing.
- Claude burn: approximate non-cache-read and cache-read tokens summed from `usage` fields in each Claude home’s project logs over the last 5 hours and 7 days, cached incrementally in `claude-token-cache.json`.
- Antigravity: live `agy -p "/usage" --output-format json` in an isolated `HOME` (symlinking only the CLI OAuth token), cached in `~/.config/agent-usage/antigravity.json` (5 min refresh on full checks; 30 min cache-only on `--route-only`).
- Colab: `colab usage` through the `colab-gpu` ledger module.

Per window the verdict compares percent used with percent of the window elapsed: `OK` when used is at most elapsed + 10, `AHEAD` above that, `STOP` at 90% used or when the provider reports the limit reached.

## Route

Use JSON targets for model selection only. Prompt hooks run `--route-only --json` and refresh `route.json` without token scans or Colab. These are event-driven checks. T3 can start a queued run outside the hooks.

- Tiers by task type (Claude / Codex / Antigravity):
  - Top, for main threads, design, hard technical work, coordination and synthesis: `claude-opus-5-6` / `gpt-6.1-sol` / `gemini-4-neon`.
  - Low, for plain coding, data crunching and reading (most subagents): `claude-sonnet-5-6` / `gpt-6.1-terra` / `gemini-4-hydrogen`.
  - Effort is never low. Medium is the floor; the router raises it to high when the chosen account's used% is below its elapsed% on every window (quota that would expire unused). The router's JSON `targets` carry `flagship` and `main` (both the top tier) and `side`/`small` (low tier).
  - Never pick a larger model yourself, also not for design or for a job that failed. On Claude nothing stands above Opus. `gpt-6.3-astra` and `gemini-4-carbon` run only when the user names them for that job. `shared/hooks/model_rule.py` refuses the Claude one.
- Accounts in T3: `claudeAgent` is the personal Claude login (`~/.claude`, overage allowed, so keep it under 95%) and `codex` is Codex. A machine with a second, organization-managed Claude login (`~/.claude-work`) names it in `~/.config/agent-usage/accounts.json` as `{"managed": "<providerInstanceId>"}`. Without that file the router uses only the other accounts. The user's own names for the accounts are in `shared/machines/<hostname>.local.md`. Live Claude limits are in the `rate_limit_info` events of `~/.t3/userdata/logs/provider/events.<threadId>.log`.
- The managed account takes every tier unless it is at STOP or the job is maintenance. Otherwise rank `claudeAgent` and `codex` by verdict (OK, UNKNOWN, AHEAD), then by least over pace (used% minus elapsed% on the worst window). When nothing is left, use Antigravity.
- Drain order: when the user wants one Claude account used up by a date, write `{"account": "<providerInstanceId>", "until": <Unix seconds>}` to `~/.config/agent-usage/drain.json`. Until then that account is first, the other Claude account is the fallback, every tier is Opus at high effort, the ceiling for any run except manager threads (xhigh), and an account counts as full only at 100% or when the provider rejects it (95% if overage is billed). It ends by itself at `until`. Runs already going stay on their account; only new runs follow it.
- The prompt hook runs the built copy at `~/.agents/skills/agent-usage` (`.build/skills/agent-usage`). After editing this skill, deploy it with `./meta/sync.sh --yes` and confirm the hook's route line changed.
- For a job the managed account cannot run (including personal, job-search, freelance or other outside-work projects), use `--maintenance` with every route check, even under a drain or "all sessions" order; `shared/machines/<hostname>.local.md` lists those jobs. It excludes the managed account across all tiers and only selects models. Prompt hooks add it automatically when a request matches `maintenance` (regex) or the session `cwd` matches `personal_projects` (list of project names or regexes) in `accounts.json`.
- For a provider rejection record the reset as Unix seconds in `~/.config/agent-usage/<providerInstanceId>.stop` for either Claude account. Never attribute the old combined snapshot to either login.
- A T3 run keeps the model selected when it was queued and reapplies it when it starts, so runs queued before a switch revert the thread. After a model switch, read the thread's model back again once every queued run has started, and repeat the switch if it reverted.
- Apply the route to new threads and delegates. Without a user order, never restart a running worker to change its model; switch at its next run.
- Quota never cancels work, denies dispatch, reduces concurrency or changes assignments. If the checker fails, continue with personal defaults. On provider rejection switch models and continue the same task.
- Colab `ASK` (under 50 CU): ask the user before creating a runtime.
- A provider error saying the usage limit was reached overrides the table: rerun the check and route away from that provider at once.

## Report

- Put one usage line in the final message of any task that started threads, delegates, fan-out or Colab runtimes: Codex weekly percent and verdict, Claude data age or token burn, Colab CU spent, and the route used.
- When a route changes because of usage, say which provider moved and why in one line.
