---
title: "Results of the corrected F7 local replica exchange study"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: review
author: llm
---

# Results of the corrected F7 local replica exchange study

## Evidence and validity

This is the analysis of the fresh-trace rerun registered in [[f7-replica-exchange-study-v2-corrected]]. It uses 12 traces (three per workflow), 89 sampled states, and 267 full-run branches. All branches completed the same measured request cohort; no evaluation traces were opened. A capture audit found 12/12 trace files, valid 10-node upstream matrices, and no planned node outside 0–9. The focused regression check passed 7/7 tests. Results from the first v2 attempt are preserved separately and excluded because its task-to-node snapshot was incorrect.

The registered material-win threshold is a P99 reduction of at least 1% in one sampled full-run branch. “Win/harm/tie” counts below are state-level classifications; states from the same trace are repeated counterfactuals, not independent samples. All summaries are descriptive.

## Opportunity coverage

| Workflow | F7 decision events scanned | Feasible queue-pressure events | Feasible opportunity pairs | Feasible anticipatory-control pairs | Sampled opportunity / control states |
|---|---:|---:|---:|---:|---:|
| ML | 675 | 94 | 139 | 3,071 | 12 / 12 |
| MapReduce | 675 | 322 | 587 | 7,172 | 12 / 12 |
| Video | 675 | 11 | 13 | 3,110 | 6 / 12 |
| ExCamera | 675 | 93 | 149 | 1,630 | 11 / 12 |

The screen found many more queue-pressure opportunities in MapReduce than Video. The eligible action still requires a genuinely idle donor with no local queue, incoming work or unfinished upstream demand.

## Three-way outcomes

P99 is arrival-to-completion in seconds. Cross-host traffic is MB per completed workflow. The mean values in these columns average the sampled state counterfactuals within a workflow and are descriptive; they are not pooled request-level P99s.

| Workflow | Conversion vs keep: win / harm / tie states | Conversion vs removal: win / harm / tie states | Traces with ≥1 material win vs keep / removal | Mean P99 keep / remove / convert (s) | Mean cross-host MB/completion keep / remove / convert |
|---|---:|---:|---:|---:|---:|
| ML | 2 / 0 / 22 | 0 / 0 / 24 | 1/3 / 0/3 | 3.508 / 3.444 / 3.444 | 0.602 / 0.597 / 0.593 |
| MapReduce | 4 / 0 / 20 | 1 / 0 / 23 | 3/3 / 1/3 | 3.974 / 3.930 / 3.923 | 0.011 / 0.012 / 0.012 |
| Video | 1 / 5 / 12 | 1 / 1 / 16 | 1/3 / 1/3 | 36.693 / 36.858 / 36.890 | 4.091 / 4.097 / 4.144 |
| ExCamera | 3 / 3 / 17 | 4 / 1 / 18 | 1/3 / 2/3 | 84.656 / 84.916 / 84.798 | 5.537 / 5.505 / 5.611 |

No workflow meets the registered advancement rule of material conversion wins against both keep-F7 and removal on at least two traces. In MapReduce, conversion beats keep on all three traces at least once, but it beats removal on only one. Thus most of the apparent MapReduce P99 improvement does not isolate a benefit from adding recipient capacity. Video has few queue-pressure events and more harms than wins. ExCamera is mixed across traces. ML has two wins against keep in one trace, but neither beats removal materially.

## Cases that show a learnable signal may exist

ExCamera seed 2371 contains the clearest repeated pattern. Converting an idle `encode` replica to `rebase` at node 4 (60 s and 164 s) and node 5 (72 s) reduced full-run P99 by 1.503 s, 1.813 s and 2.196 s respectively, or 1.7–2.5%. The same reductions appeared versus removal, so those branches do isolate a contribution from recipient capacity. At these states, `rebase` had 13, 24 and 18 unfinished upstream tasks assigned there; `encode` had no local queued or upstream demand, with 12, 1 and 12 idle donor replicas at the respective nodes. Cross-host traffic rose by 0.413–0.574 MB per completion. These are separate one-change replays from three states, not a test of applying both node-4 and node-5 conversions together.

The contrary ExCamera case shows why queue length alone is inadequate: at seed 2370, time 92 s, converting an idle `rebase` replica to `encode` at node 3 when `encode` had four queued tasks increased P99 by 2.359 s versus keep and 1.801 s versus removal. There was no observed upstream work for `encode` at that node. The full workflow outcome therefore depends on which stage is accelerated and the dependency work it exposes downstream.

There are smaller echoes elsewhere. In ML seed 2362, converting `generate` to `train` at node 4 with 18 then 6 unfinished upstream tasks improved P99 by 0.756 s (8.5%) versus keep, but removal tied the conversion. In MapReduce seed 2365, converting `map` to `reduce` at node 5 with ten queued `reduce` tasks reduced P99 by 0.079 s (1.3%) versus keep and 0.062 s versus removal. Video seed 2368 had one `analyse`-to-`decode` conversion that reduced P99 by 1.527 s (3.8%) versus keep and 0.488 s versus removal, while adding 1.131 cross-host MB per completion.

## Decision

The experiment found candidate-level P99 headroom and an interpretable graph signal: unfinished dependency work at the recipient, together with donor idleness and the direction of the function exchange. The effect is concentrated in individual traces and does not meet the registered replication threshold. Do not train the transformers from these results yet.

The next useful diagnostic is a preregistered paired-location replay on fresh development traces: keep, each of the two single conversions, both conversions together, and removal controls from matched states. Start with the ExCamera encode-to-rebase pattern, then test whether the same observable signal appears in MapReduce. That directly tests whether the two-location pattern is additive or reproducible before building a learned scorer.

The full state-by-state and per-trace outputs are in `output/data-analysis/f7-replica-exchange-results-corrected/` (`state-comparisons.csv`, `trace-summary.csv`, and `summary.json`).

## Evidence base

The frozen design is documented in [[f7-replica-exchange-study-v2-corrected]]. The defective first attempt and its capture bug are described there and excluded from this analysis. The earlier conversion and reset findings remain descriptive context in [[f7-conversion-replication-replays]] and [[f7-reset-cross-workflow-results]].

## What stays open

Whether the ExCamera node-4/node-5 gains repeat on fresh traces, whether a joint two-location action improves beyond either single conversion, and whether the same graph signal can identify useful exchanges in MapReduce remain open.
