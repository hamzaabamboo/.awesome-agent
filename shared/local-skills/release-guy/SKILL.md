---
name: release-guy
description: Audit production readiness across named live services, or set up error tracking, analytics, performance, metadata and sharing, device testing and dogfood before a release. Use for release readiness, production hardening, a quota, bandwidth or traffic spike, and moving, restoring or deleting production data; deployment requires explicit authorization.
---

# Release Guy

Own the path from an existing service to an evidence-backed release decision. Deliver working, verified changes when setup or fixes are requested; deliver findings when inspection alone is requested.

## 1. Establish the release boundary

Read the project's current-task record, instructions and relevant deployment/testing documentation. Fetch each repository's live remote before recording revisions. Record each supplied service's repository, production URL, environment, candidate revision, deployed revision when discoverable, critical user journeys and authorized actions. Keep unknown revisions explicit. The candidate contains only intended commits; unrelated local commits on the branch are reported and excluded from a push.

When the user reports something broken (data not updating, a failing deploy, a regression), start from the failing evidence: the scheduled or CI run history (last success, consecutive failures, first failing step), a live reproduction and the root cause, using `diagnosing-bugs`. Repair and ship that path first; the full matrix follows and does not delay the fix.

Two branches change what happens first. Read their reference now, before the matrix:

- **Usage:** the service runs on a metered or free plan, or a quota, bill or traffic spike is in question. Read [references/usage-and-limits.md](references/usage-and-limits.md) and save the request logs at once; some plans keep them for an hour.
- **Data move:** the release changes a database, file storage or login provider, restores a backup or removes an old copy. Read [references/data-moves.md](references/data-moves.md); its rehearsal, comparison and fault rounds are release gates.

When the change touches a shared library, script, data source or workflow, trace every service that consumes it from manifests, workflow references and submodule or package pins. Each consumer joins the matrix and gets its own pipeline, deploy and live check. This is dependency tracing from the supplied target, not account enumeration.

Build a service-by-area coverage matrix from every area in the release checklist, including architecture-specific journeys found in the product. Give each area a result or a product-specific reason it is not applicable. Unavailable evidence remains unverified. Inspect every supplied target; do not enumerate sibling projects or accounts. Ask once for unnamed essential targets while continuing work that has a known scope.

Resolve ambiguous service names from their actual repository remotes, hosting configuration, task records and the named site's own project catalog before asking for a locator. A local directory name or default GitHub identity does not establish the service's source owner or production URL.

Separate three actions:

- **Audit:** scoped source inspection, existing dashboard reads and safe live navigation. No installs, configuration changes, synthetic production errors, account creation or production test data.
- **Setup/fix:** scoped local implementation and verification in an isolated development/test environment. Use the project's existing stack and provider unless a material unresolved choice requires the user.
- **Ship:** push, deploy, merge, cloud/account configuration and outbound messages each require their own applicable authorization. A release recommendation is not permission to release.

Complete this step when all targets and permissions are recorded and critical journeys are derived from the actual product.

## 2. Inventory before choosing tools

Inspect manifests, SDK initialization, error boundaries, server/jobs/edge handlers, environment variable names, CI, hosting configuration, health checks and existing tests. Trace the active deployment target through monorepos and generated/static output; a legacy app's configuration does not establish the deployed app's behavior. Inspect secret names and availability without printing their values.

For each capability, distinguish absent, configured, verified working and inaccessible. A package dependency is not proof of ingestion. An empty dashboard is not proof of no errors. Preserve working instrumentation and avoid duplicate SDK initialization, page views or events. Detect self-hosted or protocol-compatible endpoints before choosing a SaaS-specific setup or MCP.

Read [references/release-checks.md](references/release-checks.md) and map every area to each service before selecting a sample. Inventory public and private route templates, sharing/export controls, supported platforms and external integrations. Freeze acceptance conditions, route/state coverage and baseline measurements before implementation; report the sampled population separately from the full inventory.

Read [references/integrations.md](references/integrations.md) when selecting specialist skills. Load only skills needed for the current branch, through EOF including their required references. Missing optional skills do not block using an existing project harness. Install remote skills through the managed registry/sync workflow when authorized, never by copying their content into this skill.

Complete this step with an evidence-linked gap list ordered by user impact, release risk and effort. Keep verified facts separate from proposals.

## 3. Establish observability

For error tracking, cover browser, server and background runtimes that exist. Verify environment and release attribution, source maps or symbols, handled/unhandled failures, sensitive-data filtering, sampling, noise suppression and an actionable alert route. For deferred SDKs, check failures before initialization as well as after first interaction. Identify the responsible operator from existing records rather than inventing one.

For analytics, start with product questions and real journeys. Define the smallest useful event contract: trigger, event name, allowed properties, identity rules and expected count. Check route transitions, refreshes and retries for duplicate events. Distinguish anonymous and signed-in identity; check logout/reset, consent and tracking-disabled behavior where applicable.

Treat application analytics/error instrumentation separately from agent/tool telemetry. Keep agent telemetry disabled. Adding code does not authorize transmitting user data. Use existing approved providers and isolated test projects/sinks for verification. Account creation, enabling production collection, replay, autocapture, new third-party exports or alert messages need explicit permission when not already requested. Keep replay and broad capture disabled until their data scope is approved.

Verify end to end: reproduce a controlled failure or user action in the authorized test environment, inspect the outgoing payload, then confirm the corresponding event in the destination with the correct release/environment and useful stack/properties. For production-gated SDKs, run a production-mode build with isolated test configuration and an allowed test hostname; retain the real production isolation guards. Check early analytics actions before deferred loading. Prove filtering on the transmitted payload. A mocked transport verifies code only; report destination ingestion as unverified if it cannot be reached. Remove temporary probes and test records through supported dev cleanup.

Complete this step only when requested instrumentation has working source changes and the evidence distinguishes implementation, transmission and ingestion.

## 4. Measure and optimize

Use the canonical profiler and production telemetry already available. Record baseline and candidate revisions, including local modifications. Measure representative routes and critical interactions under equivalent device, network and cache conditions before and after changes. Keep cold/warm runs and lab/field measurements separate; record sample counts and distributions.

Fix measured bottlenecks: loading, interaction latency, layout shifts, bundle/network cost, media, server response, database queries or resource usage as relevant. Preserve functionality, accessibility and observability. Follow existing budgets; if absent, propose a budget explicitly rather than silently making it a release gate. A Lighthouse score alone does not establish real-user performance or release readiness.

Complete this step when each claimed improvement has comparable before/after evidence, every metered limit has a projection to the end of its cycle, and affected journeys still work.

## 5. Test devices, dogfood and sharing

Build the matrix from supported platforms, available usage evidence and product capabilities. Record browser/version, OS/version, device model or emulator, viewport, input type, environment and revision for every run. Read the project harness and relevant device/browser skill before driving it.

Run critical journeys in a real browser. Include applicable narrow/desktop layouts, touch/keyboard, validation, empty/loading/error states, persistence, session expiry, permissions, slow/offline recovery and accessibility. Verify platform-specific capabilities on their actual supported platform. Use fresh isolated dev test resources for writes; production navigation remains non-destructive. Never submit payment, mail, notifications or production mutations as test steps without explicit authorization.

For public metadata, share links, native sharing or generated exports, read [references/metadata-and-sharing.md](references/metadata-and-sharing.md). Verify crawler-visible HTTP metadata separately from the rendered browser, actual preview assets, and user-facing share/export flows. A valid tag or simulated card is not proof of a receiving platform's preview or a working share control.

Label viewport emulation, browser-engine coverage, OS simulation and physical-device evidence separately. Resizing Chromium does not prove iOS Safari or Android behavior. Exhaust documented device access paths before reporting an unavailable device, while preserving system/audio settings and unrelated sessions.

Dogfood complete user goals with realistic dev content, not just individual controls. Inspect rendered states, console and network; check the result after reload and in the relevant receiving view. Record expected/actual behavior, reproduction steps, severity, revision and current evidence for each defect. Fix authorized defects, then rerun the affected flow and regression matrix.

When a check suddenly fails for most cases, run it on one case known to be good before blaming the service. A reused temp file, a wrong working directory or a script that had not been written yet looks exactly like an outage.

When one browser session visits several services, record navigation boundaries and attribute console/network entries by origin and time. Some tools retain prior-page diagnostics or cap their output; preserve those limits and retrieve the relevant entries before attributing a failure or declaring a clean run.

Complete this step with checked/total coverage for the frozen matrix, explicit failed or unavailable rows, and no stale evidence after fixes. Preserve initial HTTP receipts, relevant full diagnostic intervals and navigation boundaries when claiming coverage; origin-filtered or capped samples support only sampled claims. Distinguish expected fault-injection diagnostics from unexpected errors without changing a frozen pass condition.

## 6. Make the release decision

Verify deployment configuration, required secret availability, migrations/backup recovery when applicable, rollback mechanism, health signals, alert ownership and post-release watch criteria. Run every existing CI, deploy and post-deploy check (tests, Lighthouse CI, budgets, data-update jobs) to its terminal state. For each failure, read the run history to classify it as pre-existing or introduced by this change; fix failures in scope without loosening thresholds, and report pre-existing ones with their first failing run. Check that workflows do not upload reports or artifacts to third-party or public hosts without authorization. Verify existing recovery evidence without changing production. State what would trigger rollback and who can execute it using actual project procedures.

Build the release artifact from the checkout that holds the project's ignored settings. Compare the names of its public build-time settings with the live build: a build in a fresh worktree silently loses the features they switch on. Check the new version's dependencies while the old one still runs, and let any failure before the health check bring the old one back.

Run the project's existing required checks. For an audit or substantial readiness delivery, run `the-council` with a separate independent reviewer of the current artifact. Verify findings yourself, fix confirmed defects and obtain fresh independent review after changes. If the skill or independent reviewer is unavailable, report the review as an unmet gate and continue unaffected work; self-review cannot satisfy it. Reviewer agreement cannot replace runtime proof.

Report per service:

- Candidate and observed deployed revision; verification environment and time.
- Implemented changes and confirmed findings, with paths or evidence links.
- Coverage checked/total, unresolved release blockers and accepted deferrals only when explicitly accepted.
- **Ready** only when all agreed release gates pass; otherwise **Not ready**, naming failed/unverified gates and the exact remaining action.
- Rollback and post-release checks prepared; shipping performed only within authorization.

Update the canonical task record in place. Keep a compact reusable service baseline in the project's established documentation, excluding raw chat, secrets and user data. Clean up owned test resources, temporary processes and browser sessions. If shipping was authorized, follow every triggered CI, deploy and post-deploy run to its terminal state and report to the user as each one finishes. Answer "is it fixed?" with two readings of the live counter or state, and name the part that is only an estimate. Use a watcher whose first poll output you have seen; a silent watcher is a broken watcher, not a running job. Verify the exact deployed revision and the deployed artifact content (the shipped bundle or data contains the change), then repeat the production-safe smoke paths in a real browser before declaring the release verified.
