---
title: "Route-aware validation of F7 shuffle-demand forecasts"
type: synthesis
created: 2026-12-06
updated: 2026-12-06
status: review
author: llm
---

# Route-aware validation of F7 shuffle-demand forecasts

## Research question and scope

On fresh MapReduce development traces, can a past-only signal predict whether an unfinished task will reach the node F7 will actually select, and whether it will arrive before the next nominal re-layout? The prior signal counted demand at a stored plan node. The destination audit found that F7's late-binding rule redirected 121 of 271 distinct donor-task forecasts before execution. This registration therefore evaluates the predicted post-late-bind destination.

The study is observational. F7 keeps its existing router, sizing, lifecycle, request mover, and scheduled re-layout. The conversion hook is forced to **keep**. No conversion action, transformer training, or formal evaluation is part of this protocol. The previously consumed seeds 2400–2403 remain descriptive and are not used to tune this rule or its thresholds. Held-out seeds 7–10 remain closed.

## Workload and setup

Use four fresh, metadata-reserved MapReduce trace windows, disjoint from all existing result and reservation metadata. Use the same registered setup as the prior shuffle-warning study: F7, HOST-1, CAP-W2, 10 logical nodes, Azure 2019 arrivals, nominal rho 0.5 uncapped, 60 s warm-up, 900 s measurement, and 600 s maximum drain. Trace windows span 16 minutes; windows in the same trace row must be at least 60 minutes apart.

## Revised route-aware signal

At each eligible local conversion-hook opportunity, capture the exact task destination state inside the same callback that creates the forecast. For every sampled task record its sample ID and ordinal, candidate node, current plan node, assigned node if present, effective current route (`assigned` when present, otherwise `plan`), pending-input count, function, parent task, parent source node, and task state. Require the forecast row's candidate to equal that effective current route when the forecast is formed. A mismatch is a measurement failure and stops the cell.

For a task with one input remaining and one currently running parent, distinguish the routing path configured in F7:

- **Single-parent task:** generate a side-effect-free preview of F7's native late-binding decision using only the state visible at the sample time: eligible replicas and storage feasibility, current queue lengths, `_late_idle`, nominal service time, parent source node, HOST-1 transfer time, and sibling order with the same sent-task offsets and tie-breaking as F7. Simulate sibling plan/storage updates on local copies so sibling order is exact; do not call or mutate the live router. Save the predicted destination and per-node score components.
- **Multi-parent task:** F7's `join_bind` option is disabled. It therefore keeps the plan made at request arrival; do not preview the optional `_bind_join` algorithm. Record that fixed plan as the current predicted destination. Any later change must be evidenced by an actual scheduled re-layout, request move, or no-replica reroute.

At the capture callback, record the plan node, assigned node (if any), effective route (assigned node when present, otherwise plan), and callback candidate. Require the effective route to equal the callback candidate. For each forecastable task, retain both the currently routed destination and the path-specific preview. Tasks whose parent has not started, or whose remaining input is not represented by one uniquely running parent, are counted separately as not forecastable.

Count recipient and donor demand at the path-specific predicted destination. Add a past-only estimate of the missing parent's residual duration and transfer time to that destination. Predict arrival before the **nominal** next re-layout only when this estimate fits within the remaining interval. Actual late-bind decisions, actual scheduled callback times, task readiness, starts, and moves are outcomes only; they are never signal inputs.

For queued tasks that have already received their final route, capture their live `run.node`. If a scheduled re-layout removes capacity before start, record the replica counts and native no-replica reroute separately. Do not label a change in replica availability as a change in the task's route unless the task plan, reroute, move, or start node confirms it.

## Sampling and capture-consistency gate

Count all eligible opportunities. For each trace, retain the first eligible state in each measurement-window quartile × distinct-queued-workflow bucket (1, 2, or 3+), up to 12 states. Missing strata remain missing; do not substitute another state.

Every sampled forecast task must be stored with its exact callback-time plan/assignment fields and the same sample ID as its graph, queues, replica state, and service history. Before accepting a cell, require:

1. The task is active and not started; its function and pending-input state match the saved graph.
2. The effective route used by the signal equals the candidate node at the instant the forecast row is emitted.
3. For single-parent tasks, the later native F7 late-bind choice, if it occurs, is recorded with its old node, chosen node, time, parent/source node, and score inputs. For multi-parent tasks, record that join binding is disabled and follow the arrival-time plan. Scheduled re-layout, mover, and no-replica reroute events are recorded separately for both paths.
4. An observer-only F7 replay matches the native reference on arrivals, initial layout, keyed service draws, event hash, completion cohort, and all reported metrics. The four consumed traces may be used for this engineering parity check only; their outcomes stay outside the new accuracy analysis.

If any sampled row fails the same-callback consistency check, or any parity check fails, stop before analyzing accuracy or opening another trace. Freeze this protocol, reservation, and implementation hashes before the four new outcomes are run.

## Outcomes and decision rule

Report per trace and pooled counts of unique `(trace, sample ID, request, task, candidate node, role)` observations. Keep repeated appearances of the same task in separate sample states identifiable, and separately report unique tasks so they are not treated as independent requests.

Primary measure: top-1 agreement between the single-parent previewed destination and F7's actual native late-bind destination among forecastable tasks whose late-bind decision occurs before the next nominal re-layout. Report no-decision-before-horizon cases separately. Multi-parent fixed-plan cases are a separate route-lineage stratum; they do not count as late-bind decisions or toward the 30-decision gate.

Secondary measures: early-warning precision and recall for a task becoming ready at its actual selected node before the nominal next re-layout; median absolute ETA error for tasks that do so; and counts of cases in which scheduled re-layout, request moves, or no-replica rerouting alter the route or remove candidate capacity. Report recipient and donor tasks separately, with donor-function identity, queue bucket, quartile, and per-seed spread.

Advance to a separately preregistered action-value study only if (a) at least 30 unique forecastable late-bind decisions occur across at least three of four traces, (b) pooled destination top-1 agreement is at least 70%, and (c) for both recipient and donor early-warning targets, precision is at least 70%, recall at least 50%, and median absolute ETA error at most 0.25 s. A target with no positive and negative predictions is reported as non-discriminating and cannot pass. These thresholds evaluate prediction, not P99 or conversion benefit. Otherwise stop and report the failed condition; do not tune on these traces.

Stop a trace at 45 minutes, or immediately on a capture-consistency failure, invariant failure, parity failure, or incomplete request cohort. Keep any partial output and report it as incomplete; do not replace the trace.

## Metadata-only reservation

Select four valid MapReduce trace windows beginning at seed 2404 by scanning only seed, trace-row, trace-offset, and reservation identifiers in existing results and manifests. Do not read outcome metrics during selection. Exclude all used or reserved seeds/windows, the previously consumed 2400–2403 windows, windows within the 60-minute same-row gap, and held-out seeds 7–10. Record the scan counts, exclusions, selected metadata, and reservation hash in the ignored result directory. The exact metadata reservation is appended here before any new outcomes are opened.

The metadata-only scan examined 18,708 result/manifest files (51 reservation or manifest files), read 1,138,933,625 identifier bytes, and found no Azure result lacking trace-row/offset metadata. It skipped one candidate for the same-row gap and selected these four windows. No outcome metrics were read for selection.

### Pre-outcome amendment (2026-12-06)

The capture audit showed that the initial wording did not distinguish F7's active single-parent late-binding path from its multi-parent behavior. The registered F7 configuration has `late_bind=True` and `join_bind=False`; therefore joins retain their arrival-time plan. The route-path definitions above replace any implication that F7 invokes `_bind_join`. Seeds, windows, sampling strata, forecast method, thresholds, and stop rules are unchanged. This amendment was recorded before any reserved outcome was opened.

| Seed | Trace row | Offset (min) | Span (min) |
|---:|---:|---:|---:|
| 2405 | 154 | 10046 | 16 |
| 2406 | 93 | 1125 | 16 |
| 2407 | 93 | 8207 | 16 |
| 2408 | 73 | 10521 | 16 |

The reservation is stored at `results/host-network/f7-shuffle-route-aware-v1/trace-reservation.json` (git-ignored). Freeze the final implementation and registration hashes before opening any of these four outcome traces.

## Evidence base

- Prior observer-only signal study: [[f7-shuffle-convergence-early-warning]] and [[f7-shuffle-convergence-early-warning-results]].
- Destination-lineage audit on consumed traces: [[f7-shuffle-destination-audit]].

## What stays open

Whether a side-effect-free preview of F7's late-binding rule is accurate enough to identify near-term shuffle demand at the selected destination. Any claim that a route-aware conversion improves workflow P99 requires a later, separately preregistered matched action study.
