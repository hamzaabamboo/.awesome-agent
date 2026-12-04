# Scoped sync experiment — 2026-11-11

Implemented `--skills-only` in the canonical sync engine. Normal full-sync semantics are unchanged. Scoped mode skips command/rule resets, Hermes setting changes and legacy-link cleanup; it still rebuilds managed skill targets, regenerates prompts and follows the existing remote-install switch. It is not a non-destructive replacement for managed skill rebuilds.

Executed the real `meta/sync.sh` against two fresh repository-owned target directories with an actual flat skill source and sentinel files. No mocked installer or simulated filesystem; remote installs disabled in both arms. Real user agent directories were not targeted.

- Normal sync preserved 0/3 sentinels; scoped sync preserved 3/3 byte-for-byte.
- Both modes produced generated skills; scoped prompt and skill symlinks resolved to actual generated files.
- Three additional scoped runs produced identical file hashes and symlink targets.
- Scoped dry-run left the target snapshot unchanged.
- Scoped `--clean` failed before changing the target snapshot.
- Council caught a defect in the newly added scoped path, not an additional delivered improvement: `.claude/skills` pointing at `.agents/skills` caused exit0 with an unreadable generated skill. Added a preflight rejection for symlinked `.claude/skills`. Canonical and external-target regression fixtures now reject before mutation; whole-fixture file/link snapshots remain identical.
- Existing argument/preservation, transformation and prompt-unification suites passed serially; whitespace check passed.

The single fixture timings (0.448s normal, 0.240s scoped) are diagnostic only, not a performance benchmark or general speedup claim. Primary result is preservation and an explicit supported scope, eliminating the need for an extracted-function driver for this use case.

Reproduce the durable checks: `DO_NOT_TRACK=1 DISABLE_TELEMETRY=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 bash tests/test_sync_args.sh`.

Use: `DO_NOT_TRACK=1 SKIP_REMOTE_SKILLS_INSTALL=true ./meta/sync.sh --skills-only --yes`. This command targets actual managed configuration when run without target overrides; it was not run against the user's home during this experiment.

Changes remain local. No commit, push, global config deployment, skill installation or maintenance-automation modification performed.
