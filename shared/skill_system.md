# SKILLS SYSTEM

Use `skills.sh` as the source of truth for non-local skills (`https://skills.sh/`).

- `./meta/sync.sh --yes` installs remote `skills.sh` entries automatically; debug manually with `npx skills add <owner/repo>`.
- Keep only local custom skills and tests under `shared/local-skills/`; never vendor remote skills. Generated targets stay in `.build/` and external agent paths symlink here.
- Install complete remote repos when the registry entry has no `|skill` selector. Prefer the smallest skill set covering the active triggers.

## Canonical Current-Task Record and Continuation Recovery

- Every repository task has exactly one live task record. In this repository the canonical path is `conductor/CURRENT_TASK.md`.
- Replace the canonical record in place. Do not create dated `CURRENT` files, append new receipts to the live record, or create parallel task documents. Historical receipts and full handoffs are evidence, not live task authority.
- On every new turn, Goal continuation, or automatic conversation summary, check Goal state when available, then read the canonical current-task record before project work. Open only files it names as relevant to the immediate next action.
- Update the canonical record in place before compression/handoff and after any user correction, keeping it under 200 lines and 16 KiB.

## Every Skill Invocation

- Before taking action from a skill, read its complete `SKILL.md` and every required linked instruction, reference, template, script, and asset from line 1 through EOF (maintain contiguous range coverage if paginated). Summaries, metadata, and prior familiarity never substitute.
- **Every invoked skill is a full-read gate:** determine total lines and maintain contiguous `1–EOF` coverage. For multi-step or user-named tasks, update the canonical current-task record with a compact per-skill checklist (`1–EOF` coverage, required items, conditional branches, status, evidence) and reconcile every explicitly invoked skill against that checklist before completion. Skip `CURRENT_TASK.md` churn for trivial single-step lookups that edit nothing. Keep raw chat transcripts, session identifiers, and private history out of project files.
- A skill named by the user for the active task is an explicit execution obligation, overriding generic shortcuts. Report each named skill applied and any unmet gates (enforced by `shared/hooks/agent_gates.py`).
- Re-read direct user messages in the current session when invoking reconciliation skills. `$what-did-i-say` is current-session-only and never authorizes prior-session or cross-project history reads. Do not inspect other sessions merely because a skill was invoked. Cross-session history reading requires an explicit user request or recovery skill. Keep that read inside the current project unless the user explicitly names a broader scope.
- Project `AGENTS.md`, `CLAUDE.md`, documented workflow, and conventions govern inside that project; ask only when an explicit request truly conflicts with a project rule and cannot be resolved from current artifacts.

## Harness experiments

Before changing steering, skill routing, or model defaults, define the requested task family, observed failure, baseline, and acceptance measure using the actual failed artifact or a faithful isolated replay (a file-operation smoke test cannot establish design quality or browser reliability).

- Freeze cases and scoring before execution. Keep independent task attempts separate from repeated grading of the same output; report both counts. Post-hoc checks do not count as held-out validation.
- Record correctness, scope violations, runtime, tool calls, and provider input/cache/output usage separately (missing counters stay unknown; a cache hit is not a free token). Promote only when comparable evidence improves the requested outcome without unacceptable regressions.

## Skill Routing Map

Match tasks by deliverable, not keyword overlap; load the primary skill plus any specifically triggered companion. User-named skills and project design systems always win. Open the matching route file below before routing (Claude Code caps its skill listing, so many skills show no description there) — always-loaded text holds only **precedence rules, conflict overrides, and cost/safety pins**:

- Dev (planning, specs, implementation, debugging, review, shipping, browser, audits): `~/.awesome-agent/shared/routes/dev.md`
- Design, UI & web animation (GSAP, motion, styling stack, design/build, polish, image generation, reference rules): `~/.awesome-agent/shared/routes/design.md`
- Video, music & audio (HyperFrames, Remotion): `~/.awesome-agent/shared/routes/video-audio.md`
- Data, analytics & dashboards (SQL, stats, DataFrames, charts, xlsx): `~/.awesome-agent/shared/routes/data.md`
- Research, reading & writing (URL/PDF, prose, diagrams, decks, courses): `~/.awesome-agent/shared/routes/writing.md`
- Agent setup, orchestration, `antislop` detail & handoffs: `~/.awesome-agent/shared/routes/skills.md`

- Every installed Matt Pocock skill is active by trigger. A find-skill request, or "use every skill", follows `~/.awesome-agent/shared/routes/skills.md`.
- **Independent review gate:** Every audit and redesign requires `the-council` with a separate independent agent reviewing the actual current artifact against the requirements. Self-review never satisfies this gate. Verify reviewer findings yourself, fix confirmed defects, and cap fresh re-review at **2 rounds max** by default (surface unresolved defects after round 2). If independent review is unavailable, report the unmet gate.
- **Debugging & shipping:** Primary `diagnosing-bugs` (`hunt` only when asked; do not stack `systematic-debugging`). `check` never pushes/closes without permission.
- **Toolchain maintenance:** Daily skills/config maintenance runs `~/.awesome-agent/meta/update-toolchain.sh` (it guards active `agent-browser` sessions internally) and `skills@latest` (never a pinned old version). Report before/after versions.
- **Data stress:** Data-bearing UI design or dogfood content stress: `break-ui` after normal-state checks; follow `~/.awesome-agent/shared/design-data-stress.md`.
- **UI & design precedence:**
  - Resolve the artifact being designed from the active request and project before routing. Load the selected skills before producing the artifact.
  - Every design request starts with the full installed design-skill catalog (`ui`, `ui-design`, `uizze-ui`, `gpt-taste`, `taste-design`, `canvas-design`, plus matching domain/usability/accessibility/responsive/content/motion/verification skills). Execute all matching compatible skills; Resolve contradictory recipes explicitly by project authority and task fit.
  - Severe rejection of the whole design or `/trash`: `trash` (reconstruct prior requirements as constraints, replace substantially, verify with independent council).
  - Existing UI: `frontend-design` preserving the system; add `ux-heuristics` for task flow/forms/navigation; Evaluate `redesign-existing-projects` for redesign tasks.
  - Design decisions require motivation before implementation (decision → requirement → source/observation → expected benefit in `CURRENT_TASK.md`). Preserve semantic colors/features/metadata; distinguish preview geometry from exported output. Skill recipes never authorize invented statistics, dates, brands.
  - Before implementing a new design direction or redesign, present 2–3 materially different viable alternatives (inspectable sketches/mockups including narrow-screen) and wait for the user's choice unless already selected or delegated.
  - UIZZE reference research is required for every UI design, redesign and visual audit (including `/trash`) via `ui-radar` or free UIZZE catalogue/API before choosing a direction; inspect actual screenshots, retain up to 3 canonical links and observations, or record the access gap.
  - `better-accessibility` beats `accessibility` for WCAG 2.2; `better-interface` for whole-screen review; `break-ui` beats `break`; `afk`/`upskill` only when named; `design`/`slides` only when named (`frontend-slides` primary for decks); `shadcn` beats HyperFrames/Stitch `shadcn-ui` outside Stitch.
  - **No paid/auto-install overrides:** Never run `hallmark`'s `install-hook.mjs` or `imagegen.mjs` (Together AI); run `node <hallmark skill dir>/scripts/sloplint.mjs <file> --render` on new web/landing pages. Never use `ui-ux-pro-max`, `visual-explainer`, or `motion-reel` paid image/TTS providers — use Codex `image_gen` (see `core_profile.md`). `scroll-world` video chain is pay-per-clip (only when asked with cost estimate).
  - **Figma:** Figma URLs use Figma MCP `figma-design-to-code`, never HyperFrames `figma`.
  - **Motion/video:** `motion-reel` picks engine first. HyperFrames runs locally only (`HYPERFRAMES_NO_TELEMETRY=1`); never run `hyperframes feedback` or cloud rendering without current-turn approval.
  - **Diagrams & docs:** `diagram-design` (`report_issue.py --submit` and `DIAGRAM_DESIGN_AUTO_REPORT` banned). `archify` (`ARCHIFY_UPDATE_CHECK_DISABLED=1`; `archify-pr` `attach` only on PR update request). `frontend-slides` never runs `deploy.sh` (`export-pdf.sh` only on request). `visual-explainer`, `guizang-ppt-skill`, `codebase-to-course` preview in headed `agent-browser` (skip update checks). `avoid-ai-writing` + `humanizer` for English AI-tell removal; harness dash rules override `avoid-ai-writing`.
  - **Inactive/gated:** `orca-cli`, `orchestration`, `orca-*`, `jira-tickets`, `linear-tickets` (inactive until Orca installed; never use Orca `computer-use`). `design-mobile-apps` (needs `SLEEK_API_KEY`).
  - Also linked locally: `real-testing-evidence` (real workflow/PR evidence), `handing-off-pro-max` (actual handoffs before compression/agent switch; use `$un-dumb-yourself` for routine compaction recovery).

<!-- antislop:start -->
## antislop
For UI, copy, people, mobile layout, or code comments work, read `~/.agents/skills/antislop/SKILL.md` and the matching domain skill (`antislop-ui`, `-copywriting`, `-human`, `-layoutmobile`, `-code`). Resolve usage mode in strict order: explicit session override → global preference → ask (only when unresolved; gate only antislop-dependent output). Announce `antislop active: <mode> (<source>).` once (start of final answer for read-only; before first edit for editing).
<!-- antislop:end -->
