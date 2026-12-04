# Measured behavior change — 2026-11-11

Compared committed HEAD sync with working-tree --skills-only using five fresh targets per arm. Each target contained three custom command/rule files and one local skill source. Executed actual engine; remote installs disabled. No user home was targeted.

| Outcome | Committed default sync | Scoped sync |
| --- | ---: | ---: |
| Custom files preserved byte-for-byte | 0/15 | 15/15 |
| Generated skill/prompt outputs readable | 20/20 | 20/20 |
| Median execution, this fixture | 315.1 ms | 190.53 ms |

The improvement is an opt-in scope: update managed skills/prompts while preserving commands/rules. Full sync retains its intentional reset behavior; comparing modes measures different supported scopes, not a full-sync regression fix. The feature already existed in this task's working tree; this follow-up adds direct committed-before/current-after measurements, not a new implementation. Not deployed to user configuration. Timing is diagnostic, not a general performance claim.

## Reporting rule

A passing test count establishes correctness only. Every claimed improvement must identify a baseline, changed behavior, comparable measurement and practical effect. Regrading frozen model outputs cannot count as independent model trials or intelligence improvement. Current model comparison remains tied and non-discriminating.

Raw measurements: sync-visible-delta.json. Fixture paths and complete process output remain in the named repository-owned build directory. No model calls, global sync, installs, commits or pushes.
