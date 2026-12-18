---
title: "Paired task traces for placement exchanges"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Paired task traces for placement exchanges

## Evidence base

Follow-up to [[coverage-placement-diagnosis]], with 13 instrumented branches from six previously consumed states. A frozen manifest in `output/data-analysis/coverage-placement/mechanism-stage1/manifest.json` identifies the saved layouts. All branches reproduced their saved event hash, P99, completed count, request moves and cold starts, and matched arrival, request-cohort and keyed service-draw hashes. The 12108 native and winning branches were traced before a filename amendment. The recorder was narrowed after the ML native branch to avoid recording arrival predictions. The independently replayed ML alternative also passed parity. These changes did not use new outcomes to select layouts. No model was trained.

The task trace records the time from first queue entry to start, including any intervening moves and transfers. It does not record separately when inputs first became ready, so this is not pure queue residence. Controller snapshots were captured before each adjustment, nominally every four seconds. The 60-second snapshot is before that scheduled adjustment, not after it. Full task and request records are compressed beside `paired-summary.json`. The summary pairs complete in-window workflows by ID, using F7's own P99 as the tail cutoff. Affected-tail aggregates include workflows above that cutoff in either branch. Task waits are sums over these workflows for tasks completing at or after the decision. They are descriptive and are not additive workflow makespan components for parallel tasks.

| Workload / seed | F7 P99 | Alternative P99 | Helped / harmed workflows | Newly above / left F7 tail | Largest individual loss |
|---|---:|---:|---:|---:|---:|
| MR 12108 best | 1.257 | 1.219 | 3,036 / 1,138 | 11 / 103 | 0.357 s |
| MR 12108 coverage | 1.257 | 1.441 | 1,210 / 2,903 | 476 / 10 | 1.035 s |
| MR 12123 coverage | 1.356 | 1.554 | 1,322 / 3,904 | 478 / 9 | 1.172 s |
| MR 12127 best | 2.651 | 2.396 | 4,933 / 3,951 | 94 / 223 | 2.124 s |
| ML 12131 best | 46.643 | 43.290 | 35,959 / 4,328 | 0 / 725 | 1.66 s |
| ExCamera 12108 best | 96.806 | 92.753 | 65 / 72 | 1 / 2 | 6.39 s |
| Video 12114 worst | 47.585 | 49.812 | 847 / 1,304 | 48 / 4 | 12.33 s |

Helped and harmed use a one-microsecond threshold. The selected best and worst alternatives were chosen retrospectively, and the samples cannot estimate online performance.

### MapReduce

For the 12108 winning alternative, combined shuffle-task waiting among 184 affected-tail workflows fell from 43.7 to 18.9 seconds. For the coverage alternative, it rose from 68.5 to 246.1 seconds among 649 affected-tail workflows. Of that latter increase, node 6 accounted for 52.1 to 222.3 seconds after the first 60-second interval. Aggregate reduce-task waiting remained below 0.12 seconds in each branch. The candidates changed multiple locations. This establishes a large shuffle-wait difference and its location, while the causal role of busy donor capacity remains unresolved.

On 12123 the harmful coverage exchange removed the last shuffle replica from host 2. Affected-tail shuffle waiting rose from 38.4 to 271.7 seconds across 494 workflows. Node 9 accounted for approximately 244.8 seconds in the alternative, including 121.8 seconds within the first interval. Four seconds after the decision, the sampled total queue was 11 in the alternative versus zero in F7. Node-level routing, removal, and later control could all contribute. The traces do not isolate one causal path.

On 12127 the winning exchange reduced affected-tail shuffle waiting from 405.9 to 199.6 seconds across 317 workflows. Aggregate waiting across reduce tasks increased from 67.4 to 87.2 seconds. At the callback 120 seconds later the sampled total queue was 5 versus 39 in F7. A further scheduled re-layout could change these values immediately after the snapshot. The downstream congestion hypothesis is therefore not sufficient to explain the two contrasting MapReduce cases. Shuffle distribution and later queues merit investigation.

### Other workloads

ML's winning exchange reduced tail workflows' task 1 and task 2 waits from 24,313 to 18,824 and 24,291 to 18,852 total seconds respectively, while task 0 waiting rose from 9,097 to 12,067 seconds. These are aggregate waits over the same tail cohort, not elapsed time for one workflow. The 120-second queue snapshot was 6,873 versus 7,274 tasks in F7. Task relocations rose from 1,028 to 1,190. A universal move penalty could discard this win.

ExCamera's P99 improved in a small changed cohort. Its tail contained few workflows, with 1 new entrant, 2 departures, and individual losses up to 6.39 seconds. Wait changes are distributed among tasks. This case does not identify a single dominant queue mechanism.

Video's worst tested exchange increased P99 to 49.812 seconds and put 48 workflows above F7's cutoff while four left it. Total task-0 wait among affected-tail workflows rose from 1,709 to 1,985 seconds even though task-1 and task-2 waits fell. This supports checking whether a donor's stage becomes the new bottleneck, without proving the chosen exchange alone caused that queue pattern.

## What stays open

These full-continuation matched branches support queue displacement and persistence as mechanisms worth testing, but do not identify their individual causal contribution. The snapshots are pre-adjustment and the task trace does not include complete per-move destinations or per-request input readiness. Later placements remain active and can alter replica counts. Isolate the different components with independently varied, feasible exchanges and capture per-move source and destination, readiness, queue entry and exit, and post-adjustment layouts. Preserve the observed harms as well as wins. A future general policy must learn when to retain capacity and how other nodes and stages can absorb displaced work. Compare an information-matched simple rule and a graph/set model on disjoint source rows before claiming a learned advantage.
