---
title: "Placement progress instrumentation and parity"
type: synthesis
created: 2026-12-16
updated: 2026-12-17
status: review
author: llm
---

# Placement progress instrumentation and parity

## Evidence base

The read-only observer records active request DAG progress at one scheduled
placement callback, including pending dependencies, completed tasks and nodes,
running tasks and elapsed times, queued tasks and plans. Readiness events
record when all task inputs have arrived. They are outcome labels and must
remain separate from decision-time inputs. Queue depths and weighted busy,
idle, cold and provisioned capacity are sampled by node and function every
10 seconds from warmup to the end of the arrival window. Samples represent
the state before events at a boundary. Busy utilization divides weighted
busy capacity by physical capacity. These are point samples, not time-weighted
utilization or per-task waiting-time measurements.

The parity check compares plain and instrumented F7 on the previously
inspected Stage 4 training scenarios. Arrival, initial layout, keyed service
draws, completed request IDs, event hashes, P99, moves and completion counts
matched. The selected callback prefix and P99 also matched the archive.

| Workload | Seed / callback | Readiness events | Queue samples | Parity |
|---|---:|---:|---:|---|
| MapReduce | 12123 / 12 | 246000 | 91 | Pass |
| Video | 12114 / 4 | 12932 | 91 | Pass |
| ML | 12131 / 12 | 217452 | 91 | Pass |
| ExCamera | 12108 / 12 | 6336 | 91 | Pass |

All observed readiness events matched the expected number for planned
requests. Compressed captures and per-case checks are in
`output/data-analysis/placement-progress-parity/`. The command is
`python -m testbed.diag.check_placement_progress_parity APP` using the project
environment. Tests cover boundary sampling and weighted capacity accounting.

## What stays open

Parity covers four native F7 continuations with one scenario per workload.
It establishes instrumentation consistency on these previously consumed
scenarios. [[placement-scorer-two-tests]] records the earlier limits
of saved progress data. Counterfactual placement effectiveness requires a
separate comparison with matched branches.

## Hindsight placement pilot

The subsequent pilot used the native F7 continuation's next 60 seconds of
readiness counts plus current queued tasks in the existing linearized
allocator. It intervened at one selected callback per scenario, retained F7's
replica counts and resumed normal F7 control. All branches matched
arrival and completed-cohort hashes and keyed service draws. Results are in
`output/data-analysis/placement-progress-hindsight-v1/`.

| Workload | Seed | F7 P99 (s) | Hindsight P99 (s) | Change | Layout changed |
|---|---:|---:|---:|---:|---|
| MapReduce | 12123 | 1.355927 | 1.355927 | 0% | No |
| Video | 12114 | 47.584723 | 47.584723 | 0% | No |
| ML | 12131 | 46.643241 | 46.643241 | 0% | No |
| ExCamera | 12108 | 96.805940 | 96.805940 | 0% | No |

### Feasibility correction from saved records

**All four ties were forced.** In each training bank identified by the
pilot's `case.path`, `current == target` entry by entry. The allocator in
`testbed/diag/forecast_headroom_allocator.py` calls `solve_layout` in
`testbed/diag/host1_joint_retention.py`. It matches F7's number of added
replicas exactly and preserves each function's total. With zero additions
and zero removals the running layout is the only possible answer. These
four cases provide no comparison of forecast quality. The pilot used
current queues and future readiness on the native trajectory. Future
queue trajectories and alternative-specific congestion were never supplied.

The earlier [[coverage-placement-diagnosis]] used a different constraint.
It allowed exchanges while preserving counts at the callback. In the 29
saved states, 24 had an unchanged F7 target, including 9 of the 10 states
with a tested P99 saving of at least 2%. For the four exact pilot keys,
the best of the 12 saved candidates changed P99 by 0.00% on MapReduce,
−0.13% on Video, −7.19% on ML and −4.19% on ExCamera. These are retrospective
minima from `output/data-analysis/placement-scorer-two-tests/results.json`
matched by workload, seed and callback. They measure opportunity only.

### Separate ML observation

The earlier `testbed/diag/run_progress_hindsight_pilot.py` used future
readiness alone at all eligible callbacks. On ML 12131 it changed two
proposals out of 15, with matched arrivals, service draws and completed
cohorts. P99 fell from 46.6432 to 39.5156 s (15.28%). This is one consumed
trace. It cannot identify the helpful decision, isolate forecast value
against a past-only predictor, or establish recurrence. Native readiness
can become stale after the first changed placement.

Only `output/data-analysis/placement-hindsight-pilot/690.ml.json` in the
older directory verifies a whole-policy result. The other three files
contain single-callback results and may have replaced earlier summaries.
Use the separate v1 directory above for the four single-callback results.
This correction used saved records only.
