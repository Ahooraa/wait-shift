---
title: "Cross-workflow F7 replica-action opportunity study"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: draft
author: llm
---

# Cross-workflow F7 replica-action opportunity study

## Research question

Across ML, MapReduce, Video and ExCamera, do feasible one-replica changes at scheduled re-layouts or between re-layouts produce repeatable reductions in arrival-to-completion workflow P99, and can observable demand and donor-pressure signals distinguish helpful actions from harmful ones?

## Registration

Use original F7 as the control, with HOST-1, CAP-W2 rounded, 10 logical nodes, Azure 2019 arrivals and uncapped nominal load 0.5. Reserve three fresh development traces per workflow by metadata only, avoiding all prior reservations and held-out seeds 7–10. Use a 60 s warm-up, 900 s measurement window and 600 s maximum drain. Formal evaluation traces stay closed.

Keep F7's router, scheduled re-layout, request mover, queue discipline and lifecycle fixed in all branches. Candidate actions are evaluated at two existing decision times: the scheduled re-layout and a between-re-layout mover tick. At a scheduled re-layout, the control accepts F7's proposed layout. Between re-layouts, the control keeps the current layout. The single-replica alternatives are add, remove, move within a function, and retain a replica F7 proposes removing. Retention uses spare weighted capacity when available, otherwise a feasible idle donor exchange. Record infeasible actions and the reason. Respect per-node CAP-W2 capacity and at least one cluster-wide replica per function.

For each F7 control trace, capture recent local demand, queued and incoming work, unfinished workflow stages, per-node replica counts and states, host locality, donor pressure, and time to the next scheduled re-layout. Sample the first feasible state before the measurement midpoint and the first at or after it at each decision time. Apply a fixed replay limit of two states per trace and two feasible alternatives per state, selected by action-type order add, remove, move, retain and then node/function index. No outcomes may affect sampling or candidate selection.

Each replay changes one action from the captured state and then lets F7 continue normally. Require identical pre-action event prefix, arrivals, initial layout and keyed service draws. Require the no-change replay to reproduce the F7 event hash and per-workflow outcomes. Follow the complete workflow cohort, including work affected at donor functions. Record arrival-to-completion P99 in absolute seconds, mean and P50, completed and unfinished counts, moves, cold starts, decision overhead, cross-host MB per completed workflow, per-workflow gains and losses, donor and recipient waits, and the largest individual workflow loss.

A material P99 effect is at least 1% of the matched control P99. Report opportunity counts, replayed states, wins, ties and harms separately for every workflow and decision time. Do not combine replays into an estimated policy gain. Do not train a model in this stage.

## Advancement rule

Advance to a frozen simple scorer only if material wins occur on at least two fresh traces in at least two workflows, and feasible alternatives are present in at least two traces per such workflow. The scorer uses only recent demand, unfinished upstream work, recipient capacity, donor pressure, transfer locality, cold-start cost and time to the next re-layout. Evaluate it on separately sampled fresh states. A Graph–Set model is considered only if the simple scorer leaves a measurable ranking gap across multiple workflows and its wrong choices have bounded observed P99 cost. Otherwise report the opportunity as workflow-specific or insufficient.

## Limits and stop rule

This is a development screen with three traces per workflow, not confirmatory evidence. A full simulator cell stops after 45 minutes. Preserve failed, incomplete, no-op and infeasible-action records. Freeze the trace reservation, protocol, implementation and source hashes before outcome runs.

## Runner implementation and parity gate

The runner is `testbed/diag/f7_replica_action_study.py`. It reconstructs the reserved Azure segment and checks its row and offset, then builds F7 with the registered HOST-1/CAP-W2 settings. At scheduled re-layouts, alternatives edit F7's proposed layout; between re-layouts, alternatives edit the current layout immediately before the normal mover tick. Captures include the event-prefix hash, counts, weighted capacities, host mapping, queue entries, incoming work, container states and busy elapsed time, unfinished workflow stages and DAGs, recent arrivals, donor pressure, and time to the next re-layout. A deterministic audit records attempted, feasible, blocked, and no-op candidates by action class. Only the first feasible state in each decision-time/measurement-half stratum is retained, with at most two unique resulting layouts in the registered action order; action classes that produce an identical layout are retained as equivalent labels rather than rerun.

Before the grid starts, a pilot on one reserved training trace must pass three checks: (1) instrumented F7 matches a plain F7 run in event hash, keyed service draws, absolute workflow outcomes, and request IDs; (2) a no-op replay at a sampled state reproduces that capture exactly; and (3) one feasible alternative starts from the same pre-action prefix and state signature, uses the same arrivals and keyed task-duration draws, respects capacity and function coverage, and completes the measured cohort with invariants intact. Failure blocks the experiment. Freeze the protocol and source hashes before this pilot. Report its parity outcome separately from the registered sample.

The runner stores captures and replays under `results/host-network/f7-replica-actions-v1/`. Each full run has a 45-minute limit and writes a 30-second heartbeat. It records observer wall time separately; the simulator's adjustment-time percentile on an instrumented capture includes that observer work and is therefore labeled accordingly, not treated as the controller's native decision cost.

## Evidence base

The earlier trigger-based fast scaler helped in an on-demand FROZEN-3 study, but adding it to F5 produced no practically meaningful P99 improvement and greatly increased cold starts. F6's early first re-layout was a separate timing change. The recent join cooldown-reset study had few opportunities outside MapReduce. These results motivate testing a shared replica-action interface across decision times and workflows, without assuming the previous gain transfers.

## What stays open

The evidence will determine whether one action interface has cross-workflow headroom, whether the timing of the change matters, and whether a simple observable scorer can rank the alternatives.

## Reservation status

Metadata-only selection scanned 17,728 archived JSON result and reservation records. It reserved seeds 2318–2320 for ML, 2321–2323 for MapReduce, 2324–2326 for Video, and 2327–2329 for ExCamera. Selected trace windows are separated from recorded same-row windows by at least 60 minutes. No result metrics were used for selection, and no evaluation manifest was created or opened. The reservation manifest is `results/host-network/f7-replica-actions-v1/trace-reservation.json`.
