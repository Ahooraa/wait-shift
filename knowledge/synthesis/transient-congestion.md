---
title: "Transient congestion from unfinished workflow tasks"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Transient congestion from unfinished workflow tasks

The saved snapshots support accurate timing of many already-active tasks.
They do not yet support accurate whole-system queue forecasts or a better
placement selector than the packing preview. This is an exploratory check
on one consumed decision per workload.

## Evidence base

[[placement-progress-instrumentation]] supplies parity-checked progress
snapshots, readiness events and 10-second queue samples. These match the
four banks used in [[saved-readiness-layout-ranking]]. Other Stage 4
decisions lack corresponding progress snapshots. The protocol and fixed
implementation are in `output/data-analysis/transient-congestion/protocol.md`
and `testbed/diag/transient_congestion.py`. Scores were saved before
joining P99 outcomes. All outcomes were previously consumed.

The projection schedules the active DAGs with nominal service times,
observed running-task elapsed times, service slots and transfer delays.
It uses the last parent input for joins and routes newly ready tasks to
the earliest projected finish. It omits future arrivals, moves, later
re-layouts and storage constraints. For already ready work in transit it
uses the plan and an estimated arrival. Existing queues are ordered by
request and task IDs, which approximates F7's priority. The result is a
simple diagnostic, with no fitted parameters.

### Forecast accuracy

Readiness labels cover tasks of requests active at the decision with
positive pending dependencies, in six 10-second bins. WAPE is the sum of
absolute function/bin errors divided by the observed count. The uniform
comparison spreads the same predicted function totals evenly over bins.
Queue WAPE uses node/function snapshots at 8, 18, 28, 38, 48 and 58 seconds.
Those snapshots include all work and subsequent F7 actions. The projection
includes only the initially active cohort, so queue error cannot be
attributed solely to timing or routing.

| Workload | Active requests | Ready tasks actual / predicted | Readiness WAPE | Uniform WAPE | Queue WAPE | Queue peak actual / predicted |
|---|---:|---:|---:|---:|---:|---:|
| MapReduce | 35 | 160 / 160 | 0.00% | 166.67% | 100.00% | 5 / 0 |
| Video | 187 | 397 / 397 | 2.52% | 72.71% | 82.72% | 89 / 63 |
| ML | 2,661 | 2,040 / 2,040 | 0.00% | 166.67% | 85.82% | 5,164 / 3,246 |
| ExCamera | 44 | 239 / 245 | 13.39% | 45.89% | 101.27% | 22 / 17 |

Per-task matched readiness time MAE was 0.072, 0.925, 0.076 and 2.902
seconds respectively. ExCamera had one missing and seven extra predicted
ready tasks within the window. Zero bin error on these snapshots does
not establish exact timing or generalization. Queue peaks are maxima over
six sampled times and may miss shorter spikes.

### Placement comparison

Each rule uses the same archived count-preserving candidate bank and one
changed callback followed by F7. The primary bank permits at most two
relocations. The projection selects the lowest mean remaining completion
time for the active cohort, or the least integrated active queue. The
combined rule prioritizes the frozen packing preview and breaks ties by
queue area. P99 measures full workflow arrival-to-completion latency.

| Workload | F7 P99 (s) | Packing P99 (s) | Queue area P99 (s) | Mean delay P99 (s) | Combined P99 (s) |
|---|---:|---:|---:|---:|---:|
| MapReduce | 1.356 | 1.356 | 1.554 | 1.554 | 1.554 |
| Video | 47.585 | 47.585 | 47.585 | 47.585 | 47.585 |
| ML | 46.643 | 43.290 | 43.290 | 46.643 | 43.290 |
| ExCamera | 96.806 | 96.806 | 93.094 | 93.094 | 93.094 |

MapReduce's queue-based choice worsened P99 by 14.60% despite perfect
readiness-bin totals. ML's combined result matches packing. ExCamera's
queue-area choice improved P99 by 3.83%, with the best saved layout at
92.753 seconds. Video's best saved improvement was 0.13%.
With the full bank, ExCamera's packing and queue-based choices both
reach 94.777 seconds, a 2.10% improvement. ML's queue-area choice reaches
43.331 seconds, while the combined rule reaches the same P99 as packing.

The task-level audit and individual queue samples are in
`output/data-analysis/transient-congestion/queue-audit.json`. Run
`python -m testbed.diag.transient_congestion rank`, then
`python -m testbed.diag.transient_congestion evaluate`. The audit is
reproducible with `python -m testbed.diag.transient_congestion_audit`.

## What stays open

A useful next measurement would separate future arrivals, route changes,
mover effects and active-cohort waiting under each candidate. The current
snapshots contain one decision per workload. They cannot establish
repeatability or show that a graph or set transformer improves on packing.
Training remains on hold.
