# Skills and agent setup

Use `skills.sh` as the source of truth for non-local skills.

## Usage

- Discover remote skills at `https://skills.sh/`
- `./meta/sync.sh --yes` should install all remote `skills.sh` entries automatically
- Install remote skill repos manually only if you are debugging with `npx skills add <owner/repo>`
- Use repo-local custom skills directly from this repo-managed setup
- This repo should only store local custom skills and local skill tests
- Do not vendor or copy skills that already live on `skills.sh`
- Local custom skill source must live under `shared/local-skills/`
- Generated local skill targets must stay inside this repo, with external agent paths symlinked back here instead of copied into `~/.agent`, `~/.agents`, `~/.codex`, `~/.claude`, or `~/.gemini`
- Never mount `~/.agents/skills` wholesale as an external skill directory for agents that inject every skill description into their system prompt (such as Hermes); symlink only the skills that agent uses to avoid prompt bloat.

- For a new or substantially changed workflow skill, execute representative end-to-end skill runs before declaring it tested. Include applicable setup and failure paths in isolated resources, preserve permission boundaries, and report actual runtime evidence and uncovered branches. Syntax checks, installation checks, prose review and narrated dry cases support verification but cannot replace an executed run.

## Remote Skill Routing

- Install complete remote skill repositories when the registry entry has no `|skill` selector. Use selectors only when intentionally limiting the package.
- Every installed Matt Pocock skill is active by trigger, not just its setup or grilling skills. Match each request against installed skill descriptions and invoke every applicable skill; do not omit a matching skill because a generic workflow could complete the task.
- When `grill-me` or `grilling` matches materially underspecified plans, designs, or features whose unresolved choices would change the delivered result, invoke it before artifacts. Do not grill for facts discoverable from the repo or settled requirements.
- **A find-skill request is an external search, every time.** When the user says find skill, invokes `find-skills`, or asks whether a skill exists for something, search outside this machine before answering: the skills.sh leaderboard, `npx skills@latest find` with at least three phrasings of the capability, and GitHub. List every relevant candidate with its source repo, installs, stars, last push and what it adds. Mark the ones already installed, but "already installed" or "overlaps an installed skill" is never the answer and never a skip reason; installed coverage is reported next to the external results, not instead of them. High-traction candidates are installed through `shared/remote-skills.txt` and routed alongside the existing skill. Skip a candidate only for a concrete defect: no SKILL.md, abandoned or broken, malicious or unauditable code, outbound reporting or paid calls that cannot be switched off, or below the install or star bar. Install when the request asks for it or is a skill hunt; otherwise deliver the vetted list with the exact registry lines.
- Prefer the smallest set covering all matching triggers. Skill discovery must reduce uncertainty or work; never load unrelated skills as ceremony.

## Harness experiments

Before changing steering, skill routing, or model defaults, define the requested task family, the observed failure, the baseline, and an acceptance measure that can distinguish a useful change. Use the actual failed artifact or a faithful isolated replay; preserve its operative constraints. A file-operation smoke test cannot establish design quality, browser reliability, or general agent intelligence.

- Freeze the cases and scoring before candidate execution. Keep independent task attempts separate from repeated grading of the same output; report both counts. Post-hoc checks are additional verification, not held-out validation.
- Route each case through the skills required by its actual deliverable. For design work, inspect the supplied references and resulting rendered states; successful source edits, feature counts, or build exits do not grade visual quality.
- Record correctness, scope violations, runtime, tool calls and available provider input/cache/output usage separately. Missing counters remain unknown. Goal counters, processed tokens and provider billing are distinct; a cache hit is not a free token.
- Promote a candidate only when comparable evidence improves the requested outcome without unacceptable regressions. A tie or an unrelated improvement leaves that objective unresolved. Report the concrete changed behavior and its limits; council agreement and a results presentation do not establish improvement.

**"Use every skill" means every matching skill does real work, not a checklist row.** When the user says to use every skill (every UX skill, every design skill, all skills) for an audit, design or review, this overrides "prefer the smallest set" and the primary-only rule:
- Population: enumerate every installed skill whose description matches the domain (`ls` the skill directories and read each description, not this map), plus every external candidate the same turn's `find-skills` search surfaced. A candidate you list but don't install or run is a skip and needs a concrete defect from the find-skill rule. "Say so and it goes in" is not a reason. For UX/design this includes at least the usability, copy, interaction, accessibility, density, typography, layout, color, motion, taste/anti-slop, design-system, dogfood/QA, stress (`break-ui`) and reference (`ui-radar`/`uizze-ui`) skills, and `the-council`.
- Fan-out: one independent auditor per skill, or per tight cluster of at most 3 skills, at the harness ceiling. One agent reading 20 skills in one context is the known failure. Each auditor reads its skill's `SKILL.md` and every reference, module and script it points to, 1–EOF. "References not opened" means the skill was not read and blocks that skill's row. Each auditor then applies that skill's own checklist, criteria and scripts to the real rendered app.
- Coverage: every surface and state the skill governs (all routes, phone and desktop, keyboard and mouse, every locale, print/export, editor menus, empty/error/loading/overflow). A surface a tool cannot reach is retried another way before it is listed as a gap. A skill that yields 0 findings must show the specific checks it ran and passed. "Applied, 0 findings" with no checks is a fake application.
- Reference research: refine a weak UIZZE query at least once, with a different job phrasing or platform, before recording the gap.
- Close-out: dedupe findings across auditors, reproduce each one yourself, then fix the confirmed in-scope defects. Fixing is not deferred to a later batch unless the user scoped the request as audit-only. Then run `the-council` as a fresh reviewer on the fixed artifact. Report a per-skill table with lines read, checks run, findings, fixed and verified, using numbers only.

### Agent setup and orchestration
- Auditing agent configuration drift in this repository: `health`.
- Parallel independent work: `dispatching-parallel-agents`.
- Closing out a session's own work, removing its own temp files, or documenting and handing over in one go: `clean-shit-up`. It never touches other projects, other sessions or shared caches. Only a handover: `handing-off-pro-max`. Only surviving compaction: `un-dumb-yourself`.
- Inactive until Orca is installed: `orca-cli`, `orchestration`, `orca-*`, `jira-tickets`, `linear-tickets`. Handoffs always use `handing-off-pro-max`, never Orca.
- Never use Orca `computer-use`; it drives native GUI apps, which the macOS automation ban forbids.
- `design-mobile-apps` (Sleek) requires `SLEEK_API_KEY`; skip it while the key is unset.

- **CODEX LOG REQUESTS:** If the user asks to read Codex/chat/session logs, inspect only records belonging to the current project unless the user explicitly names a broader scope. Select Codex projects from bounded first-record session metadata before reading content; never read whole logs for metadata selection. Filter Claude history by the matching project directory. Keep transient source locators until independent verification finishes; never scan unrelated project chats. With size checks, extract the latest non-stale user requirements and update durable instruction files instead of answering from memory or repeating stale branch/status assumptions.
- **NO SHELL PIPES:** Never use shell pipes in the Hermes environment. Use direct commands, native tools, or explicit intermediate files instead.
