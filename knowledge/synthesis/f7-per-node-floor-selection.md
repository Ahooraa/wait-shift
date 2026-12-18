---
title: "F7 per-function, per-node count-floor selection study"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# F7 per-function, per-node count-floor selection study

## Evidence base and scope

The frozen cumulative-release policy reduced provisioned capacity-seconds while staying within the registered 1.05× F7 P99 guard on 3/3 ML and 3/3 MapReduce traces in its first fresh replication. The larger budget passed on all 3 ML traces but violated the P99 guard on MapReduce seed 5003. Its saved callback logs do not include the decision-time workflow/DAG and host-locality information needed to tell whether a structural selector can improve on the existing ranking. See [[f7-cumulative-release-replication]], [[f7-cumulative-release-higher-budget]], and [[f7-cumulative-release-budget-attribution]].

One correction is essential to the hypothesis: the current policy already acts on a specific `(node, function)` pair. Its decision is global only in how it allocates the fixed release budget and ranks eligible pairs. It does **not** rank replicas by least-recently-claimed time. This study tests whether a fixed, observable DAG/locality ranking allocates that same action budget better than the existing global ranking.

This is a **count/sizing/lifecycle** study: lowering a per-node count floor changes the number of replicas F7 can retain temporarily. It is not a placement-only test and cannot by itself establish a Graph–Set improvement to the dissertation's placement contribution. Keep that scope distinction in any later claim.

## Preregistration

Registered and amended 9 Dec 2026 before any study outcome runs. The first metadata reservation (v1) was retired before outcomes because the shorter application scenarios would have regenerated a slightly different Azure offset than the 18-minute source window recorded for ExCamera. The replacement v2 reservation uses one fixed 18-minute source segment per seed; shorter workloads consume its first 16 minutes. The runner now passes that exact window explicitly. No transformer is trained in this study.

### Question and hypotheses

At a scheduled F7 re-layout, does ranking eligible one-replica `(node, function)` count-floor relaxations using active workflow structure and HOST-1 locality produce repeatable capacity savings under the same arrival-to-completion P99 guard? If it does, do same-state replays show that the frozen structural rule consistently misses better feasible choices?

The registered expectation is **not** that graph or set transformers must win. If the structural rule captures the available gain, retain the heuristic and do not train. If there is no repeatable feasible headroom, stop this direction. A later Graph–Set study is justified only by both a repeatable policy-level gain and a measured selection gap.

### Reserved traces and scenario

Six fresh Azure source windows are reserved and matched across ML, MapReduce, Video and ExCamera. Each workload therefore has six independent source-window replications; matching the same seed across workloads does not make cross-workload observations independent. Reservation used only seed/window metadata, not performance or outcome fields. The common 18-minute segment is fixed by row and offset; ML, MapReduce and Video use its first 16 minutes, while ExCamera uses all 18 minutes.

| Seed | Azure row | Offset (min) | Peak-to-mean |
|---:|---:|---:|---:|
| 5014 | 124 | 12,025 | 1.7420 |
| 5015 | 73 | 7,047 | 1.5533 |
| 5016 | 53 | 11,826 | 1.8861 |
| 5018 | 65 | 9,237 | 2.1663 |
| 5019 | 150 | 2,775 | 2.1652 |
| 5020 | 83 | 4,230 | 1.7853 |

The active manifest is `results/host-network/f7-per-node-floor-v2/trace-reservation.json`. The corrected metadata scan examined 19,094 result metadata files and 65 reservation manifests under the repository results and local testbed-results roots. It excluded all seeds present in filenames/metadata, all registered source windows, same-row windows beginning within 60 minutes of a used/reserved window, and held-out seeds 7–10. No outcomes were read. The initial v1 seeds 5007–5013 remain retired and may not be reused; the v2 seeds are the sole active development set and may not be replaced or tuned against.

Use the established HOST-1 profile (2 GB/s same-host, 120 MB/s cross-host), CAP-W2 rounded, 10 logical nodes, Azure arrivals, nominal ρ=0.5 with peak cap 300 tasks/s, the workload-specific warm-up (60 seconds for ML/MapReduce/Video; 180 seconds for ExCamera), 900-second measured window and 600-second drain maximum. Keep the arrivals, initial layout, network, keyed service draws, F7 router, request mover and scheduled re-layout unchanged across matched arms. Every run must use the exact reserved row/offset from the 18-minute manifest segment; the first 16 minutes are passed to 60-second-warm-up workloads.

### Action and fixed policy mechanics

At each scheduled F7 re-layout, first calculate F7's ordinary target. An eligible action is a one-unit relaxation of the temporary minimum retained count at one `(node, function)` pair, implemented as the existing hold mechanism: remove only an idle, unbound replica, cap that pair's target at one below its pre-action count for at most 180 simulated seconds, and let F7's lower target prevail. A hold ends at 180 seconds or at the existing observable queue/past-rate safety exit. No pair can be held twice concurrently. A hold cannot violate node capacity, global function coverage, or the registered minimum count reserve.

All release-policy arms use the same eligibility, 12 concurrent-hold budget, at most four new holds per callback, 180-second retention, pressure exits, count reserve, feasibility checks and tie-breaking. The **only** difference between them is how eligible `(node,function)` pairs are ranked:

1. **Global ranking (frozen comparator):** the existing cumulative-release rule: largest remaining global function-count slack, then higher CAP-W2 weight, then lower node and function index.
2. **Structural ranking (frozen heuristic):** rank lower estimated loss of support first, using only state available at that callback. For each eligible `(n,f)`, form this lexicographic risk tuple, ascending:
   - number of distinct active workflows with an unfinished task of function `f`;
   - number of those workflows with an `f` task ready or with a currently executing parent of an unfinished `f` task;
   - number of those workflows whose known parent-output host is the physical host of `n` and for which removing `(n,f)` would leave no other currently feasible `f` replica on that host;
   - estimated remaining busy/cold service-seconds of `f` on `n`, divided by `max(1, number of other feasible f replicas)`. For a busy replica, estimate `max(0, nominal_exec_time[f] − observed_elapsed_service)`; for a cold replica, use observed time until warm. Do not inspect its sampled duration or scheduled finish;
   - observed `f` route claims to `n` in the preceding 60 seconds;
   - then the global comparator's slack/weight/node/function tie-breaks.

The active-workflow features are derived from already-arrived requests and their known DAGs. For a running parent, its current replica host is used; for a completed parent, its recorded output host is used. Roots have no parent-locality credit. No future arrivals, service durations, scheduled future events, run-end tail membership, or post-decision measurements may enter the ranking. Freeze this exact rule and its implementation checksum before opening policy outcomes; do not tune weights or feature definitions on these six windows.

For the fourth structural-risk component, a busy replica's remaining work is estimated as `max(0, nominal_exec_time[f] − observed_elapsed_service)`; a cold replica uses its observed time until warm. These are decision-time estimates, not the sampled service duration or scheduled finish.

### Arms and full-run measures

Run all 72 matched arm-cells (four workloads × six source windows × three arms), each with these three arms:

- native F7;
- F7 plus the frozen global cumulative-release policy;
- F7 plus the frozen structural per-node selector.

The primary operational objective remains the registered capacity-efficiency measure: provisioned weighted CAP-W2 capacity-seconds per completed measured workflow. A trace passes the joint gate only if it saves at least **5%** versus matched F7 and arrival-to-completion workflow P99 is **≤1.05× F7**. Report absolute capacity-seconds, denominator/completions, mean, P50, P99, P99 ratio, unfinished workflows, cold starts, moves, same-host/cross-host MB per completion, holds, realized releases, expiries, safety exits and decision overhead per trace.

Report each workload separately. Repeatable per-node benefit requires the structural arm to pass the joint gate on at least **4 of 6** independent traces in that workload. To claim that the structural ranking itself adds value over the existing global ranking, it must save at least **1.0 percentage point** more capacity than the global arm on at least **4 of 6** traces in a workload, with both inside the F7 P99 guard. To claim broad cross-workload evidence, the structural arm's joint gate must pass in at least **three of the four** workloads. Do not pool workloads to hide a failure.

### Same-state candidate-selection gap

Full-run policy results alone cannot show whether the structural heuristic missed a better action. For each native-F7 trajectory, capture callback-time snapshots and all feasible `(node,function)` candidates before acting. Select at most one snapshot from each third of the measured window: the earliest callback with at least two feasible candidates in elapsed windows `[0,300)`, `[300,600)`, and `[600,900)` seconds. No later callback substitutes for an empty stratum.

For each sampled snapshot, compare these fixed bundles from the identical state: keep; the global comparator's up-to-four-action bundle; the structural heuristic's up-to-four-action bundle; and up to four feasible one-for-one exchanges that replace a structural-selected pair with the next unselected pair in structural rank order. Deduplicate identical bundles and report the candidate-bank coverage. This is a bounded diagnostic bank, not an exhaustive optimum. After the one callback under test, all branches use native F7 with its mover and re-layout active and with no further voluntary releases; later changes to or removal of the held capacity are recorded as outcomes.

The replay must preserve the identical pre-decision event prefix, arrivals, initial layout and keyed service draws. A keep branch must reproduce native F7's event hash and metrics. For every branch, join complete measured workflows by request ID and report whole-window capacity-seconds per completion, arrival-to-completion P99, individual workflow gains/losses, hold lifetime and later F7 changes. A branch is invalid if prefix hashes, arrivals, service-draw hashes, completion IDs or capacity invariants differ; report it without replacement.

A **structural selection gap** is present for a workload only if, in at least **3 of its 6 independent traces**, a bundle not selected by the structural heuristic in the fixed bank yields at least **1.0 percentage point** more capacity saving versus F7 than the structural bundle, while both branches satisfy the 1.05× P99 guard. Savings are `100 × (1 − capacity-seconds-per-completion / matched F7 capacity-seconds-per-completion)`. A trace counts at most once regardless of how many sampled callbacks or branches show a gap. This threshold is an exploratory development gate, not a confirmatory claim. Track whether a forced keep is followed by an equivalent release within the next 60-second callback; label such cases as timing changes, not evidence that the replica was unnecessary for the rest of the run.

### Parity, failure and stop rules

Before opening policy outcomes, implement and freeze the structural observer, full-run arms and replay capture. Verify native F7 against the saved HOST-1 result for any overlapping development cell; verify a zero-action structural arm is exactly native F7; verify a keep replay reproduces the captured prefix and full-run event hash; and assert node capacity, function coverage, hold budget and action feasibility after every callback. Any parity or invariant failure stops outcome collection until a named measurement fix is preregistered. Do not silently substitute traces or candidate states.

Stop a cell at two hours of wall time and report it incomplete. Fewer than six valid traces for a workload means its recurrence decision is **insufficient coverage**, not a pass or failure. No model is trained in this study, no formal-evaluation trace is opened, and consumed outcomes cannot be used to revise the heuristic or gates.

### Decision rule for any later transformer study

- **No repeatable per-node gain:** stop this action family; do not train.
- **Repeatable structural-policy gain, no structural selection gap:** report and retain the simple heuristic; do not train.
- **Repeatable policy gain plus a structural selection gap:** write a separate registration for a Graph–Set selector over the same feasible per-node action set. The hierarchical graph encoder may represent active DAG dependencies and producer-host locality; the set encoder may compare feasible `(node,function)` actions. The model must beat the frozen structural heuristic on newly reserved traces. No training or evaluation is authorized by this registration.

## Reservation status

Complete: six metadata-only 18-minute source windows reserved for each of the four workloads. The v1 reservation was superseded before outcomes; its seeds are excluded. The v2 reservation is active. No policy outcome has been launched or opened for this study; implementation parity runs use only already-consumed development seeds.

## Implementation and parity status

The observer, global/structural selectors, callback snapshot, bounded candidate bundles, and matched full-run replay runner are implemented in `testbed/diag/f7_per_node_floor.py`. Before outcome access, the consumed seed-1 parity gate passed for all four workloads against archived HOST-1 F7 event hashes. The MapReduce keep replay matched the complete native event hash and metrics; global release matched the existing cumulative-release rule; the structural selector repeated deterministically and realized all selected actions while preserving its limits. A structural non-keep replay then matched the captured event prefix and state signature, reserved-run arrivals, initial layout, complete request cohort, and keyed service draws; all four selected releases were feasible and realized. The source audit found no access to the registered future/outcome fields, and structural tie ordering was deterministic. The code also uses the current host of a running parent and nominal remaining service time, matching the registered feature definitions. All parity runs used previously consumed seed 1 only; no v2 outcome or transformer training was opened.

The implementation freeze is recorded separately in `results/host-network/f7-per-node-floor-v2/implementation-freeze.json`. Do not edit the registered rule or any frozen source after this checksum is created. If a correction is needed, stop before outcomes, amend the registration, and create a new freeze.

## What stays open

Whether this count-floor/lifecycle action is appropriate to the dissertation's placement contribution; whether structural selection improves on the frozen global ranking; whether any action-choice gap repeats across source traces; and whether a future Graph–Set policy adds value beyond the structural rule.
