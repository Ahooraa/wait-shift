---
title: "F7 Replica Conversion Replication and Counterfactual Replays"
type: synthesis
created: 2026-12-02
updated: 2026-12-02
status: review
author: llm
---

# F7 replica conversion replication and counterfactual replays

## Evidence base

An earlier 12-trace development study found a 10.44% mean paired workflow-P99 reduction for gated node-local conversion, with at least 1% reduction on 9 traces; that result is documented in [[f7-node-join-bottleneck-gate-results]]. The fresh registered replication reported below is less consistent and does not pass its full-run gate. Its one-conversion replays found little repeatable P99-and-tail headroom in the sampled states, and the sample did not capture any gate-selected conversion. The earlier result therefore remains descriptive rather than a basis for transformer training.

## Preregistration — replication and one-conversion replays

**Registered 2 December 2026, before fresh reservations and outcome runs.** Primary objective is arrival-to-completion workflow P99 in seconds. Cross-physical-host MB per completed workflow is diagnostic. This is a training-only development study of MapReduce under HOST-1. Formal evaluation and held-out seeds 7–10 remain closed.

### Question and hypothesis

Can observed workflow progress and feasible local replica choices identify when an idle donor should be converted to a shuffle replica, producing lower workflow tail latency after accounting for requests that need the donor? The hypothesis is that when upstream or donor work is close to becoming ready, a local conversion that relieves shuffle can delay other critical workflow stages. A model should learn the relative effects across complete requests rather than optimize one task function in isolation.

### Traces, fixed rules, and sampling

Reserve 12 fresh training development traces and 12 disjoint development validation traces using seed and Azure trace-window metadata only. Exclude all previously used or reserved identifiers, seeds 7–10, formal evaluation identifiers, and same-row windows with start times within 60 minutes of a selected or previously recorded window. Use the existing exact 16-bin selector and assert the resulting row and offset before every run. Record the reservation, source hashes and preflight checks before outcome runs. Validation outcomes remain closed until the training-derived threshold and all selection rules are frozen. If metadata cannot establish disjointness, stop and resolve it before running.

Replicate three frozen arms on training traces: F7, node-join conversion, and bottleneck-gated node-join. Use the original 10 logical nodes, rounded CAP-W2, HOST-1, Azure F1, nominal rho 0.5 uncapped, 60-second warm-up, 900-second measurement and at most 600 seconds of drain. Preserve each arm's sizing, router, lifecycle, request moves, scheduled re-layout and other settings. Use the registered 45-minute per-cell limit. Report every failure and incomplete cell. No failed cell is silently replaced.

Record an opportunity on the gated arm at the point where a queued join reaches the existing node-join decision and its eligibility checks have passed, immediately before the gate suppresses or passes the original candidate evaluation. Run both frozen rule scorers as read-only shadows on this same simulator state, including identical feasibility and cooldown restrictions. A disagreement means their proposed actions, including keep, differ. Feasible conversion actions are the existing eligible idle donor functions at that node, one deterministic instance per donor function, plus keep. Record all observable graph, node, host, queue, incoming-work, replica, cold-start and cooldown inputs, both shadow choices, the eligible set, and a stable state identifier. Do not expose future arrivals, future service draws or scheduled completion events to a scorer.

Before inspecting replay outcomes, select at most eight distinct opportunity states per trace across four equal 225-second measurement-window bins. Select the earliest disagreement and earliest agreement in each bin, ordered by simulator time and a deterministic request/task/node tie-break. If a category has no state in a bin, leave that slot empty. Record all eligible opportunity counts and both categories in each bin, including bins with no selected state. Report fraction of opportunities and fraction of time bins by category and whether any sample or eligible action is missing. This intentional stratified sample is not a representative estimate without weighting: report category-specific effects and, where estimable, an opportunity-frequency-weighted summary within each trace. Traces are the independent units.

### Replays and matching

Replay every selected state from its captured prefix, including all random-generator and controller state, or by deterministic reconstruction. From that identical prefix, run the native gated action as a parity control and separately force keep and each feasible donor conversion once. After the single decision, use the same frozen gated continuation for all branches, with the original router, mover, lifecycle and scheduled re-layout active. A no-op control must match the capture's complete event hash, arrival and keyed service-draw hashes and summary metrics. All branches must match the state prefix, scenario, arrivals, initial layout and keyed task-duration draws. Validate one forced action and its feasibility, preserve local weighted capacity and other invariants, and report any failure or timeout without substitution. Verify equal completed request ID sets. Missing, unfinished or mismatched branches are invalid and excluded from effect estimates, with reasons and denominators reported.

Define the common cohort as all requests whose scheduled arrival falls in the measurement window, paired by request ID and drained until completion within the registered limit. For each request retain arrival, completion, workflow makespan, task function, task queue wait, execution, transfer, start and completion times, and pre-start moves. Record which requests and tasks changed completion and any subsequent conversions or re-layouts. Quantify effects separately for shuffle and each other function, in particular the donor, with per-function task counts and paired task queue and completion differences. Report the promoted waiting request, requests with donor-function tasks, all other requests, all affected requests and the full cohort. Groups can overlap and must not be added together. Report request-level wins, ties and losses, total seconds gained and lost, the largest loss, and paired full-cohort workflow P99 and mean per branch. Compare changes to the common no-op branch and to the native gated action; distinguish immediate task effects from full-run workflow effects.

### Outcome target and analysis

After the 12 training replication traces finish, derive a single threshold T from the pooled 95th percentile of F7 arrival-to-completion makespans in their measurement cohorts. Freeze T in a hash-recorded manifest before any branch outcomes are used for scoring. For action a and its same-state keep branch, define the label in seconds as `sum_r max(0, M_keep(r)-T) - sum_r max(0, M_a(r)-T)`, using exactly the same completed request IDs r. Positive means the candidate reduces total threshold-exceeding time. Include keep with target zero. The same threshold applies to all training and validation replays. Use outcome data solely as labels, not as decision-time features.

Report per trace the fraction of sampled states with at least one feasible conversion and with at least one tested action that improves the label, and report the label and full-cohort P99 effect of each frozen rule's selected action against keep. Report gain and loss distributions separately and the number of tested states and action branches. A material local opportunity has a reduction of at least 1% in full-cohort P99 against keep and a positive label. For a useful frequency-weighted result, compute the weighted mean label improvement of each selected rule against keep per trace; report the number of traces with positive mean and a paired trace-bootstrap 95% interval with 10,000 resamples and seed 20261204. Bootstrap traces, not requests or branches. Include the frequency and weighted result for each sampling category; do not infer missing strata.

Report per-trace absolute P99 and completion counts for F7, gated and ungated replication runs. The replication passes only if all 12 triplets match the reserved trace, arrival, initial-layout and keyed service draws and complete, the gated mean paired per-trace relative P99 reduction against F7 is at least 1% with a 10,000-resample paired trace-bootstrap 95% interval excluding zero, at least 8/12 traces improve by at least 1%, and at least 12 conversions occur across at least four traces. Use RNG seed 20261204. Also report gated versus ungated P99, absolute P50/mean, moves, function queue distributions, and cross-host MB/workflow.

### Decision and later learning

Advance to a separate preregistered scorer study only if replication passes, at least four training traces each contain two valid material opportunity states, and a fixed simple feature scorer selected using leave-one-training-trace-out predictions achieves positive frequency-weighted total tail-seconds savings in at least 8/12 traces with a paired trace-bootstrap lower bound above zero. Freeze the simple scorer's features, fitting procedure and thresholds before seeing validation outcomes. If coverage is insufficient, report the limitation and stop. If training conditions fail, stop this direction without fitting Graph–Set. This is a development gate, not formal evidence.

After a pass, fit a Graph–Set scorer on training replays only and freeze architecture, checkpoint and action rule before opening validation outcomes. Graph attention encodes unfinished workflow dependencies and host locality. Set attention scores all feasible donors and keep. Compare with the fixed simple scorer and each encoder ablation on the disjoint validation replays, then in full-run F7, ungated, gated, feature-scorer and Graph–Set comparisons under matching arrivals and service draws. Report absolute arrival-to-completion P99, trace-level paired effects, completion counts, donor and recipient task effects, moves, cold starts, decision overhead and cross-host MB/workflow. Each learned scorer owns its action choice among the feasible options; feasibility and lifecycle rules apply to every arm. Formal evaluation requires a separate protocol.

## Registered training results (2 December 2026)

All 36 replication cells completed and matched the reserved trace window, arrivals, initial layout and keyed task-duration draws. The gated rule reduced paired per-trace P99 by a mean 5.18% versus F7 (trace-bootstrap 95% CI 1.23% to 11.15%), but only 6 of 12 traces improved by at least 1%, below the preregistered 8-of-12 requirement. The full-run replication therefore fails its advancement gate despite a positive mean and interval.

The follow-up replay stage completed 94 sampled states and 191 feasible donor branches. All 379 native/keep/donor branch files and all 191 donor comparison records were produced; no branch failed its parity, completion or feasibility checks. Results are descriptive over the registered sampled states; branches from one state are paired alternatives, not independent samples.

- 90 of 94 states had at least one feasible donor. Only 2 of 94 states had any donor with a positive frozen threshold-excess-time label, and only 1 state had an action that both reduced full-cohort P99 by at least 1% and had a positive label.
- Across donor branches, 49 reduced P99, 106 tied, and 36 worsened it; 12 reduced P99 by at least 1%. The mean branch-level P99 reduction was -0.27% (slightly worse), with a median of 0%.
- The threshold-excess label was positive for 2 branches, negative for 3, and zero for 186. The only material joint case was seed 2210, stratum `1:disagreement`, donor function 1: P99 fell from 28.65 s to 27.71 s (3.29%) and the label was +1,815.6 workflow-seconds. This is one sampled state, not evidence of a repeatable policy gain.
- As diagnostics, mean makespan was lower in 152 branches and higher in 39; average action-minus-keep mean was +0.0013 s per workflow. Cross-host MB/workflow fell in 47 branches and rose in 140, with a negligible mean change of -0.0000068 MB/workflow.

### Mechanistic evidence from the matched full runs

The gated arm reduced function-2 (shuffle/join) queue-wait P99 and total request moves in all 12 traces. Across traces, workflow-P99 reduction correlated with shuffle-queue-P99 reduction (Pearson r=0.973; r=0.936 after excluding seed 2211) and with fewer moves (r=0.941; r=0.888 excluding seed 2211). These are descriptive associations over 12 paired traces, not a decomposition of causal effects.

In seed 2211, where workflow P99 fell from 2.159 s to 1.405 s, function-2 queue-wait P99 fell from 0.994 s to 0.313 s and function-2 tasks moved before start fell from 552 to 199; total moves fell from 582 to 246. Cross-host MB increased from 241.57 to 254.50 MB and total cold starts increased from 61 to 83, so lower cross-host traffic or fewer cold starts do not explain this gain. The contrasting seed 2202 had a modest function-2 queue-P99 reduction (0.849 s to 0.807 s) and fewer moves (397 to 367), yet workflow P99 worsened slightly (2.610 s to 2.633 s). Queue relief and move reduction therefore look like the leading pathway, but they are not sufficient to explain which traces gain at the workflow tail.

A post-hoc request-ID pairing compared the F7 slowest 1% in these two traces with the same requests under the gated arm. In seed 2211, all 349 selected requests finished earlier, by 1.249 s on average; their mean reduction in shuffle queue wait was 1.288 s. Their shuffle tasks first queued between 198.57 and 242.87 s, and 315/349 completed shuffle on logical nodes 1 or 7 under F7. The gated arm accepted a node-7 conversion at 197.04 s, before that interval; this timing is consistent with queue relief but does not establish that conversion as the cause. The 13 requests present at successful conversion decisions are not representative of the resulting downstream workload: their paired average changed by -0.037 s (gate slower), while other requests could benefit.

In seed 2202, all 290 F7 slowest requests arrived during 300–360 s; their paired mean workflow and shuffle queue changes were -0.0077 s and -0.0058 s, respectively (gate slower). The gated arm converted replicas at 305.51 s and 306.48 s; the next scheduled re-layout was at 312 s and the slow cohort's shuffle tasks first queued from 317.70 s. This ordering suggests checking whether the re-layout replaced or diminished the converted capacity before the tail cohort arrived, but the available F7 reference has no comparable layout snapshots, so persistence and causation are unverified. These trace comparisons use existing training results and are descriptive, with no change to the original protocol or thresholds.

### Sampling limitation and decision

The recorder retained the earliest state in each time-bin/category stratum. In these 94 representatives, the gated rule chose keep in all 94, although the full-run replication executed conversions. Thus these replays assess counterfactual donors at the selected states but do not evaluate the gate's actual accepted conversion decisions; the registered frequency-weighted selected-rule estimate and its bootstrap are not valid from this sample and are not reported. This also means the replay result cannot identify which actual conversions produced the full-run queue reductions or explain the remaining seed-to-seed variation.

**Decision: stop before transformer training.** The current replay sample has only one material joint opportunity and did not capture actual gate-fired states. Any follow-up must be separately preregistered on fresh training traces with explicit sampling of accepted conversions and matched keep controls. The reserved validation traces remain unopened.

## What stays open

- Whether a new preregistered sample of actual gate-fired conversions reveals repeatable P99 headroom.
- Whether a simple scorer can rank actions once actual conversion decisions are represented; transformer training remains gated on that result.
- Whether any Graph–Set advantage persists in full runs across workloads and loads.

## Reservation status (2 December 2026)

The metadata-only reservation script recorded 12 training windows with seeds 2200–2204 and 2206–2212, and 12 validation windows with seeds 2213–2224, in `results/host-network/f7-conversion-replays-v1/trace-reservation.json`. The simulator's exact 16-bin selector reproduced all 24 registered row and offset pairs. A full-file scan extracted numeric identifier fields and filename seed identifiers from 17,312 JSON, compressed JSON and line-oriented JSON files in local results directories, with no read failures or confirmed conflicts. Its conservative per-file window matching flagged eight possible conflicts; checking row and offset pairs within each metadata object found no actual conflict. Historical files missing seed or trace-window metadata cannot be checked by this procedure.

An initial freeze and launch followed a scan of JSON files alone. Once additional compressed and line-oriented archives were identified, the four active cells were interrupted before saving any outcome. Their statuses and freeze were archived. The extended audit then excluded this study's own output directory and found no confirmed conflict. The same seeds, policy, protocol and decision thresholds were retained for the new freeze and launch.

`testbed/diag/conversion_replay_checks.py` provides fail-closed checks for a captured decision's scenario, state and prefix hashes, keyed service draws, complete request-ID sets, invariants, parity event hash and forced-action count. Before the new training runs, the capture implementation reproduced the stored seed-2100 F7, node-join and gated event hashes and latency metrics. Forced keep and donor replays from a captured seed-2100 decision passed prefix, state, draw and completed-request checks. The capture records in-flight transfers without exposing their scheduled completion times, and writes compressed task, transfer and request logs. The copy of the frozen node-join policy differs only at the explicit capture/forced-action hook; the original policy remains frozen.

### Local raw-data cleanup (3 December 2026)

The 570 raw branch artifacts from the first replay sample were removed after the later audit showed that the sample did not include gate-accepted conversion states. The reported summaries remain here; the 36 full-run source captures, frozen protocol, reservation and the subsequent accepted-conversion replay outputs were retained. A local file-and-size manifest is kept at `results/host-network/f7-conversion-replays-v1/pruned-replay-manifest.json`.
