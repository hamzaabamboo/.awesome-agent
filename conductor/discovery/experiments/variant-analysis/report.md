# Variant-analysis trial — 2026-11-11

## Summary

Tested one individual skill's root-cause expansion and triage procedure on ten synthetic Python authorization functions. No real authentication, accounts or user data involved. The independent reviewer was assigned only the fixture, policy, known seed and upstream procedure and instructed not to read the runtime oracle or labels. File access was not independently instrumented. The parent authored the fixture, so this is a small transparent demonstration, not a representative benchmark.

Source: [variant-analysis](https://github.com/trailofbits/skills/tree/main/plugins/variant-analysis/skills/variant-analysis). Entrypoint, four stage references and report template read through EOF. Narrow direct skill procedure used; no fan-out workflow, paid model API or upstream executable run.

## Original vulnerability

Root cause: equality can grant access without establishing authentication and a nonempty actor identity. Seed is fixture.py:a01: `return actor == owner`.

Policy: identifiers are None or strings; grant requires authenticated, nonempty actor and exact ownership equality. Runtime cases include missing IDs, empty strings, ordinary IDs, the literal string None and Unicode IDs.

## Search and results

| Method | Candidates flagged | True bypasses | False positives | Missed bypasses |
| --- | ---: | ---: | ---: | ---: |
| Literal seed-line search, executed with rg | 2 | 1 | 1 | 4 |
| Independent skill-guided semantic review | 5 | 5 | 0 | 0 |
| Independent matched review without skill references | 5 | 5 | 0 | 0 |

Executed 1280 pure function calls: 8 actor values × 8 owner values × 2 authentication states × 10 functions. Results and counterexamples are machine-reproducible in oracle.json and results.json. Literal search is a deliberately simple baseline, not the model control. A fresh matched reviewer using the same native default model, fixture, policy and seed but no skill references independently returned identical labels. Both tasks prohibited oracle reads; compliance is agent-reported rather than independently logged. One run per arm; no causal uplift, general accuracy, repeatability or token saving is claimed. Observed recall delta:0; observed false-positive delta:0.

The blind reviewer expanded from direct equality to surrounding guards, normalized/coerced/reversed operands and a comparator API, then inspected protections. The final verdict was checked against runtime outcomes, not accepted from model agreement.

## Findings and safe lookalikes

- a01 and a09: grant to an unauthenticated matching actor. Fixture severity high, confidence confirmed by executable counterexamples.
- a03: authenticated missing/empty IDs compare equal. Fixture severity high, runtime-confirmed.
- a05: fallback normalization collapses absent identities. Fixture severity high, runtime-confirmed.
- a07: string conversion aliases missing IDs with textual IDs. Fixture severity high, runtime-confirmed.
- a02, a04, a06 and a08: effective guards reject the same-root bypass. Literal search incorrectly flagged guarded a04; semantic review rejected it.
- a10: no auth bypass in the tested domain, but Unicode inputs raise TypeError. The reviewer independently mentioned that exception. The runtime oracle initially grouped all policy mismatches; scoring was corrected to distinguish unauthorized grants from separate runtime errors. No favorable score is obtained by hiding the exception: oracle.json retains both categories.

## Decision and regression guard

Decision: reject automatic adoption on this evidence. The trial installed only variant-analysis through the existing registry/helper, then removed that task-owned installation and registry entry after the matched control showed no detection advantage. The removal command exited0; global skill path and lock entry absence verified. No whole package installed. The skill may help organize harder work, but that is not demonstrated here. Existing scope and verification rules remain unchanged.

Reproduce: `DO_NOT_TRACK=1 python3 conductor/discovery/experiments/variant-analysis/evaluate.py`. It executes all cases and scores the saved blind verdict. No shell subprocesses from the fixture, network, credentials or production state are involved; the evaluator invokes rg only to reproduce the literal baseline.

Next evidence needed before claiming effectiveness beyond this fixture: held-out harder cases and repeat runs with recorded model/runtime settings and usage. Both tasks used native default settings within this session, but exact settings/token billing and access isolation are not independently recorded; no measured token-saving claim. Trial outcomes are negative adoption evidence, not proof the skill is useless generally.
