# Courta and Puremon design rejection history

## Scope and evidence

Read-only review of main-session Codex and Claude logs selected by project metadata for the Courta and Puremon project roots, with event timestamps from 2026-08-11 through 2026-11-11 09:14:30 UTC. The bounded corpus contained 18 selected main logs: 14 Courta Codex, two Courta Claude, and two Puremon Codex; no matching Puremon Claude logs. Codex metadata was inspected only after an mtime prefilter; Claude discovery was limited to the two matching project directories.

The index reached EOF across all 18 files: 953,170 physical lines and 9,298 in-range extracted user/assistant messages. No files changed during reading. Parser classification yielded 48 candidate windows, then semantic review classified 28 as genuine design/UX rejection windows and 20 as false positives; 32 distinct rejection rows were genuine and 24 were false positives. One mixed Puremon window contains unrelated feature/workflow questions as well as a genuine color-coding rejection. The initial parser context union was 2,667 rows; it was narrowed to the originating design requests, rejected artifact/claim, correction, and relevant response boundaries. Do not treat the broad union as fully semantically reviewed.

False positives included deployment/status-only messages, backend/data audits without a design rejection, operational browser requests, coordination/process instructions, feature requests, ordinary profanity, and copied/generated status or review text. Candidate windows were not counted as failures merely because they contained rejection vocabulary.

## Findings

Courta evidence shows repeated rejection of delivered UI as visually different from Figma or based on the wrong reference/state. On 2026-09-01, the current publish-consent form was reported to have incorrect checked state and button arrangement; the assistant stated that Figma frames still existed, so the problem was implementation comparison rather than absent design source. On 2026-09-09, the wrong profile-stats artifact was used; the assistant acknowledged the wrong screenshot/crop and reported replacing it. On 2026-09-10, the assistant acknowledged that current runtime screenshots had not been compared against Figma and that the prior ledger did not establish current-head proof.

On 2026-09-13, the user required each listed point to be checked against Figma, current backend, UI, and live behavior. The ensuing audit reported several frontend gaps and some fixes, but those are assistant-reported checks and code changes, not independent verification in this review. On 2026-09-16, the user described a broad set of owner and player UI mismatches: collapsed publish flow, missing validation, untranslated dynamic labels, broken back behavior, mobile header mismatch, incorrect modal/sheet behavior, missing error/confirmation states, spacing/color/size differences, missing information, and clipping. The assistant first said no code changed, then acknowledged the sweep had followed the wrong direction and reported a process correction; no direct proof of a complete fix appears in the reviewed sequence.

On 2026-09-17, further rejections covered overflow/clipping, missing border and padding, incorrect color, and a request to use the actual Figma image/layers and compare component tokens and responsive CSS. The assistant reported specific measurements and targeted corrections, including restored border/color/gutters and viewport checks. On 2026-09-30, a separate layout complaint identified missing desktop schedule padding; the assistant attributed it to a zero-padding responsive rule and reported restoring a 24 px desktop gutter while preserving mobile behavior.

Puremon evidence shows iteration failures and inconsistent layout. On 2026-10-31, the user rejected color semantics because the same color represented unrelated entities; the assistant reported distinct semantic colors/labels and later adjusted member-color meaning after another correction. Repeated rejections then described oversized/clunky rows, missing padding, and designs that still did not reflect the original requirements. The assistant stated that the screen had been held static during an audit, so the user saw no visible iteration, and later acknowledged patching new screens without comparing them to existing application screens. A subsequent broad review reported desktop/mobile layout, overflow, keyboard, contrast, search, and clipping defects, while also acknowledging the visual recheck was unfinished.

On 2026-11-01, a release-event filter and color semantics were challenged; the reviewed sequence does not establish a resolved response. On 2026-11-04, multiple manual-entry/save-flow rejections identified an unusable, cluttered form, missing save affordance, disclosure/layout problems, and clipped picker content. The parent independently inspected those Puremon sequences. Later assistant statements report fixes and checks, but they remain historical assertions here.

## Evidence boundary and gaps

User-authored rejection messages establish reported defects and requested constraints. Assistant messages establish what the assistant claimed to inspect, change, or verify; they do not independently prove those actions or outcomes. This review did not inspect project runtime, code, screenshots, or tool-action records. Image payloads were not extracted; image markers in messages therefore do not establish visual content. Skill requests in message text do not prove that a skill was loaded or followed; tool-action provenance is unknown.

The index recorded 973 malformed physical lines in four Courta Codex logs, 218 out-of-time records, zero missing timestamps, duplicate rows, read gaps, or files changed. Malformed line ranges were retained in the in-memory index but their content was not interpreted; they are an explicit coverage gap. Credential-bearing rows, code blocks, URLs, and opaque identifiers were excluded or sanitized during semantic reading; one credential-bearing record was excluded. No raw excerpts, session identifiers, credentials, copied screenshots, or tool transcripts are retained here. Assistant-reported test, browser, council, and deployment outcomes were not independently verified. This is a bounded history review, not an all-history audit or current product verification.

## Locators

Locators use project, date, human ordinal, and source line only. Exact source-log paths and selected verification ranges were sent transiently to the parent for independent checking; source identifiers are intentionally not persisted.

- Courta, 2026-08-13, ordinal 43, source line 45036: schedule/detail visual rejection.
- Courta, 2026-09-01, ordinals 9–10, source lines 18296 and 19970: publish-consent form state and arrangement.
- Courta, 2026-09-09, ordinal 41, source line 268662: wrong profile-stats reference artifact.
- Courta, 2026-09-10, ordinal 50, source line 301800: runtime screenshots were not Figma comparisons.
- Courta, 2026-09-13, ordinals 61 and 63, source lines 325405 and 327549: point-by-point verification demand and follow-up.
- Courta, 2026-09-16, ordinals 6 and 9, source lines 3266 and 3385: broad owner/player UI mismatch rejection.
- Courta, 2026-09-17, ordinals 46, 48–49, 52, 54, 56–57, source lines 25150, 25214, 25548, 27114, 27193, 27207, 27435: overflow, spacing, color, Figma-layer and responsive-token corrections.
- Courta, 2026-09-30, ordinal 2, source line 2326: missing desktop schedule padding.
- Puremon, 2026-10-31, ordinals 23, 36, 40, 42, 50, 52, 60, 62, 71, source lines 1156, 3784, 4052, 4060, 4476, 4486, 4567, 4571, 5998: color semantics and repeated layout/iteration failures.
- Puremon, 2026-11-01, ordinal 82, source line 17993: release-event filter and semantic-color rejection.
- Puremon, 2026-11-04, ordinals 251–256 and 272, 279, source lines 32222, 32226, 32238, 32276, 35392, 36068: manual-entry, save affordance, and clipped-flow rejections.
