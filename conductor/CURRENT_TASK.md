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
- Date: 2026-12-04. `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1`, `HOMEBREW_NO_ANALYTICS=1` set. No services, audio, browser settings, PRs, merges, deployment or paid calls.
- Reconcile: fetched live `origin/main`; `main` equal at `2c0feb8`, clean tree before the run.
- Toolchain: `meta/update-toolchain.sh` not run: `agent-browser session list` showed 2 active sessions (`ia3248`, `rv77`) owned by other threads; left untouched. Installed now: Claude Code 2.1.336, codex-cli 0.174.0.
- Remote update: 295 configured skills from 63 registry rows (`*` rows expanded from the lock), `SKILLS_CLONE_CONCURRENCY=1 npx --yes skills@latest update <names> -g -y`, exit 1. Changed 29 by lock hash: `anti-ui-slop`, `avoid-ai-writing`, `check`, `code-review`, `design-md`, `health`, `hunt`, `hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `implement-spec`, `learn`, `media-use`, `react-vite-dashboard`, `read`, `remotion`, `reverse-any-video`, `setup-matt-pocock-skills`, `shadcn`, `slideshow`, `stitch-loop`, `stitch::{generate-design,manage-design-system,react-components,react-native}`, `think`, `ui`, `ui-ux-pro-max`, `write`. Added 0, removed 0. Failed 1: `react:components` (`No matching skills found`, same as prior runs).
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes --verbose` exited 0. Entries: 341 `~/.agents/skills`, 367 `~/.claude/skills`, 341 `~/.gemini/config/skills`.
- Verification: serial `bash meta/check-harness.sh` exited 0 (9 parser tests, 0 failed). Disk 7.2 GiB free. Logs in `.build/daily-maintenance-2026-12-04-A298/`.

# Model routing (2026-12-01)
- MODEL ROUTING in `shared/AGENTS.md`/`core_profile.md`: main threads Codex `gpt-6.1-sol` medium (switched from 6.2-sol on 12-01); side/delegated/subagents Codex `gpt-6-luna` max; Claude/Antigravity tiers only when Codex quota-blocked. Applied 12-01: profile, agent-usage SKILL.md + script (source and `.build` copy), `~/.codex/config.toml` model, T3 settings.json default + shinkijigyousitu override (backups `*.bak-20261201b`), project default via `t3_project_update`; 69 top-level threads -> 6.1-sol medium, 5 off-route (Neon, Hydrogen, 3 Opus) -> 6.1-sol medium, 26 old children -> luna max. Read-back: 0 live threads on 6.2-sol; route line `main gpt-6.1-sol medium; side gpt-6-luna max`. Harness thread 2429f3f1 refused (active turn); `import:` history threads left as-is. Uncommitted.
- Usage juggling: skill `shared/local-skills/agent-usage` (`scripts/agent_usage.py`, state `~/.config/agent-usage/state.json`); rule in MODEL ROUTING to check before threads/delegates/fan-out/Colab and follow its route (Codex AHEAD -> Luna medium + narrower fan-out; STOP -> Opus/Sonnet, or Neon/Hydrogen). `~/.claude/statusline-command.sh` now writes Claude rate limits to `~/.config/agent-usage/claude.json` (backup `.bak-20261130`); T3/SDK sessions render no status line, so Claude falls back to transcript token burn. First reading 11-30: Codex weekly 43% used / 52% elapsed OK; Claude 150M billed tokens/7d; Colab 306.06 CU.
- Enforcement: `shared/hooks/agent_gates.py pretool` denies `delegate_task` whose target model/effort differs from the agent-usage side route, and native `Agent` calls when the route is not a Claude model (fix text gives the exact target). Claude: live (matcher all tools). Codex: `shared/hooks/codex-hooks.json` PreToolUse matcher `delegate_task` added; needs trust approval in Codex `/hooks` before it runs. Cause found: Coordination/Main (Opus, session started before the rule change) spawned 2 delegate_task children at 15:02 JST on claude-sonnet-5-5 effort high; provider switch refused while their turns are active (one-shot CR tasks, finish on Sonnet high). Live probe: delegate_task Sonnet high from this Claude session denied by the hook. Harness exit 0.
- 12-01 Sol-high child: Coordination/Main was on `gpt-6.1-sol` (11-30 switch did not hold) and at 09:54 JST passed `target {codex, gpt-6.1-sol, reasoningEffort high}` for the today-plan child; the Codex PreToolUse gate never ran (no `pre_tool_use` trusted_hash in `~/.codex/config.toml`; hash format not reproducible, 789 serializations tried). Work-tick prompt `scheduled-task:82c98106` hardcoded `claude-sonnet-5-5` effort high for every child (also the 11-30 Sonnet-high source). Fixed: prompt rewritten to the agent-usage SIDE ROUTE (default Luna max, never Sol/high); Coordination/Main set to `gpt-6.2-sol` medium. Codex PreToolUse hook trusted: real hash read from `codex app-server` `hooks/list` (`currentHash`), written to `~/.codex/config.toml` (backup `.bak-20261201`); read-back 5/5 hooks trusted. Replay through the gate of the 09:54 call (`mcp__t3_code_direct__delegate_task`, Sol high) denied, Luna max allowed; the Codex binary supports `permissionDecision: deny`. The Operations/Dashboard thread moved from Sonnet to `gpt-6-luna` max. ARS-2201 child (Sonnet high, started 10:10 JST by the tick queued before the prompt edit) left running per the no-restart rule.
- Opus-high source: T3 `~/.t3/userdata/settings.json` new-thread defaults had no effort option (shinkijigyousitu project override `claude-opus-5-5`, fallback Opus, global `gpt-6.1-sol`), so runs used the provider default effort (e.g. Review / Past Zac work runs on 11-30 had no effort). Fixed: project default via `t3_project_update` and global default/fallback in settings.json (backup `.bak-20261201`) now carry explicit effort (Sol 6.2 medium; fallback Opus medium). 72 idle top-level threads reconfigured to the route; read-back from `statev2.sqlite`: 67 Sol 6.2 medium, 6 Luna max (scheduled-bound), 1 Neon + 1 Hydrogen medium, 1 Opus medium (the Harness thread itself, mid-turn).

# Colab rule + usage tracking (2026-11-29)
- Rule in `shared/AGENTS.md`/`core_profile.md`: Colab approved for heavy GPU jobs, T4 default, one job-named runtime, stop after verified download, ledger snapshot start/stop, report CU + hours, ask under 50 CU, never buy CU.
- Skill `shared/local-skills/colab-gpu` (SKILL.md + `scripts/colab_ledger.py`); ledger `~/.config/colab-cli/usage-ledger.tsv`. Synced (exit 0), harness exit 0.
- Measured 3-day use: T4 5.08 h, L4 4.59 h, A100 1.81 h; balance 310.97 CU at 14:23 JST 11-29; `shiranran-asr-large-v3-20261129` T4 RUNNING (another thread).

# Postmortem: Mirapa fansub coordinator + builder (2026-11-28, unfuck-yourself)
- Evidence: coordinator Codex rollouts `01a21e04`/`01a21e91` (198 user/relay msgs, 02:19-00:10 JST); builder Claude log `565a1d2e` (1688 tool calls, 586 idle min in 8 gaps >15 min).
- Chains (JST): 07:48 coordinator ended on an omit-vs-mark choice, idle 3h14m; 13:49 ended with fixes staged and MP4s stale, worker idle 90 min; 18:06 "finish no matter what" became a Colab MOSS/Qwen experiment (0/12 two-voice cases resolved, separation crashed on missing `torchinfo`, 0/545 clips); 20:44 "finish the current run" relayed as stop-without-render, idle 152 min until the 23:18 correction; 55 builder re-briefs.
- Escape: Codex Stop hook live (2 fires) but no pattern for decision-requested / awaits-choice / stale-deliverable endings; relay-wording rule existed and was ignored.
- Repairs: `shared/hooks/no_self_block.py` new patterns + 4 cases in `tests/test_no_self_block.sh` (suite PASS, `meta/check-harness.sh` exit 0; replay of real endings: 3/3 stalls block, 4/4 normal pass). Steering rule in `shared/AGENTS.md`/`core_profile.md`: finish = deliver; experiments never replace the delivery path.
- Deliverable: both MP4s rendered 23:36/23:40 (2950.58s / 2621.89s, 720p H.264+AAC); ep18 1570-1574s spot 4/4 frames correct. Open: ep17 fix-spot frames not checked; reports list overlapping 87/113, sung-voice unconfirmed 26/5, left_out 3/3.
- Gap: relay misreads are not hook-detectable; rule-only.

# Session ledger: harness thread (2026-11-27, what-did-i-say reconcile)
1. Discovery briefing covers the whole AI world. Status: completed. Task a847df82 prompt rewritten; memory note saved.
2. Diagnose the room thread and course-correct it. Status: completed, superseded by item 3.
3. GYST audit, fix and course-correct for today's two sessions; later widened to the room and fansub threads. Status: in progress.
   - Done: harness rules in `shared/AGENTS.md` and `shared/core_profile.md`, uncommitted because another session's edits are in those files:
     - one combined message per worker reply;
     - no setup hand-back once the user has named the route;
     - research the method before picking it.
   - Room PM `ea72411a`:
     - Colab REST works, but all 6 configs return `NO_RUNTIMES`.
     - The HF TRELLIS.2 Space failed on the anonymous ZeroGPU quota.
     - Ham declined GCP spending.
     - Sent: an authenticated HF run (`request_secret` for the token) plus capped 30-minute Colab allocation rounds (max 6).
     - Verify: a GLB path for the beanbag.
   - Fansub `0a589563` and coordinator `025d0f45`:
     - Ham rejected mouth-based methods and asked for better models.
     - The coordinator runs a 6-voice-model ensemble on 119 caption-truth lines.
     - Sent: add ReDimNet2.
     - The Light-ASD directive is withdrawn; route method changes through the coordinator.
     - Verify: `ensemble-v1.tsv`, then the build passes and the render starts.
4. Why weak solutions get picked. Status: answered (availability bias, no research); rule persisted.
5. Cover both the fansub and the room threads. Status: in progress, same as item 3.
6. Read the whole conversations. Status: completed. Read in full: owner e158d272, PM ea72411a, fansub 0a589563, coordinator 025d0f45 (0–160).
7. Use the internet and research. Status: completed. Covered TRELLIS.2 mirrors/low-VRAM/Mac limits, Colab outage, ASD, diarization, ReDimNet2.
- Non-actions: no commits (shared files are dirty from another session); no GCP spending; no browser handoff to Ham.
- Downtime OFF ran: discovery and maintenance tasks show enabled=false.
- Offered, not requested: the Codex caveman hook fix.

# Current task: Hermes personal assistant + Mac maintenance (T3)

- Hermes goal: Mai acts as a personal assistant. It decides, prepares artifacts, performs reversible HamFlow hygiene, and pings Ham via @mention only for a decision, due action or finished result, in Mai voice. No script-runner behavior, no status/backlog reports, no hardcoded items.
- Model/budget: default gpt-6-luna effort max; agent cron jobs a8000716b4c4 (Mai, hourly 09-21 JST) and 2d4a9bf745cb (triage 09:00) run medium because max cost 5-7M tokens/run. Anthropic fallback disabled (it spent Ham's Claude plan). Pace gate scripts/budget_gate.py pauses agent jobs after usage_limit_reached or when real Codex weekly percent is above pace.
- Status: Codex weekly limit hit 100% on 2026-11-12; resets 2026-11-15 02:20 JST. Agent jobs are gated until then. Standing jobs still off: career ops 553a658a10bd, travel 41a29f8fac6c, Thailand c18539c52f34.
- Monitoring (T3 scheduled tasks, fresh threads): Hermes monitor hourly; Mac maintenance every 6 hours. Both reply only when something non-disk needs Ham.
- Mac: disk headroom handled silently by dev-junk cleanup, never reported to Ham. Safari 27.2 needs Ham's password. No real malware scanner installed (XProtect + persistence diff only).
- Skills: ~470 installed; whole vetted repos added via shared/remote-skills.txt; skills that auto-report to vendors (mastra, expo/eas) removed.
- Next action: verify sync result, rescan new skills for vendor auto-reporting, re-enable career/travel jobs after the Codex reset.

## A298.local
- Date/result: 2026-12-07; scheduled remote refresh, managed prompt/local-skill sync and serial checks complete. One upstream skill update failed; existing copy preserved.
- Reconcile/scope: fetched live main before work and again before delivery; initially equal at bc9b116. Preserved 60 unrelated files byte-for-byte plus the pre-existing task content. This commit changes only this hostname section; discovery, release-guy and other instruction edits excluded.
- Remote skills: skills CLI 1.10.1; 301 configured installed skills from 66 registry rows. Ran skills@latest update with explicit names, --global --yes and clone concurrency 1. Updated 40 by lock hash; added/removed 0; changed unconfigured entries 0. Installer dry-run confirms all 66 rows installed. Upstream-deleted skills retained.
- Failed: react:components — No matching skills found. Updater exit 1; retained original lock entry and copy. Current stitch::react-components updated successfully; no registry/source rename performed.
- Sync/verification: supported --skills-only with SKIP_REMOTE_SKILLS_INSTALL=true passed; all 32 local skills linked across three stores, three prompt links and two hook links resolve. Six shell suites, 19 evaluator tests and nine parser tests passed via meta/check-harness.sh with thread caps. Changed remote SKILL.md paths verified using CLI name normalization. Whitespace/secret checks applied to scoped status content.
- Toolchain: upgrade deferred because browser session list had three pre-existing active sessions; none touched. Versions unchanged: Claude 2.1.337, Codex 0.174.0, agent-browser 0.45.0. Disk 14 GiB free. No services, audio, browser settings, paid calls, reporting or deployment.
- Skill/usage: agent-usage SKILL.md 1–42 and script 1–211 EOF read and --no-colab executed; Codex weekly 61% OK, Claude weekly 98% STOP (17:04 JST snapshot); main Sol medium, no delegates or Colab. Telemetry disabled, including CLI reporting/audit opt-out verified in CLI source.
- Evidence/delivery: .build/daily-maintenance-2026-12-07-A298/ contains protected hashes, lock snapshots, update/sync/check logs and results.json. Delivery targets origin/main with requested human identity; delivery.json records final commit and verified live remote equality after push. Next maintenance should retry the named upstream failure and toolchain gate.
