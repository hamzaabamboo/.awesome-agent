# Token accounting and benchmark audit — 2026-11-11

## Accounting

The goal counter reported 136,043 tokens and 1,313 seconds. It is not the provider billing ledger. Parent-session cumulative token samples surrounding that goal show:

| Measure | Tokens |
| --- | ---: |
| Input processed | 13,087,872 |
| Cached input, included above | 12,997,376 |
| Uncached input | 90,496 |
| Output | 40,272 |
| Reasoning output, included above | 21,234 |
| Total processed input plus output | 13,128,144 |

Input cache hit rate: 99.309%. Uncached input plus output: 130,768 tokens. These quantities have different pricing and must not be equated with dollars or the goal counter. Boundary samples are 04:11:37.153–04:34:05.758 UTC; goal boundaries are 04:12:16–04:34:10 UTC. This is an approximate window, not an exact per-task invoice. Child-provider usage is unavailable and excluded. No assumption that cache hits are free. No cost estimate or savings claim.

Source: current-project parent-session token_count metadata only; no chat content or private identifiers persisted. Native Claude thread lookup now returns thread_not_found; saved provenance has null token_usage. No new paid/model calls made to fill that gap.

## Benchmark verdict

Existing single model runs: Claude baseline 9/9 in 22.924 seconds, three command events; Claude extra contract 9/9 in 28.349 seconds, four events and one portability failure recovered. Contract arm was 23.7% slower in this observation, with no correctness gain. One run per arm cannot establish a reliable speed ranking. Codex scored 9/9; comparable timing and token usage were not captured.

Fresh local verification ran the existing grader serially five times per frozen fixture: all fifteen runs scored 9/9. Median wall time including Python startup: Claude baseline fixture 71.56 ms, contract fixture 76.30 ms, Codex fixture 72.18 ms. These are evaluator overhead measurements, not model inference speed or new independent model trials.

Decision: retain baseline steering; do not promote contract or switch default model. Current fixture has a ceiling effect and cannot establish smarter behavior. A meaningful future model benchmark needs harder preregistered task variants, independent repeated runs, equal settings, provider input/cache/output/reasoning counters where exposed, latency, tool calls, correctness and scope violations. Missing provider usage must remain null; never infer it from text length or runtime.

Machine-readable measurements: usage-benchmark.json. No global configuration changes, installations, commits or pushes.
