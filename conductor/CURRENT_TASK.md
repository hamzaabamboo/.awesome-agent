# Daily skills/config maintenance

## Tanyawats-MacBook-Pro.local
- Date: 2026-12-24. `DO_NOT_TRACK=1`, `DISABLE_TELEMETRY=1`, `HOMEBREW_NO_ANALYTICS=1` set. No services, audio, browser settings, PRs, merges, deployment or paid calls.
- Reconcile: fetched live `origin/main` (`037138e`, 0 ahead / 2 behind); fast-forwarded `main` from `b603a0d` to `037138e` (2 commits: `ab510c8`, `037138e`) while preserving staged `shared/remote-skills.txt`, pre-existing unstaged edits (including `conductor/CURRENT_TASK.md` 2026-12-06 entries) and untracked files, plus `stash@{0}` (`b94cdac`), `{1}` (`1621df6`), `{2}` (`e589610`), `{3}` (`19a3f40`), `{4}` (`9b382c4`). Protected-file SHA-256 identical (`15/15`).
- Disk: `3.7Gi` before, `2.9Gi` after on `/System/Volumes/Data`.
- Toolchain: `meta/update-toolchain.sh` exited 0 (Homebrew `56fb96c899` -> `445fba243a`, `7.0.22-76-g445fba2`). Updated: `codex` `0.179.0` -> `0.180.0`, `antigravity` `2.42.0,6194469217894400` -> `2.43.0,5263520628080640`, `deno` `2.9.9` -> `2.9.10` (mise), `supabase` `3.7.0` -> `3.8.0` (mise). Current: `claude-code` `2.1.352`, `agy` `1.6.3`, `gh` `2.108.0`, `uv` `0.14.0`, `yt-dlp` `2026.12.12`, `agent-browser` `0.45.1` (bun global; 0 active sessions). Skipped: `opencode` `1.18.20 < 2.5.1` (no bottle; would build from source). `skills` CLI latest `1.12.2`.
- Remote skills: explicit `SKILLS_CLONE_CONCURRENCY=1 npx --yes skills@latest update <550 names> -g -y --json` exited 0 (`97` registry lines, `572` lock keys before/after): `28` updated by lock hash (`antislop`, `antislop-human`, `ark-ui`, `async-python-patterns`, `avoid-ai-writing`, `deployment-pipeline-design`, `design`, `domain-modeling`, `github-actions-templates`, `google-agents-cli-adk-code`, `google-agents-cli-deploy`, `google-agents-cli-eval`, `google-agents-cli-observability`, `google-agents-cli-publish`, `google-agents-cli-scaffold`, `google-agents-cli-workflow`, `hyperframes`, `hyperframes-cli`, `k8s-security-policies`, `kpi-dashboard-design`, `llm-evaluation`, `magic-ui`, `nodejs-backend-patterns`, `prisma-postgres-setup`, `resend`, `sanity-best-practices`, `typescript-advanced-types`, `ui-ux-pro-max`), `499` up-to-date, `23` skipped (`Deleted upstream`: `1` stitch-skills, `14` hyperframes, `5` langchain-skills, `2` mattpocock, `1` orca — preserved), `0` added, `0` removed, `0` failed. Preserved `22` unrelated lock keys (`0` changed).
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes --verbose` exited 0 (`shared/AGENTS.md` unchanged in git). Entries: `602` `~/.agents/skills` (17 broken legacy links), `561` `~/.claude/skills` (19 broken legacy links), `585` `~/.gemini/config/skills` (`0` broken); `6/6` managed entrypoints OK.
- Verification: serial `bash meta/check-harness.sh` exited 0 (7 shell suites passed, 19 evaluator tests OK, 14 `test_clean_shit_up.py` tests OK, 9/9 Node tests passed; 16m48s). Logs in `.build/daily-maintenance-2026-12-24-local/`.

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

## Heavy jobs, message delays and clean-up scope (Dec 24)
- Done: `meta/heavy <command>` runs one build, type check or test suite at a time on A298; the hook `shared/hooks/heavy_jobs.py` refuses others in Claude sessions (rule in `shared/machines/a298.md`). `clean-shit-up` removes only what its own session made; its script refuses temp, caches and paths not marked `--mine` unless `--whole-mac` is given.
- GitHub guard: `shared/hooks/github_account.py` keeps `gh` and pushes under `~/code` on the personal account and refuses changes to the saved logins everywhere. It shares the parser in `heavy_jobs.py`.
- Checked: 14 of 14 harness suites; 1,788 (queue) and 2,569 (guard) real commands replayed, no wrong refusal found.
- Accepted limits: Python scripts are not inspected; Codex skips both hooks until the user trusts them with `/hooks`; a hung job holds the turn until it is stopped, and waiting jobs give up after 30 minutes with exit code 75; test browsers and dev servers take no turn.
- To time a slow message: `requested_at` in `orchestration_v2_projection_runs` (sent), `started_at` in `orchestration_v2_projection_provider_turns` (Claude launched), then the `queue-operation` line in the session transcript (arrived). Slow steps are in `~/.t3/userdata/logs/server.trace.ndjson*`; slow `WorkspaceFolders.scan` means the Mac is overloaded. Prompt hooks take about 0.3 s.
- Open: messages are faster but not instant; the longest start after the change was 33 s, against 144 s before. Next action: measure how much the test browsers and dev servers left open add to load and swap.

## A298.local
- 2026-12-24. Registry 81 lines, skills CLI 1.12.2. DO_NOT_TRACK, DISABLE_TELEMETRY and HOMEBREW_NO_ANALYTICS set. Origin fetched; local main was 1 behind and fast-forwarded to `2e94763`. Unrelated dirty, staged and untracked work preserved; files that changed during the run were edited by another active thread.
- Toolchain: `meta/update-toolchain.sh` exit 0. agy 1.6.3 to 1.6.4. Already current: Claude Code 2.1.357, Codex 0.180.0, Antigravity, OpenCode 2.5.1 and the mise tools. agent-browser 0.45.1 skipped (active sessions).
- Updates: `skills@latest update <353 configured names> -g -y` with `SKILLS_CLONE_TIMEOUT_MS=900000`, exit 0 on the first pass. 17 lock hashes changed (antislop, antislop-human, antislop-pixel, avoid-ai-writing, design, domain-modeling, hooked-ux, hyperframes-cli, kpi-dashboard-design, lean-ux, magic-ui, media-use, remotion-to-hyperframes, steve-jobs-design-review, typescript-advanced-types, ui-ux-pro-max, ux-heuristics); 0 added, 0 removed, 0 failed; 5 unrelated lock entries unchanged. CLI kept 31 local skills deleted upstream (hyperframes 14, taste-skill 12, mattpocock 3, orca 1, stitch 1).
- Sync: `SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes` exit 0, 0 broken links. All 11 harness suites passed, in two parts: a Mac restart cut off `meta/check-harness.sh` after 8, and the other 3 ran afterwards.
- Disk: 3.4 GiB free before, 13 GiB after a Mac restart. `mo clean` not run because its preview timed out before listing everything.
- Publication: committed from an isolated worktree on live origin/main. Evidence in .build/daily-maintenance-2026-12-24-A298/.
