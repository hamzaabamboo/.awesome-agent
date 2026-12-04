# Other-project design-history review

## Scope and method

Read-only review of Codex and Claude main-session records modified on or after 2026-08-11, retaining timestamped records from 2026-08-11T00:00:00Z through 2026-11-11T09:14:30.194Z. Codex project attribution used the first session metadata record; Claude attribution used encoded project folder and working-directory metadata. Subagent, memory, and tool-result directories were excluded. The four projects assigned to separate readers were excluded before transcript reading.

The stable `design-episodes.mjs` parser yielded 108 candidate windows and 132 flagged human-message rows. Semantic reading classified 65 rows as genuine design rejection/correction evidence, 58 as false positives, and 9 as uncertain or related context. Repeated messages within the same episode were deduplicated in synthesis, not counted as separate incidents. Generated metadata/review prompts, copied rules, tool output, task requests, generic profanity, and skill names without invocation evidence were not treated as rejections.

## Coverage

| Project | Main-session files (Codex/Claude) | Timestamp span | Candidate windows / flagged rows |
|---|---:|---|---:|
| `.awesome-agent` | 13 (5/8) | Aug 17–Nov 11 | 4 / 4 |
| `code` root | 10 (9/1) | Aug 26–Nov 5 | 4 / 4 |
| `code/LLerNote` | 6 (4/2) | Oct 31–Nov 11 | 0 / 0 |
| `code/badge-thing` | 1 (1/0) | Aug 18 | 0 / 0 |
| `code/eplus-apply` | 1 (1/0) | Oct 27 | 0 / 0 |
| `code/eventernote-report` | 4 (2/2) | Oct 8–Nov 9 | 2 / 2 |
| `code/flasta-research` | 2 (2/0) | Sep 30–Oct 4 | 0 / 0 |
| `code/ham-san.net` | 60 (55/5) | Sep 7–Nov 5 | 24 / 27 |
| `code/holypeak` | 2 (2/0) | Oct 8–Oct 13 | 1 / 1 |
| `code/inkless` | 1 (1/0) | Nov 5 | 1 / 1 |
| `code/joseki-practice` | 26 (18/8) | Oct 3–Nov 9 | 54 / 70 |
| `code/mimitomo-ayasaki` | 7 (6/1) | Sep 14–Nov 10 | 0 / 0 |
| `code/oshi-diary` | 6 (3/3) | Oct 17–Oct 27 | 7 / 10 |
| `code/receipt-printer` | 2 (1/1) | Sep 15–Oct 16 | 2 / 3 |
| `code/seiyuu-research` | 4 (0/4) | Oct 27–Oct 30 | 5 / 6 |
| `code/the-sorter` | 2 (0/2) | Oct 18–Oct 29 | 0 / 0 |
| `code/vibe-code-creations` | 1 (1/0) | Nov 9 | 0 / 0 |
| `code/vibe-code-creations/mixdex` | 5 (4/1) | Oct 13–Oct 15 | 4 / 4 |
| `code/with-meets-reminder` | 2 (2/0) | Sep 30 | 0 / 0 |
| `work/pksha-aitore` | 1 (1/0) | Aug 14 | 0 / 0 |
| Temporary scratch contexts | 49 (49/0) | Sep 28–Nov 11 | 0 / 0 |
| Other attributed contexts | 2 (2/0) | Sep 16 and Oct 14 | 0 / 0 |

Total: 208 selected main-session files (169 Codex, 39 Claude), 643,343 JSONL rows inspected, and 17,722 timestamped user/assistant messages retained within the date bounds. No selected files changed during reading. No subagent, memory, or tool-result logs were selected. Two malformed JSONL rows occurred in a `code` Codex rollout (2026-10-26, source lines 19871–19872). Twenty-five timestamped records fell outside the time bounds and were excluded; their individual locations were not retained. No timestamp-less messages, gaps, or duplicate retained messages were detected. Records at or after the upper bound were intentionally excluded.

## Evidence-backed findings

Locators below use project, date, human-message ordinal, and source line. They identify the main-session source without retaining private session identifiers. Assistant statements are reported as statements, not independently verified repairs.

| Project and locator | User evidence | Failure chain / response evidence |
|---|---|---|
| `joseki-practice`, Oct 4, ordinals 4/11/14, lines 806/1474/1569 | Reports multiple visible defects across board, animation, controls, evaluation display, and differences between 2D and 3D. Later identifies missing modes/loading behavior. | Assistant acknowledges incomplete testing and that renderer changes removed existing modes; later says modes were restored, while loading/flashing remained unresolved or unverified in the reviewed sequence. |
| `joseki-practice`, Oct 4, ordinals 103/104/106, lines 8507/8554/8600 | Corrects glyph, guide text, mark layering, spacing, thumbnails, and preset behavior. | Assistant admits marks were compressed into a bottom strip, thumbnails clipped, and glyph-count classification was wrong; later repair claims were not independently checked in this review. |
| `joseki-practice`, Oct 5, ordinals 304/313/314, lines 19892/20120/20214 | Rejects a forced overflow menu despite available space; then reports mobile clutter, misplaced panel, missing evaluation bar, and inability to find the panel. | Assistant says the overflow behavior was forced and panel removal caused the missing state; claims restoration, with no independent visual acceptance here. |
| `joseki-practice`, Oct 5, ordinals 360–363, lines 23475/23578/23602/23647 | Reports mobile notation wrapping/compression, then clipping, excessive width, and a missing panel resize handle after a claimed fix. | Assistant says the first clipping repair missed the requested behavior and describes further changes. No final user acceptance was captured in the candidate context. |
| `joseki-practice`, Oct 7, ordinal 24, line 1950; ordinal 27, line 2336 | Identifies marker/badge layering and explicitly rejects a banner treatment. | Assistant acknowledges overlapping/clipped markers. The second turn requests a visual redesign; the following flagged clarification says color coding itself was acceptable, so it is not a separate rejection. |
| `joseki-practice`, Oct 23, ordinals 23/24, lines 1591/1861 | Says a generated battlefield preview feels disconnected from the application, lacks detail, overuses flags, moves too slowly, and has crude weapon animation. | Assistant describes integration, style, and animation changes; acceptance remained pending in the read context. |
| `joseki-practice`, Oct 26, ordinals 5/6, lines 3738/3773; ordinals 17/18, lines 4403/4405 | Reports excessive travel/wait in the Kifu flow and layout shifts when coordinates change. | Assistant says it missed the import-to-review path; separately identifies coordinate-toggle and mobile-sheet reset behavior, then reports fixes without final acceptance evidence. |
| `joseki-practice`, Oct 27, ordinal 1, line 8 | Says beginner lesson flow is hard to locate and incoherent; asks for a restart. | Assistant later acknowledges earlier content was based on memory/engine assumptions instead of reading references and begins a source-backed rewrite. No final acceptance appears in the candidate window. User named skills; actual invocation is unknown because tool records were not read. |
| `joseki-practice`, Oct 29, ordinals 4/5, lines 1620/2212 | Reports missing timer/history and that tsume practice does not proceed as rapid-fire; asks whether testing occurred. | Assistant claims timer, stats/history, auto-next, and a browser test on a narrow mate-in-one case. These remain assistant-reported, with no user acceptance captured. |
| `joseki-practice`, Nov 6, ordinal 13, line 1574 | Identifies incorrect red arrow use in the reviewed visual. | Assistant says the same red made recommended and alternative moves resemble warnings; reports changing to green solid and muted-blue dashed arrows. The response mentions source checks, not a rebuilt/browser-checked result. |
| `joseki-practice`, Nov 6, ordinal 46, line 6623 | Requests engine selection as a selector instead of a button and objects to layout shown in an attached screenshot. | Text supports the control/layout correction; screenshot contents were not opened under this history-only scope, so no claim is made about image evidence. |
| `code` root, Oct 6, ordinal 36, line 2395; ordinals 54–58, lines 4697–5052 | Reports layout shift after a wrong quiz answer, responsive panel regressions, board sizing, and single-panel docking behavior. | Assistant says tests missed wrong-answer state, identifies camera restrictions/board-fit issues, and says a single panel covered the board; reports browser checks and layout changes. Those checks are assistant-reported only. |
| `code` root, Oct 26, ordinal 18, line 3443; ordinal 40, line 4842; ordinal 51, line 7811 | Reports a cluttered dashboard, a sparse/wonky result from incorrect MBTI assumptions, and screens that still bury key data. | Assistant acknowledges the table dominated the overview and that it implemented self-reported MBTI instead of the intended classification; later describes restyling without recorded user acceptance. |
| `holypeak`, Oct 8, ordinal 11, line 2413 | Reports a dense year-selection UI and asks for a more usable presentation. | Assistant says numerous year pills expanded the layout and describes replacing them with a selector and links. No independent runtime check here. |
| `mixdex`, Oct 13, ordinal 1, line 35 | Rejects the overall learning journey as centered on setup/checklists rather than practice goals. | Assistant recognizes the flow does not serve the intended learning journey. |
| `mixdex`, Oct 14, ordinal 29, line 30382; ordinal 33, line 30745 | Says status is too subtle and practice choice unclear; later rejects a changed border/foil treatment. | Assistant acknowledges low-contrast labels and an unclear chooser, then admits removing an existing foil treatment unnecessarily and reports restoring it. Browser verification is assistant-reported. |
| `oshi-diary`, Oct 17, ordinals 41/42, lines 4793/4797; Oct 18, ordinals 47/48, lines 17691/17693 | Reports unclear editor controls, absent zoom/edge adjustment, destructive cancel behavior, upload problems, and unintuitive layout; later gives a short direct rejection. | No conclusive repair or user acceptance captured for the first sequence; the later rejection has no response in its candidate context. |
| `oshi-diary`, Oct 18, ordinals 51/52, lines 17962/18166 | Reports that quick filters disappeared during visual cleanup and alignment was off; then identifies missing per-member coloring and empty-state guidance. | Assistant acknowledges an unauthorized UX regression and gives measured alignment offsets, reports filter restoration/alignment changes, and says browser checks passed. The latter state is not independently verified here. |
| `oshi-diary`, Oct 27, ordinal 19, line 5347 | Reports missing back/forward controls in photo adjustment, unusable batch apply, and cluttered gallery. | Assistant says crop lacks a previous action and batch apply acts immediately; no final repair is captured. |
| `ham-san.net`, Oct 21, ordinal 1, line 8 | Reports poor 3D page performance and weak visual quality; requests UX review. | Assistant identifies render/texture/raycast costs and describes optimization, but the user’s acceptance is absent from this candidate context. |
| `ham-san.net`, Nov 4, ordinal 64, line 40636; ordinals 81/82, lines 41749/41762 | Reports slow/poor loading and rejects the 3D graphic direction; also reports lag. | Assistant says the page loads a static hero and full Three.js upfront, describes replacing/measuring it, and acknowledges no browser testing for repeated design direction. No runtime acceptance evidence was read. |
| `ham-san.net`, Nov 5, ordinal 8, line 3817 | Reports that overexposure and absent animation remain after the preceding 3D design work. | Assistant says the earlier check missed overexposed areas and did not establish visible motion, then reopens the running scene for inspection. |
| `joseki-practice`, Nov 6, ordinal 10, line 2093 | Directly rejects the interface following the per-side engine selection request. | The reviewed response addresses inspecting the visible control and engine routing; no accepted repair is captured in this candidate context. |
| `oshi-diary`, Oct 21, ordinal 4, line 4512 | Reports incorrect color and off-center chip placement, referencing a screenshot. | Assistant identifies label height and inconsistent outlines; screenshot contents and final repair were not captured in this review. |
| `receipt-printer`, Nov 5, ordinal 20, line 3506 | Says the layer UI remains poor. | The response discusses inspected interactions, but does not establish an accepted visual repair. |
| `eventernote-report`, Oct 16, ordinal 1, line 7 | Requests redesign while retaining the existing feel and includes print-related requirements. | No adverse verdict or resulting failure was present; classified uncertain/context rather than a confirmed rejection. |

## Candidate classification notes

The following is the complete 132-row parser-candidate locator map. Each entry is `human ordinal:source line[class]`; Codex rollout timestamps are filename starts with UUIDs omitted. `Claude` identifies a Claude project/date file. `G` means genuine design rejection/correction evidence, `F` false positive, and `U` uncertain/context. Duplicate user messages remain separate rows when they have separate source locations.

```text
ham-san.net | 2026-09-09 | rollout 2026-09-09T23-42-51 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-09T23-45-05 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-09T23-59-22 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T00-10-29 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T00-21-44 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T00-31-19 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T01-11-22 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T01-17-04 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T01-26-45 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T01-35-25 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T01-45-12 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T01-51-31 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T02-08-09 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T02-15-47 | 1:7F
ham-san.net | 2026-09-09 | rollout 2026-09-10T02-21-52 | 1:7F
ham-san.net | 2026-09-10 | rollout 2026-09-10T16-04-08 | 6:722F
ham-san.net | 2026-10-01 | rollout 2026-09-30T02-56-02 | 30:29448G, 31:32275F
joseki-practice | 2026-10-04 | rollout 2026-10-04T01-41-36 | 4:806G, 11:1474G, 14:1569G, 22:1843U, 28:1942G, 40:2228G, 69:5383G, 70:5411G, 93:7640U, 103:8507G, 104:8554G, 106:8600G, 149:12073G, 161:12627G, 163:12743G, 185:13635F, 208:14556F, 209:14580F, 215:14771G, 233:15483F
joseki-practice | 2026-10-05 | rollout 2026-10-04T01-41-36 | 250:16885F, 252:16961F, 253:17268F, 304:19892G, 313:20120G, 314:20214G, 342:21851G, 345:21923F, 360:23475G, 361:23578G, 362:23602G, 363:23647G
joseki-practice | 2026-10-06 | rollout 2026-10-06T18-37-14 | 3:29F, 5:122U, 25:2903U
joseki-practice | 2026-10-06 | rollout 2026-10-06T21-49-46 | 16:733F, 36:2395G, 54:4697G, 55:4699G, 56:4721G, 58:5052G
joseki-practice | 2026-10-07 | rollout 2026-10-07T14-24-11 | 24:1950G, 27:2336G, 28:2356F, 35:2991F
joseki-practice | 2026-10-07 | rollout 2026-10-07T21-14-23 | 14:680U, 24:1314F, 44:2575G
holypeak | 2026-10-08 | rollout 2026-10-09T02-03-07 | 11:2413G
mixdex | 2026-10-13 | rollout 2026-10-14T02-35-30 | 1:35G, 5:1323U
mixdex | 2026-10-14 | rollout 2026-10-14T02-35-30 | 29:30382G, 33:30745G
oshi-diary | 2026-10-17 | rollout 2026-10-18T02-07-34 | 41:4793G, 42:4797G
oshi-diary | 2026-10-18 | rollout 2026-10-18T02-07-34 | 47:17691G, 48:17693G, 51:17962G, 52:18166G
joseki-practice | 2026-10-23 | rollout 2026-10-23T16-00-48 | 27:3818F
joseki-practice | 2026-10-23 | rollout 2026-10-23T16-01-19 | 1:112F, 8:527F, 14:858F, 23:1591G, 24:1861G, 67:5508G
ham-san.net | 2026-11-04 | rollout 2026-10-23T17-58-40 | 64:40636G, 69:41230F, 73:41361U, 81:41749G, 82:41762G
joseki-practice | 2026-10-26 | rollout 2026-10-26T10-38-19 | 1:12F, 5:3738G, 6:3773G, 17:4403G, 18:4405G
oshi-diary | 2026-10-27 | rollout 2026-10-26T11-53-00 | 19:5347G, 27:7161F, 32:11300F
code | 2026-10-26 | rollout 2026-10-26T12-33-45 | 18:3443G, 40:4842G, 51:7811G
seiyuu-research | 2026-10-28 | rollout 2026-10-26T12-33-45 | 110:41883F, 113:47045F, 115:47280F, 119:47886F, 120:47976F
ham-san.net | 2026-11-05 | rollout 2026-11-05T17-00-32 | 7:2377F, 8:3817G
joseki-practice | 2026-11-06 | rollout 2026-11-06T10-30-50 | 9:2085F, 10:2093G
joseki-practice | 2026-11-06 | rollout 2026-11-06T16-46-11 | 8:656U
joseki-practice | 2026-11-06 | rollout 2026-11-06T17-19-08 | 10:742F, 13:1574G, 30:3902F, 46:6623G
.awesome-agent | 2026-11-11 | rollout 2026-11-09T16-24-33 | 71:2461F
.awesome-agent | 2026-10-16 | Claude | 3:124F, 7:467F, 12:982F
code | 2026-11-05 | Claude | 1:9F
inkless | 2026-11-05 | Claude | 10:1645F
receipt-printer | 2026-11-05 | Claude | 20:3506G
eventernote-report | 2026-10-16 | Claude | 1:7U, 9:3144F
ham-san.net | 2026-10-21 | Claude | 1:8G, 4:4969F
joseki-practice | 2026-10-27 | Claude | 1:8G
joseki-practice | 2026-10-29 | Claude | 4:1620G, 5:2212G
oshi-diary | 2026-10-21 | Claude | 4:4512G
receipt-printer | 2026-10-16 | Claude | 19:1352F, 20:1376F
seiyuu-research | 2026-10-29 | Claude | 1:7F
```

False-positive rows include the 15 repeated Ham-san Blender item prompts: task instructions contain rejection language as a criterion, but are not evaluations of a delivered design. Other false positives are feature/task requests, copied task state, engine/tool complaints, data work, and ordinary profanity without a design verdict. Nine uncertain rows concern corrections or goals without a clear adverse verdict, including typography/extraction, rendering performance and repeated-crash concerns, a broader beginner lesson overhaul, a Mixdex spacing correction, an eventernote redesign request without a shown result, and a vague scrolling complaint.

## Limits and provenance

This is a history-context report only. It does not establish present product quality or runtime behavior. Assistant descriptions of repairs and browser checks are labeled as reports; this reader did not independently open projects or run applications. Some user messages referenced screenshots, but image contents were not inspected because the assigned source set was chat roots only. No skill invocation is inferred from skill names in user text; actual tool invocation is unknown unless directly evidenced in the reviewed message context. No raw transcript, session UUID, credential, screenshot, or private attachment identifier is retained here.
