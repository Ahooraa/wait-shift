---
title: "HOST-1 Video later re-layout opportunity capture"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# HOST-1 Video later re-layout opportunity capture

## Registration

This F7-only observer study asks whether a later scheduled re-layout repeatedly has both (1) a visible cross-host producer-to-consumer path and (2) a feasible count-preserving producer-consumer replica exchange targeting that path. The outcome of interest is opportunity frequency. No alternative layout is applied in this stage.

Use HOST-1, CAP-W2, native F7, 10 logical nodes, Azure arrivals and 900-second measured windows. Compare Video at medium and high demand on development seeds 468–473. These seeds were absent from result filenames and reservation seed metadata at reservation time. Their generated SeBS trace metadata are rows/offsets 83/3812, 63/10906, 102/626, 144/1552, 191/369 and 29/7500. Each window is 15 minutes. The selected windows are mutually disjoint. Formal seeds 7–10 remain excluded.

At each native scheduled callback, observe the 60-second history ending at that callback. A directed host path qualifies for inspection when its accumulated cross-host handoff volume is at least 1.0 MB and at least 10% of all cross-host handoff MB in that history window. A feasible targeted exchange must preserve exact F7 target function counts, weighted node capacity, at least one replica per stage, and each of F7's separate add/remove budgets. Candidate families and feasibility are those of the corrected HOST-1 study. Count each distinct layout once.

The recurrence gate for registering matched replays is at least one callback with a qualifying path and a feasible targeted exchange in at least 3 of 6 seeds at each demand level. For a CLOSE decision, require complete instrumentation in at least three independent traces per demand level. If coverage is lower, report insufficient coverage. These thresholds are fixed before the new outcome runs.

The following interval is the span from the callback through the earlier of the next scheduled callback or 60 seconds. Report whether the same directed function/host path carries cross-host traffic there. This is a persistence diagnostic and is never a decision input. The first callback is reported separately from later callbacks.

## Integrity and parity

The observer must not change controller state. For each of the 12 cells, compare native F7 with instrumented F7 from the same seed, demand, initial layout and service draws. Require identical arrivals, event hash, completed request IDs, full-run P99, cross-host MB and completion count. Fail the affected cell on any mismatch. Record observer and runner SHA-256 values before opening run outcomes.

## Reporting and decision

Report callback counts by trace and demand, qualifying paths, targeted feasible exchanges, each rejection reason, distinct-layout counts, past and following-interval MB/share, and F7 full-run cross-host MB, MB per completion, P99 and completion count. Zero handoffs are observed zeros. Missing records are missing data.

If the recurrence gate passes, register a separate matched replay study before applying any alternative. If it fails with the required coverage, close this later-callback timing variant. If required fields or parity fail, fix that named measurement problem. No training or formal evaluation is part of this registration.

## Evidence base

[[host1-routing-aware-locality-corrected-results]] and `output/data-analysis/host1-corrected-bank-audit.md`.


## Measurement status

The seeds 468–473 batch ran and passed native-versus-observer simulation parity, but its handoff opportunity counts are invalid. The observer could consume transfer metadata at unrelated event-scheduling calls and recorded scheduling time rather than actual state delivery. Those outcomes are archived under results/host-network/host1-video-later-capture/, marked invalid, and are excluded from inference. The fresh corrected study is preregistered in [[host1-video-later-relayout-capture-v2]]; seeds 468–473 are not reused.
