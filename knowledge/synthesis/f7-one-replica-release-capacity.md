---
title: "F7 one-replica release capacity study"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# F7 one-replica release capacity study

## Evidence base

This registration follows the user-supplied staged study prompt of 9 Dec 2026. The primary saved-data screen uses the twelve completed HOST-1, CAP-W2, 10-logical-node F7 runs at nominal load 0.5 in `results/host-network/audit-hop-comparison/`: each of ML (`690.ml`), MapReduce (`660.map-reduce`), Video (`650.vid`), and ExCamera (`680.excamera`) has seeds 1–3. Each archive reports a 900-second accounting window and equal arrival and completion counts, with no unfinished workflow. An independent source trace is the replication unit within a workload. The seed-number pairing across workloads is not four independent repetitions of one workload. The saved Video later-callback capture at other loads is outside this primary matched screen and is not mixed into its estimates.

## Preregistration — before the Step 2A calculation

**Frozen on 9 Dec 2026 before calculating the capacity-saving ratios below.** This is an exploratory saved-data gate, not a new policy outcome or a confirmatory evaluation. No new arrivals, task service draws, or held-out seeds 7–10 will be opened for this gate.

### Action and mechanism

At an existing scheduled F7 re-layout, compare its proposed layout with a layout whose target count is one lower for one function on one logical node (record the physical host). The action applies only when F7 would retain an idle instance there, no pending removal or conversion makes the target ambiguous, the lower target retains at least one replica of every function cluster-wide, and the result obeys per-node CAP-W2 capacity. If multiple interchangeable idle instances exist, use the simulator's `remove_instance` order, never an identity chosen with future knowledge. Deduplicate identical resulting layouts. The comparison is **keep versus release**; no router, mover, sizing rule, arrival process, or unrelated lifecycle rule changes. Later F7 re-layouts may restore capacity and will be recorded if the study advances.

`Sim.apply_placement` removes surplus instances before adding targets. `remove_instance` removes an idle instance immediately when available; if no idle instance exists, removal may be delayed or cancel a pending conversion. Thus the intended action requires an idle instance and a realized one-count reduction. `Sim._res_step` integrates the CAP-W2 weight of all provisioned idle, busy, and cold replicas. A released idle replica stops accruing that weight at removal; any later replacement accrues capacity while cold and pays its modeled cold-start delay. This lifecycle claim will require a direct parity and accounting check before any intervention replay; the saved aggregate data alone do not prove an action occurred.

### Metric, success rule, and cohort

Primary numerator: provisioned weighted capacity-seconds during the 900-second measurement window, including idle, busy, and cold states. Primary metric: that numerator divided by the completed workflows whose arrivals are in that window. Save both values. A full closed-loop policy qualifies on a trace only if this per-completion value is at least 5% below its matched F7 value **and** arrival-to-completion workflow P99 is no more than 1.05 times F7's. It must have identical measured arrival IDs and identical completed request-ID sets, with all measured arrivals complete. A P99 violation is reported even when capacity is saved. These are modeled resource units, not an electricity bill or a financial cost.

### Coverage, recurrence, missing data, and stop rules

For this first screen, use all three archived traces per workload; do not select a favorable seed. Report the three per-trace ceilings and their mean separately by workload. A recurring opportunity would require the relevant frozen ceiling to reach 5% in at least two of the three independent traces of that workload. A missing, non-CAP-W2, non-HOST-1, mismatched-window, or incomplete trace is excluded with a reason; fewer than three usable traces yields **insufficient coverage**, not a negative result. Do not mix nominal load with effective load or pool different workloads.

Step 2A is first: for each trace calculate `max_function_weight * window_s / F7_provisioned_capacity_s`. This is a deliberately generous upper bound on **one replica absent at a time** along the recorded F7 trajectory. It does **not** bound a policy that accumulates several released replicas across intervals, changes future F7 decisions, or changes the denominator through completions. If 2A fails the 5% gate in all three traces for a workload, stop the one-absent-replica/one-interval interpretation there; do not spend compute on 2B, 2C, or replays for it. A cumulative release policy capable of carrying more than one count reduction is a distinct hypothesis requiring its own registration. If 2A is large enough, 2B must use actual eligible callbacks (including pre-window overlap), one best action per interval and the actual baseline provisioning lifetime clipped at the next callback; 2C must classify first claims and substitute capacity, marking unavailable identities or events unknown. The Step 2B ceiling must also recur in two of three traces at or above 5% before Step 3 can advance. No single high-saving seed can advance a workload alone.

If the saved archives lack callback, instance, or task histories needed for 2B/2C, report that gap rather than reconstructing them from future arrivals. If 2A passes, add the minimum observer and first verify native F7 event hash, completion IDs, P99, traffic and capacity integral before replaying actions. A parity or accounting mismatch is a **fix measurement failure** decision. Further steps require disjoint development trace reservations and their own frozen budgets and split; formal evaluation traces remain closed.

## Step 2A results

The saved-data calculation used `output/data-analysis/f7_one_replica_release_step2a.py`. Its per-trace values are in `output/data-analysis/f7-one-replica-release-capacity/step2a.csv`; the archive and implementation SHA-256 values are in `input-hashes.json` in that directory. The script rebuilt only the archived scenario parameters to recover the rounded CAP-W2 weights. It did not run a controller or open new outcome traces.

| Workload, nominal load | Independent traces | Mean F7 provisioned capacity-s | Mean provisioned weighted capacity | Largest replica weight | One-replica saving, % by seed | Mean % |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| ML, 0.5 | 3 | 132,477 | 147.197 | 1.05 | 0.717, 0.693, 0.732 | 0.714 |
| MapReduce, 0.5 | 3 | 135,373 | 150.415 | 1.00 | 0.663, 0.650, 0.681 | 0.665 |
| Video, 0.5 | 3 | 135,420 | 150.467 | 1.00 | 0.663, 0.650, 0.681 | 0.665 |
| ExCamera, 0.5 | 3 | 133,755 | 148.617 | 1.18 | 0.792, 0.778, 0.813 | 0.794 |

"Mean provisioned weighted capacity" is the time average of CAP-W2 weight units over the 900-second window, not a count of physical hosts or an observed monetary cost. For each trace, the generous direct-saving numerator is 900 seconds times the heaviest function's weight. The table averages the three per-trace percentages, rather than dividing rounded table averages. Absolute baseline capacity-seconds per completion and input hashes are retained in the CSV and manifest. All 12 archives passed the registered metadata and completion-count checks.

### Stage decision — stop the one-absent-replica version

The largest trace ceiling is 0.813%, far below the registered 5% target. The two-of-three recurrence gate fails in **all four workloads** (zero of three traces reach 5% in each). Therefore the one-replica-absent-at-a-time, one-interval mechanism stops at Step 2A. Step 2B callback eligibility, Step 2C first-claim histories, intervention replays, and model training were not run. No fresh trace was opened and no later-stage trace reservation was made.

This finding does **not** close the cumulative policy posed in the prompt. Releasing another replica at later callbacks while earlier reductions persist could create several simultaneous count reductions and potentially exceed the one-replica ceiling. Such a policy also changes future routing and re-layout decisions and could change P99. Testing it requires an explicitly registered multi-release action, release budget, retention rule, and matched full-run comparison. The present archives alone do not measure those effects.

## What stays open

Whether a persistent cumulative release policy could save material capacity, and whether any release preserves P99, cannot be settled by this one-replica screen.
