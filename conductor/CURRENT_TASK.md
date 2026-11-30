# Daily skills/config maintenance

## Tanyawats-MacBook-Pro.local
- Date: 2026-11-30. `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1`, `HOMEBREW_NO_ANALYTICS=1` set. No services, audio, browser settings, PRs, merges, deployment or paid calls.
- Reconcile: fast-forwarded `main` (`ae7b9a1` to the fetched `origin/main`) via temporary stash with `--index` pop. Preserved staged `shared/remote-skills.txt`, unstaged `shared/AGENTS.md`, `shared/core_profile.md`, `shared/skill_system.md`, untracked `meta/__pycache__/`, `tests/__pycache__/`, and `stash@{0}` to `stash@{4}`.
- Toolchain (`meta/update-toolchain.sh`, exit 0): `agent-browser` not installed here, so no session conflict; brew cask `codex` current; `skills@latest` 1.9.1. Unrelated `isen-ng/dotnet-sdk-versions` untrusted-tap warnings left alone.
- Remote update: selected 503 configured skills from 77 rows against `~/.agents/.skill-lock.json` (525 keys); ran `SKILLS_CLONE_CONCURRENCY=1 npx --yes skills@latest update <names> -g -y`. Changed 23: `ai-sdk`, `antislop`, `antislop-human`, `hyperframes`, `hyperframes-cli`, `jira-tickets`, `linear-tickets`, `orca-cli`, `orca-emulator`, `orca-emulator-android`, `orca-jira`, `orca-linear`, `orca-per-workspace-env`, `orchestration`, `resend`, `stitch::extract-static-html`, `stitch::react-components`, `stitch::react-native`, `stitch::upload-to-stitch`, `to-tickets`, `typescript-mcp-server-generator`, `ui-ux-pro-max`, `upstash-redis-js`; 0 added, 0 removed; 1 failed (`react:components`: `No matching skills found`). Upstream-deleted warnings (stitch-skills, mattpocock/skills, hyperframes, orca, langchain-skills) preserved without removal.
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes --verbose` exited 0; 549 skills in `~/.agents/skills`, 532 in `~/.gemini/config/skills`.
- Verification: serial `bash meta/check-harness.sh` exited 0 (6 shell suites, 19 evaluator tests, 9 parser tests). Protected-file hash comparison not run this pass.

## A298
- Date: 2026-11-27. `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1`, `HOMEBREW_NO_ANALYTICS=1` set. No services, audio, browser settings, PRs, merges, deployment or paid calls.
- Reconcile: fast-forwarded `main` from `7e1bc5c` to `ae7b9a1` with `--ff-only`. Preserved: unstaged `README.md`, `shared/AGENTS.md`, `shared/core_profile.md`, `shared/hooks/agent_gates.py`, `shared/hooks/no_self_block.py`, `shared/wrappers/{claude,codex}`, `tests/test_no_self_block.sh`; untracked `conductor/discovery/`, `shared/local-skills/daily-report/`.
- Toolchain: `meta/update-toolchain.sh` exited 0, with no active `agent-browser` sessions. Already current: `claude-code@latest`, `codex`, `agent-browser` 0.45.0 on node 22.23.4 and 24.22.1. `skills@latest` resolved to `1.9.1`. The unrelated `majd/repo` untrusted-tap warning was left alone.
- Remote update: selected 251 configured skills from 46 rows in `shared/remote-skills.txt`, against `~/.agents/.skill-lock.json` (272 keys). Ran `SKILLS_CLONE_CONCURRENCY=1 npx --yes skills@latest update -g -y` with explicit names.
  - Changed 5: `ui-ux-pro-max`, `antislop`, `antislop-code`, `antislop-copywriting`, `antislop-human`. None added or removed.
  - Failed 1: `react:components` with `No matching skills found`.
  - Upstream-deleted warnings (stitch-skills, taste-skill, mattpocock/skills, hyperframes, orca) preserved without removal.
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes --verbose` exited 0. 295 skills each in `~/.agents/skills` and `~/.gemini/config/skills`. The Claude, Codex and Gemini prompt links resolve to `shared/AGENTS.md`.
- Verification: serial `bash meta/check-harness.sh` exited 0 (19 evaluator tests, 9 parser tests, shell suites OK). Logs in `.build/daily-maintenance-2026-11-27-A298/`.

# Current task: Hermes personal assistant + Mac maintenance (T3)

- Hermes goal: Mai acts as a personal assistant. It decides, prepares artifacts, performs reversible HamFlow hygiene, and pings Ham via @mention only for a decision, due action or finished result, in Mai voice. No script-runner behavior, no status/backlog reports, no hardcoded items.
- Model/budget: default gpt-6-luna effort max; agent cron jobs a8000716b4c4 (Mai, hourly 09-21 JST) and 2d4a9bf745cb (triage 09:00) run medium because max cost 5-7M tokens/run. Anthropic fallback disabled (it spent Ham's Claude plan). Pace gate scripts/budget_gate.py pauses agent jobs after usage_limit_reached or when real Codex weekly percent is above pace.
- Status: Codex weekly limit hit 100% on 2026-11-12; resets 2026-11-15 02:20 JST. Agent jobs are gated until then. Standing jobs still off: career ops 553a658a10bd, travel 41a29f8fac6c, Thailand c18539c52f34.
- Monitoring (T3 scheduled tasks, fresh threads): Hermes monitor hourly; Mac maintenance every 6 hours. Both reply only when something non-disk needs Ham.
- Mac: disk headroom handled silently by dev-junk cleanup, never reported to Ham. Safari 27.2 needs Ham's password. No real malware scanner installed (XProtect + persistence diff only).
- Skills: ~470 installed; whole vetted repos added via shared/remote-skills.txt; skills that auto-report to vendors (mastra, expo/eas) removed.
- Next action: verify sync result, rescan new skills for vendor auto-reporting, re-enable career/travel jobs after the Codex reset.
