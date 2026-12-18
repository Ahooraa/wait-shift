---
title: "Paired-location replica-conversion replay"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# Paired-location replica-conversion replay

## Question and scope

Does converting idle donor capacity into the same pressured workflow stage at two distinct logical nodes reduce full-workflow arrival-to-completion P99, and does the pattern seen in ExCamera repeat in MapReduce? This is a training-only, same-state counterfactual study. It does not train a model or change F7 as a continuing controller.

## Frozen design

Use four fresh metadata-reserved Azure development traces per workload (ExCamera and MapReduce). Exclude every previously recorded or reserved seed/window, any same-row window within 60 minutes of a recorded one, and held-out seeds 7–10. Select and freeze trace identifiers using metadata only; do not read outcome metrics during selection. Do not create or open an evaluation manifest.

All runs use the same F7 configuration: 10 logical nodes, HOST-1 network, CAP-W2 rounded weights, nominal load 0.5 without a peak cap, 60 s warm-up, 900 s measurement window and 600 s maximum drain. F7 continues to control sizing, router, lifecycle, request moves and later scheduled re-layouts.

For each trace, scan F7 scheduled and between-re-layout decisions in chronological order over the measured run. Select the first state where two distinct nodes support a feasible local conversion into the same target function. At both nodes the target must have positive observable local pressure (queued tasks, incoming tasks or unfinished upstream tasks) and no idle target replica. Each donor must have an idle, unassigned replica, zero queued, incoming and unfinished-upstream work, and enough remaining global replicas to preserve one donor replica after both conversions. A location pair is eligible only when its combined layout satisfies weighted node capacity, nonnegative counts and per-function coverage.

The target is fixed from the prior evidence: ExCamera `encode` (function 0) to `rebase` (function 1); MapReduce targets `shuffle` (function 2), with the donor function at each node chosen by lowest observable donor pressure. Rank recipient locations by descending `(queued, incoming, unfinished-upstream)` and then ascending donor `(queued, incoming, unfinished-upstream, busy+cold)` pressure and node index. Choose the top two distinct feasible locations for the highest-ranked target/donor pattern. These are decision-time signals only.

At the selected state, compare exactly four branches: **keep F7**, **conversion A alone**, **conversion B alone**, and **A+B together**. Each conversion replaces one eligible idle donor replica with one target replica on that same node. Apply the paired branch as one combined layout. After the intervention F7 proceeds normally. If no eligible pair exists, retain the trace as a no-pair observation; do not select a later trace or state as a replacement.

## Matching and integrity checks

Require identical reservation row/offset, scenario, arrivals, initial layout, pre-action event prefix and full pre-action state signature. Require identical keyed task-duration draws, request-ID cohort, completed-request set and simulator invariants. The keep replay must reproduce the captured F7 event hash and per-request outcomes exactly. Each branch must reach the same captured state before exactly one registered layout intervention; infeasible or incomplete branches are failures and are not replaced. A parity pilot is allowed only on a reserved training trace and is excluded from outcome counts if it changes any frozen source or decision rule.

## Outcomes and decision rule

Primary outcome: full measured-cohort arrival-to-completion workflow P99 in absolute seconds, per trace. Report keep, A, B and A+B, paired absolute and percentage changes, completion counts and trace-level results separately for ExCamera and MapReduce. Also report mean/P50 makespan, moves, cross-host MB per completed workflow, pair incidence, selected function direction and feasibility exclusions as descriptive outcomes. Cross-host MB is diagnostic, not part of the optimization target.

Call the paired-location signal repeated in a workload only if A+B lowers P99 by at least 1% versus keep on at least two of four traces and its median paired P99 change is at most −1%. Call the two-location interaction supported only if A+B also beats the better single conversion by at least 1% on at least two traces. State clearly if either threshold is not met; do not pool workloads to hide a failure in one. This small development screen does not establish generalization or justify transformer training by itself.

Each full run has a 45-minute ceiling and a heartbeat. Preserve all raw captures and failed attempts. Run complete traces independently across available machines only after source, reservation, and parity checks. Keep prior studies and data unchanged.

## Evidence base

[[f7-replica-exchange-study-v2-corrected-results]] found a repeated single-conversion ExCamera pattern on one trace, but those conversions occurred at different states and were not applied together. [[f7-accepted-conversion-replays]] found a joint node-and-timing effect in one MapReduce trace at nodes 1 and 7, with a different trace showing that the same node group can regress. The present study asks whether a same-state, two-location conversion reproduces a P99 benefit on fresh traces.

## What stays open

Whether a feasible two-location pair occurs often enough, whether applying both is better than either alone, and whether the same outcome repeats across ExCamera and MapReduce remain open until the frozen replays complete.
