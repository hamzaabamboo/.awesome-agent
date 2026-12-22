# Planning, coding, debugging, review, shipping

### Planning, specs, and decisions
- Underspecified plan, feature, or design: `grill-me` or `grilling`; `grill-with-docs` when project docs exist to grill against.
- Choosing an approach before coding: `think`. Restructuring existing code: `improve-codebase-architecture` or `codebase-design`. Domain vocabulary or `CONTEXT.md`: `domain-modeling`.
- Recording a settled architecture decision: `architecture-decision-records`.
- Turning agreed requirements into a spec or tickets: `to-spec`, `to-tickets`. Multi-step implementation plan: `writing-plans`.
- Vague request that needs sharpening before work: `sharpen`. Writing a prompt for another model or tool: `prompt-master`. Writing skills, `AGENTS.md`, or `CLAUDE.md`: `writing-for-agents`, then `skill-creator` to evaluate a skill.

### Implementation
- Tests requested or required by the project: `tdd`. Minimal fix: `surgical-patch`. Behavior-preserving refactor: `safe-refactor`.
- Type-level TypeScript (generics, conditional or mapped types): `typescript-advanced-types`. Effect code: `effect-ts`. Elysia backend: `elysiajs`.
- React/Next.js: `vercel-react-best-practices`; `react-doctor` to scan for React problems; `vercel-composition-patterns` for component API design; `vercel-react-view-transitions` for view transitions; `vercel-react-native-skills` for React Native.
- Three.js: `three-best-practices`; with `@react-three/fiber`: `r3f-best-practices`.

### Debugging, review, and shipping
- Bug, crash, or regression: `diagnosing-bugs`; `hunt` only when the user asks for it. Do not stack `systematic-debugging` on top.
- Reviewing a diff or branch: `code-review`. Release readiness or issue/PR triage: `check`, which never pushes, publishes, or closes anything without permission under the profile push rule (session-wide for push/ship/deploy/merge once requested, per-request for everything else).
- PR body: `pr`. PR evidence: `prove-it-in-pr`. Merge conflicts: `resolving-merge-conflicts`.

### Browser and quality audits
- Driving a browser or verifying UI: `agent-browser` (launch arguments per `~/.awesome-agent/shared/routes/browser-testing.md`). Exploratory QA: `dogfood` or `agent-browser-dogfood`.
- Keep the agent toolchain on its latest releases. Daily skills/config maintenance must run `~/.awesome-agent/meta/update-toolchain.sh` after confirming `agent-browser session list` shows no active sessions. The script upgrades the Claude Code and Codex Homebrew casks and every node install's global `agent-browser`. Run the skills CLI as `skills@latest`, not an old pinned version. Updating skills never updates agent-browser, because its skill is a stub that serves instructions from the installed CLI. Report before and after versions. When a briefing finds a newer toolchain release, update it; never present a stale tool as an experiment to try later.
- Project uses Playwright, or a trace/codegen is needed: `playwright-cli`.
- Data-bearing UI design or dogfood content stress: `break-ui` after normal-state checks; follow `~/.awesome-agent/shared/design-data-stress.md`. Static branding-only work skips this branch.
- Audits: `web-quality-audit` for a broad pass; `accessibility`, `core-web-vitals`, `performance`, or `seo` for one area.

