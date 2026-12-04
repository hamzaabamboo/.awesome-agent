# Daily skills/config maintenance

## Tanyawats-MacBook-Pro.local
- Date: 2026-12-04. `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1`, `HOMEBREW_NO_ANALYTICS=1` set. No services, audio, browser settings, PRs, merges, deployment or paid calls.
- Reconcile: fetched live `origin/main`; `main` already equal at `101e157`. Preserved staged `shared/remote-skills.txt`, unstaged `shared/AGENTS.md`, `shared/core_profile.md`, `shared/skill_system.md`, untracked `meta/__pycache__/`, `tests/__pycache__/`, and `stash@{0}` (`b94cdac`), `{1}` (`1621df6`), `{2}` (`e589610`), `{3}` (`19a3f40`), `{4}` (`9b382c4`). Protected-file SHA-256 identical after sync and checks.
- Disk: 4.4 GiB free at start; two non-interactive `mo clean` runs reclaimed 523 MB and 389 MB; 4.6 GiB free after checks.
- Toolchain: no `agent-browser` install or process here. Added `claude-code` to the default casks in `meta/update-toolchain.sh` (it was never upgraded on this machine); run exit 0: `claude-code` 2.1.331 -> 2.1.332, `codex` current at 0.173.0, skills CLI 1.10.0. Unrelated `isen-ng/dotnet-sdk-versions` untrusted-tap warnings left alone.
- Remote update: 503 configured skills from 77 rows (525 lock keys), `SKILLS_CLONE_CONCURRENCY=1 npx --yes skills@latest update <names> -g -y`, exit 1. Changed 27 by lock hash: `check`, `cloud-sql-basics`, `code-review`, `design-md`, `firebase-ai-logic-basics`, `gemini-api`, `google-cloud-waf-cost-optimization`, `google-cloud-waf-security`, `health`, `hunt`, `implement-spec`, `learn`, `react-vite-dashboard`, `read`, `remotion`, `sanity-best-practices`, `setup-matt-pocock-skills`, `shadcn`, `stitch-loop`, `stitch::{generate-design,manage-design-system,react-components,react-native}`, `think`, `ui`, `ui-ux-pro-max`, `write`. Added 0, removed 0. Failed 1: `react:components` (`No matching skills found`, same as prior runs). Upstream-deleted entries preserved: `resolving-merge-conflicts`, `computer-use`, `stitch-design`, 5 langchain skills, 14 hyperframes skills.
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes --verbose` exited 0. Entries: 549 `~/.agents/skills`, 507 `~/.claude/skills`, 532 `~/.gemini/config/skills`. Claude, Gemini and Codex prompt links and both hook links resolve. Older broken links left alone: 17 in `~/.agents/skills` (2026-03-01), 19 in `~/.claude/skills` (2026-01-22 to 2026-03-01).
- Verification: serial `bash meta/check-harness.sh` exited 0 (shell suites passed, 19 evaluator tests, 9 parser tests). Logs in `.build/daily-maintenance-2026-12-04-local/`.

## A298
- Date: 2026-12-02. `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1`, `HOMEBREW_NO_ANALYTICS=1` set. No services, audio, browser settings, PRs, merges, deployment or paid calls.
- Reconcile: `git fetch` showed `main` equal to `origin/main` at `ecd5860`; nothing to merge. Preserved unrelated unstaged edits (`README.md`, `shared/AGENTS.md`, `shared/core_profile.md`, `shared/hooks/{agent_gates.py,codex-hooks.json,no_self_block.py}`, `shared/wrappers/{claude,codex}`, `tests/test_no_self_block.sh`, other sections of this file) and untracked `conductor/discovery/`, `shared/local-skills/{agent-usage,colab-gpu,daily-report}/`.
- Toolchain: `meta/update-toolchain.sh` exited 0 with no active `agent-browser` sessions. Upgraded `codex` 0.172.0 -> 0.173.0. Already current: `claude-code@latest` 2.1.334, `agent-browser` 0.45.0 on node 22.23.4 and 24.22.1, `skills@latest` 1.10.0. Unrelated `majd/repo` untrusted-tap warning left alone.
- Remote update: 251 configured skills from `shared/remote-skills.txt` (unchanged since 11-20) against `~/.agents/.skill-lock.json` (272 keys), `SKILLS_CLONE_CONCURRENCY=1 npx --yes skills@latest update -g -y` with explicit names.
  - Changed 12 by lock hash: `hyperframes`, `hyperframes-cli`, `react-doctor`, `remotion`, `shadcn-ui`, `stitch-loop`, `stitch::extract-static-html`, `stitch::manage-design-system`, `stitch::react-components`, `stitch::react-native`, `stitch::upload-to-stitch`, `ui-ux-pro-max`. None added or removed.
  - `hyperframes-cli` first failed on a GitHub clone reset (`curl 56 Recv failure: Connection reset by peer`); one retry succeeded.
  - Failed 1: `react:components` with `No matching skills found` (same as 11-30 and 12-01).
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes --verbose` exited 0. 297 skills each in `~/.agents/skills` and `~/.gemini/config/skills`; Claude and Codex prompt links resolve to `shared/AGENTS.md`.
- Verification: serial `bash meta/check-harness.sh` exited 0. Disk 8.0 GiB free after the pass. Logs in `.build/daily-maintenance-2026-12-02-A298/`.

# Current task: Hermes personal assistant + Mac maintenance (T3)

- Hermes goal: Mai acts as a personal assistant. It decides, prepares artifacts, performs reversible HamFlow hygiene, and pings Ham via @mention only for a decision, due action or finished result, in Mai voice. No script-runner behavior, no status/backlog reports, no hardcoded items.
- Model/budget: default gpt-6-luna effort max; agent cron jobs a8000716b4c4 (Mai, hourly 09-21 JST) and 2d4a9bf745cb (triage 09:00) run medium because max cost 5-7M tokens/run. Anthropic fallback disabled (it spent Ham's Claude plan). Pace gate scripts/budget_gate.py pauses agent jobs after usage_limit_reached or when real Codex weekly percent is above pace.
- Status: Codex weekly limit hit 100% on 2026-11-12; resets 2026-11-15 02:20 JST. Agent jobs are gated until then. Standing jobs still off: career ops 553a658a10bd, travel 41a29f8fac6c, Thailand c18539c52f34.
- Monitoring (T3 scheduled tasks, fresh threads): Hermes monitor hourly; Mac maintenance every 6 hours. Both reply only when something non-disk needs Ham.
- Mac: disk headroom handled silently by dev-junk cleanup, never reported to Ham. Safari 27.2 needs Ham's password. No real malware scanner installed (XProtect + persistence diff only).
- Skills: ~470 installed; whole vetted repos added via shared/remote-skills.txt; skills that auto-report to vendors (mastra, expo/eas) removed.
- Next action: verify sync result, rescan new skills for vendor auto-reporting, re-enable career/travel jobs after the Codex reset.
