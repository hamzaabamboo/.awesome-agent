# Skills CLI1.9.0 isolated comparison — 2026-11-17

Candidate improves the tested rename, symlink and contention behaviors. Do not promote as fully validated: file-URL pinned restore fails in both versions, for different reasons.

| Frozen case | 1.8.1 | 1.9.0 |
| --- | --- | --- |
| Same-name sources coexist under explicit rename | Fail: second overwrites original, despite exit0 | Pass: both retained; folder/frontmatter/lock original-name field correct |
| Symlinked agent skill root | Fail: created dangling relative child link, exit0 | Pass: link resolves, root and sentinel preserved |
| Git commit recorded, old revision restored, explicit update advances | Fail: no commit recorded; restore rejects changed hash | Fail: commit recorded/update advances, but pinned restore appends SHA to file URL path and clone fails |
| Two concurrent additions retain seed and both new lock entries | 0/3 valid; all3 malformed JSON despite both processes exit0 | 3/3 valid, all3 entries present and installed |

Six case attempts per version: rename1, symlink1, provenance1, contention3. Acceptance5/6 candidate versus0/6 baseline, but these deliberately target new release capabilities; not a general quality score or statistical reliability estimate. Three contention attempts are independent fresh projects, not repeated grades of one artifact. No held-out generalization claim.

Protocol frozen in [protocol.md](protocol.md), implementation [run.py](run.py). Commands, exit codes and stdout/stderr: `.build/skills-cli-1.9/run-2/steps.json`; structured verdicts: `run-2/results.json`. Sequential steps.seconds measures command wall time. For concurrent left/right additions, existing steps.seconds measures pair-start-to-output-collection elapsed time, an upper bound rather than individual process runtime; no latency comparison is made. Current runner names that field pair_start_to_collection_seconds. Raw locks and source repos remain under each version's fixture tree. Initial diagnostic attempt stopped because the runner failed to classify malformed lock JSON; preserved at `.build/skills-cli-1.9/cases-1.8.1/`, excluded from comparable counts. Runner was corrected to report malformed JSON before fresh run2; acceptance criteria unchanged.

Additional observation: rename updates frontmatter but leaves prose invoking the old name. Relative guide file survived. Name coexistence does not establish correct semantic routing of inter-skill calls. No rename/update round-trip tested; no claim that every remote source or managed agent layout works.

Provenance failure is scoped to the synthetic `file://` Git source. Candidate lock stores the actual first commit; after source advances, restore tries a literal `source.git#<SHA>` path and exits1. Explicit update subsequently succeeds and records the new commit. GitHub/GitLab restore was not tested; no provider credentials or private content used. Crash/power-loss safety remains untested; atomic-write source inspection and contention passes do not prove interruption recovery.

Package1.9.0 installed only in `.build/skills-cli-1.9/runtime/` with lifecycle scripts/audit/funding disabled. Baseline cached1.8.1 read in place. Child environments use fixture-only HOME/XDG/CODEX_HOME/TMPDIR, no inherited credentials, explicit agents, opt-outs and clone concurrency1. Contention cap2. No separately invoked paid APIs, browser, services, cloud generation, reports to vendors, live skill/config changes, commits or pushes. Provider input/cache/output token counters are unavailable and no token-saving claim is made.

Parent independently checked raw contention locks, symlink resolution and provenance lock records. Before the authorized index update, all99 protected hashes matched; final check finds only that authorized index update differs. Other98 hashes, including the live global lock, remain identical; staging remains empty. Fixture/runtime/evidence footprint8.0MiB; all CLI processes exited, no service or browser started. Independent council confirmed case outcomes and found one timing-label defect, corrected above without changing measurements or acceptance. Fresh independent re-review read protocol, runner, report, chart,56 step records and fixture outputs:0 concrete findings. Parent verified preserved-file hashes separately; council agreement is not the runtime evidence.
