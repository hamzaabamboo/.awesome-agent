# Specialist routing

Use the project's canonical harness first. Check that a skill is installed before invoking it. Read its current source and required references; this routing table is not a cached copy of its procedure. Project permissions and evidence requirements remain authoritative.

| Work | Route | Boundary |
| --- | --- | --- |
| Broken pipeline or regression | `diagnosing-bugs` | Failing run history, reproduction and root cause before the fix |
| Runtime proof | `real-testing-evidence` | Shared evidence rules for real user workflows |
| Web dogfood | `dogfood` or `agent-browser-dogfood` | Choose one appropriate workflow; preserve the single browser session |
| Browser control | `agent-browser`; `playwright-cli` for an existing Playwright project or traces | Use the available canonical browser; never substitute browser resizing for device proof |
| Mobile device control | `agent-device` when installed and suitable for the target | Official Callstack option for iOS/Android devices and simulators; inspect platform support and preserve device ownership. Its macOS automation branch is outside this workflow's authorization |
| Broad web quality | `web-quality-audit` | Use for a requested broad audit; findings still require runtime confirmation |
| Metadata and crawl/index controls | `seo` | Initial HTTP metadata and route templates; separate crawler access from rendered UI, platform previews and actual indexing |
| Measured performance | `performance`, `core-web-vitals` | Pick the affected axis, preserve project budgets and separate lab from field evidence |
| React performance | `vercel-react-best-practices` | Only React/Next.js targets; use measured bottlenecks to select changes |
| Accessibility defects | `better-accessibility` or project's accessibility harness | Verify affected interactions with keyboard and relevant assistive behavior |
| Data stress | `break-ui` | After normal journeys; use isolated dev content |
| Independent review | `the-council` | Review current artifacts and verify each finding; no proxy runtime pass |
| PR evidence | `prove-it-in-pr` | Only when reviewer-facing evidence/PR work is requested; uploads retain permission gates |

## Provider-specific setup

Choose from the service's installed provider and runtime. A specialist can implement an integration but cannot decide to send production data or enable replay on its own. Prefer official maintained sources; check their current skill names before adding registry entries because catalog names can lag source changes.

- [Sentry's official skill repository](https://github.com/getsentry/sentry-for-ai): inspect its current `src/skills` entrypoints and runtime documentation when Sentry setup is requested. The catalog's SDK-specific setup skills have moved under `skills-legacy/`. The current `sentry-get-started` procedure can provision projects, enable multiple signals and send onboarding status updates; those actions exceed a read-only audit and reporting requires explicit authorization. Use official SDK documentation directly when its workflow conflicts with the task boundary. Verify ingestion in a dev project.
- [PostHog's old instrumentation skill](https://skills.sh/posthog/posthog-for-claude/posthog-instrumentation): excluded from the default set because its repository is archived. Its short procedure lacks ingestion/privacy verification and its identify example includes email. For existing PostHog services, use current official SDK documentation with the analytics contract and release checks. Do not substitute a plugin's agent-session telemetry for application analytics.
- [Marketing Skills analytics](https://github.com/coreyhaines31/marketingskills/tree/main/skills/analytics): useful for decision-driven event contracts and analytics validation across providers. The catalog's older name is `analytics-tracking`; inspect the maintained `analytics` skill. Apply only measurement work requested by the service; skip unrelated marketing strategy.

## Adding integrations

The managed registry is `shared/remote-skills.txt` in `.awesome-agent`. Reuse existing entries. For a deliberately bounded dependency, use `owner/repo|skill-name`; otherwise follow the repository's full-package convention. Run its verification and supported sync engine. Keep upstream skills upstream rather than vendoring them here.

If a specialist is missing, inspect its current official documentation and perform authorized work with the existing harness. Report the missing capability precisely; do not install an entire unrelated package or silently switch the service's provider.

Upstream installation commands for reference. These mutate the skill installation; they are not discovery commands. In this managed repository, record the selected dependency in the registry and install through sync instead of running these directly:

```sh
npx --yes skills@latest add coreyhaines31/marketingskills --skill analytics
npx --yes skills@latest add callstack/agent-device --skill agent-device
npx --yes skills@latest add addyosmani/web-quality-skills --skill performance
```

Install only within the task's authorization. Do not install Callstack's same-named `dogfood` over the existing browser dogfood skill.
