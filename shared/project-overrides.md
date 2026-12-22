# Repository and project overrides

## Purpose
This repository is a **Centralized AI Agent Configuration Manager**. It aims to provide a DRY (Don't Repeat Yourself), version-controlled, and automated environment for managing profiles, skills, and extensions across multiple AI agents (Claude Code, Codex and Antigravity).

## Philosophy & Core Principles
1.  **Single Source of Truth:** All managed configurations (Markdown profiles, skill instructions, generated prompts, and local custom skills) reside in this repository.
2.  **Infrastructure as Code:** Agent environments are deployed and updated via the `sync.sh` engine. Manual changes to `~/.gemini` or `~/.claude` should be avoided; repo-managed source lives under `shared/`.
3.  **Cross-Agent Compatibility:** Shared assets (like `core_profile.md` and `shared/local-skills/`) are automatically transformed into the agent-specific formats and structures required (e.g., directory-based skills for both, Markdown everywhere).
4.  **DRY (Don't Repeat Yourself):** Common skills and profile instructions are shared between agents via symlinking and build-time transformations.
5.  **Strict Hygiene:** The sync engine must strictly ignore project internals (like `.git` and `.DS_Store`) to prevent polluting the agent's global configuration directories.

## Project Structure
-   `shared/`: Common assets. `core_profile.md` is the primary persona definition. `local-skills/` contains repo-local custom skills.
-   `external/`: Temporary upstream checkouts used only while auditing or debugging integrations; do not vendor remote skills here.
-   `.build/`: Intermediate directory where skills are transformed into the required directory structure (`skills/<name>/SKILL.md`).
-   `meta/sync.sh`: The core executable. Handles transformation and symlinking.
-   `conductor/`: Tracks the progress of features and fixes via localized specifications and plans.

## Workflow for AI Agents
-   **Read Before Act:** Always verify the target agent's documentation (Antigravity vs Claude Code) before suggesting structural changes.
-   **Engine First:** If a new type of configuration is needed, update the `sync.sh` engine to handle it automatically.
-   **Verification:** Use the `tests/` suite to verify transformation logic before running a full sync.
-   **Safe Deployment:** Use `./meta/sync.sh --verbose --yes` to deploy changes. Use `-d/--dry-run` when testing risky changes.

## Global Guidelines
-   **No XML for Skills:** Both Antigravity and Claude use Markdown with YAML frontmatter for skills.
-   **Directory-Based Skills:** Skills MUST be organized as `skills/<name>/SKILL.md`. The `sync.sh` handles this; source files in `shared/local-skills/` can remain flat.
-   **Symlink Policy:** Generated prompts and local skill stores are repo-managed symlinks. Check targets before changing sync behavior.

## Agent skills

### Issue tracker

HamFlow tasks are the sole tracker; GitHub hosts code and PRs only. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the default role names as advisory-only; do not write labels until native HamFlow support is verified. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: read relevant root `CONTEXT.md` and `docs/adr/` when present. See `docs/agents/domain.md`.

## Work-Mac GitHub identity

-   **/code GitHub Identity:** For anything under `/Users/vittayapalotai.tanyawat/code`, GitHub account, owner, remote, fork, PR, repository, author, committer, email, local git config, and signing identity actions must target the `hamzaabamboo` GitHub user. The default git identity is `Tanyawat Vittayapalotai <hamzaabamboo@gmail.com>`; if a GitHub no-reply address is required, use `Tanyawat Vittayapalotai <3754620+hamzaabamboo@users.noreply.github.com>`. Do not create, push, fork, open PRs, change remotes, set git identity, or create commits for another GitHub user or organization from this tree unless the user explicitly overrides this rule in the same turn.

## Interview testing

- Current realtime claims require current-head evidence from the project's canonical browser and real provider/session path. Mocked provider integration suites, local media/API fixtures, rejected unauthenticated probes, and historical PR-body videos remain supporting or blocked evidence only.
- For interview E2E, use only a fresh isolated dev candidate created through the approved UI/harness when current authorization permits it. Do not reuse historical standby candidates and do not hit raw interview APIs as a substitute for driving the UI.

## Existing user game tab

- If a task already has an existing user game tab and a one-tab invariant, never run `open-chrome-window.js`, `open ... --new-window`, or create a recovery tab when page attachment hangs. Reuse the existing selected/user tab or stop at the connector layer; never trade a stale handle for an unrequested blank window.
- When the user explicitly authorizes a Chrome gateway restart after a bridge or page-layer failure, run a bounded restart protocol: inspect the exact `ChatGPT for Chrome` host and `/tmp/codex-browser-use` socket holders, remove only explicitly identified unheld stale socket pathnames, terminate only the active extension-host process, verify Chrome regenerates it and the same game-tab inventory remains, then attempt one screenshot. Never kill Chrome, create a tab/window/profile/session, or perform a page action without visual proof; record the exact error if the page layer still times out.
