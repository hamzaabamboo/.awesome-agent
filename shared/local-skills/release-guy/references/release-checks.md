# Release checks

Select checks from the actual architecture and journeys. Keep every applicable row in the release matrix until it passes or has an explicit disposition. Use pass, fail, unverified or not applicable with a reason.

Account for every area below before execution. Applicability follows product capabilities and release requirements; optional features are not universal launch gates. Add architecture-specific rows rather than treating this list or a sampled audit as proof that everything is covered.

| Area | Required evidence when applicable |
| --- | --- |
| Release identity | Live remote fetched first; candidate revision with only intended commits, deployed revision, environment and observation time; explicit unknowns |
| Scheduled jobs and data freshness | Scheduled/cron and data-update run history: last success, consecutive failures, first failing step; published data timestamp against the expected cadence; upstream source or API availability and schema drift; failure alert route |
| Data integrity | Before/after record counts, duplicate IDs, broken references and lost records across every generated dataset; partial or incomplete fetches rejected instead of published |
| Shared dependencies | Every service consuming a changed shared library, script, data source or workflow, traced from manifests and workflow pins; each consumer's pipeline, deploy and live result |
| CI/CD gates | Every existing CI, deploy and post-deploy check run to a terminal state; failures classified pre-existing or introduced from run history; thresholds unchanged; no report or artifact uploads to third-party or public hosts without authorization |
| Usage and limits | Included amount, use this cycle, reset date and projection for every metered resource (transfer, database, functions, CI minutes, artifacts); consequence at the limit; account-wide or per project. See [usage-and-limits.md](usage-and-limits.md) |
| Traffic sources | Requests per hour by path and user agent at the outermost layer; people, crawlers and own checks counted apart; distinct internal links against real pages |
| Data moves | Rows and files compared at the destination, receipt, restored backup, fault rounds on the host's free memory, old copy deleted last. See [data-moves.md](data-moves.md) |
| Error coverage | Browser, server, worker/job and edge runtime coverage; initialization once; controlled dev error reaches destination |
| Diagnostics | Readable stack/symbols, source maps private as intended, release/environment tags, useful context without credentials or personal content |
| Error operations | Sampling/volume controls, actionable grouping, existing alert route and operator; test delivery only when authorized |
| Analytics contract | Product question mapped to event, exact trigger, allowed properties, identity, expected event count and destination |
| Analytics correctness | SPA navigation, refresh/retry duplication, anonymous-to-auth identity, logout, consent and collection-disabled behavior |
| Privacy | Payload inspection; URL/query/body/header scrubbing; replay/autocapture scope; retention and access settings read from the actual provider |
| Frontend performance | Comparable route/interaction measurements, cache/network/device conditions, sample count; loading, responsiveness and layout stability |
| Backend performance | Measured latency/error rate, relevant query/job costs, resource limits; no unapproved production load tests |
| Device coverage | Supported browser engines and OS/device combinations; physical versus simulated evidence marked distinctly |
| Interaction | Keyboard/focus, touch, navigation, expanded controls, narrow layout and essential assistive behavior |
| Core journeys | Start-to-finish task success, reload/persistence and receiving state; realistic isolated dev resources |
| Resilience | Relevant validation, empty/loading/error, offline/retry, session expiry and permission-denied paths |
| Runtime hygiene | Console errors, failed requests, leaked secrets, debug UI, duplicate requests/events and missing assets |
| Public metadata | Route-specific title/description, canonical and OG identity; required Open Graph properties; card metadata/fallbacks for intended platforms; correct locale; values present in initial crawler response |
| Preview assets | Fetch actual OG/card images without a session; status, redirects, MIME/signature, dimensions and metadata agreement; visually inspect content, text and crop for supported target formats |
| Sharing and exports | Real copy/share/download controls; correct public URL/state, encoding and permissions; recipient reload; cancel/unsupported/failure paths; inspect generated image/file itself; no external send without authorization |
| Crawl and routing | Public/private index intent, robots directives, sitemap and language alternates when applicable; deep-link reloads, canonical/redirect consistency, real404 status and missing-page experience |
| Accessibility | Relevant keyboard/focus, labels/semantics, contrast, zoom, reduced motion and assistive workflows on critical states; automated checks plus actual interaction |
| Delivery and identity | HTTPS and mixed content; favicon/app icons, manifests/service workers when shipped, public assets/MIME, cache invalidation and stale-client update behavior |
| Security and access | Applicable authentication/logout/expiry, authorization and cross-user isolation in dev; cookie/cache/CORS/CSP configuration, secret exposure and dependency findings assessed in product context; no unapproved active production scans |
| Data and integrations | Applicable import/upload/download/export validation, limits and error handling; third-party timeout/quota/webhook/job retry and idempotency; isolated dev data and receiving-state verification |
| Operations | Health/readiness signals, config/secrets availability, migration recovery, backups where data exists, rollback and operator |
| Release proof | Existing required checks, current evidence, independently verified review findings; after authorized shipping, every triggered run followed to its terminal state, deployed artifact content containing the change, and repeat smoke checks in a real browser |

## Evidence row

Use the project's established report format. If none exists, each row contains:

`service / journey or check / environment / revision / device-browser / expected / observed / result / evidence / next action`

Keep the matrix population fixed before execution. Add newly discovered relevant cases explicitly; preserve original failures and show their recheck result. Do not shrink coverage to obtain a pass.

Separate full product inventory, executed sample, static/HTTP evidence, real browser/platform evidence and unverified gates. Report checked/total for each; a successful sample does not certify all routes, every device, every provider or every release area.

## Safe verification boundaries

- Production: existing authorized dashboards and non-destructive navigation. Reading pages may invoke existing product tracking; do not inject new events, force errors, load-test or create production test data.
- Development/test: controlled errors, analytics events, temporary accounts and write flows only in isolated resources. Confirm the actual telemetry destination before triggering probes.
- Provider dashboard: read settings and ingestion evidence with available authorized access. Editing alert routes, collection, retention or accounts is an external configuration action.
- Device gap: report the exact missing combination and access failure. Continue every other authorized matrix row; never substitute an emulated pass.
