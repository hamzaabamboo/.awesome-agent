# Skills CLI1.9.0 isolated comparison

Frozen before execution,2026-11-17. Baseline1.8.1 versus candidate1.9.0. Synthetic skill sources only; fresh per-version HOME/XDG/project directories, explicit Claude and Codex agents (two destinations exercise symlink placement), no global live mutation. DO_NOT_TRACK=1,DISABLE_TELEMETRY=1, clone concurrency1, no npm lifecycle scripts/audit/funding. Sequential cases.

Cases and acceptance:
1. Same-name coexistence: install sourceA prototype, then sourceB prototype renamed emil-prototype. Pass if both contents survive, renamed frontmatter/lock key original name correct, sibling reference retained. Record internal prose reference behavior separately; no claim of semantic routing repair.
2. Symlinked Claude skill root: project .claude/skills points at fixture-owned directory. Pass if installed agent link resolves to canonical installed skill, root symlink preserved, sentinel untouched.
3. Git provenance: install fixture Git repository through file URL, then advance source. Pass if lock records installed commit and install restore retains that content rather than latest. Explicit update must advance it. No remote fetches beyond initial public package download.
4. Concurrent local lock writes: one seed entry then two concurrent distinct CLI adds in a fixture project, capped at2 processes. Pass if valid lock retains both entries and both skill paths. Three independent fresh projects per version. This is bounded contention evidence, not crash/interruption proof.

Report each case independently with actual exits, runtime and artifacts. Unsupported baseline flags fail capability acceptance, not generic quality. Freeze acceptance before runs; no held-out/general intelligence claim, no paid model usage. Crash safety remains source-only unless a faithful interruption experiment is performed. Protect live global lock, existing dirty files, registry, engine and maintenance task content except canonical scope update. No live adoption, maintenance, commits or pushes.
