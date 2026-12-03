# Daily skills/config maintenance

## Tanyawats-MacBook-Pro.local
- Date: 2026-12-03. `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1`, `HOMEBREW_NO_ANALYTICS=1` set. No services, audio, browser settings, PRs, merges, deployment or paid calls.
- Reconcile: fetched live `origin/main`, fast-forwarded `fbb6bd8` to `53cceed` (4 commits, none touching local dirty paths). Preserved staged `shared/remote-skills.txt`, unstaged `shared/AGENTS.md`, `shared/core_profile.md`, `shared/skill_system.md`, untracked `meta/__pycache__/`, `tests/__pycache__/`, and `stash@{0}` to `stash@{4}` (hashes unchanged). Protected-file SHA-256 identical before/after.
- Disk: 1.8 GiB free at start; `mo clean` freed 2.72 GiB (4.1 GiB free after).
- Toolchain (`meta/update-toolchain.sh`, exit 0): no `agent-browser` installs or sessions here; `codex` 0.172.0 -> 0.173.0; skills CLI 1.10.0. Claude Code 2.1.326 is not a brew cask here, left alone. Unrelated `isen-ng/dotnet-sdk-versions` untrusted-tap warnings left alone.
- Remote update: 503 configured skills from 77 rows against `~/.agents/.skill-lock.json` (525 keys); `SKILLS_CLONE_CONCURRENCY=1 npx --yes skills@latest update <names> -g -y`. Updated 71 (lock hashes changed 71): firebase-*, google-agents-cli-*, remotion-*, hyperframes, hyperframes-cli, hyperframes-registry, stitch::{extract-static-html,manage-design-system,react-components,react-native,upload-to-stitch}, stitch-loop, anti-ui-slop, ui-ux-pro-max, react-doctor, shadcn-ui, upstash-redis-js, convex, convex-optimize, neon and others; 0 added, 0 removed. Failed 1: `react:components` (`No matching skills found`, same as prior runs). Upstream-deleted warnings preserved without removal: `stitch-design`, `resolving-merge-conflicts`, 14 hyperframes skills, `computer-use`, 5 langchain skills.
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes --verbose` exited 0; 549 skills in `~/.agents/skills`, 532 in `~/.gemini/config/skills`; Claude and Codex prompt links resolve to `shared/AGENTS.md`.
- Verification: serial `bash meta/check-harness.sh` exited 0 (6 shell suites, 19 evaluator tests, 9 parser tests). Logs in `.build/daily-maintenance-2026-12-03-local/`.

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
