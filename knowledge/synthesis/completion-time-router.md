---
title: "Projected completion-time router with a Graph–Set learned correction"
type: synthesis
created: 2026-11-29
updated: 2026-11-29
status: draft
author: llm
tags: [task-routing, graph-transformer, set-transformer, preregistration, F7]
---

# Projected completion-time router with a Graph–Set learned correction

## Registered objective

Replace only F7's destination selection: roots are selected at request arrival and single-parent children at F7's existing late-binding event. F7 continues to determine sizing, initial and scheduled layouts, re-layout timing, the request mover, queue discipline, capacity/storage feasibility, and container lifecycle. The router must choose a feasible destination directly. It has no runtime call to F7's route scorer; F7's choices may appear only as offline teacher/action candidates during training.

The development sequence is (1) a deterministic completion-time router, (2) training-only outcome labels from same-state simulator branches, (3) a frozen Graph–Set score correction, and (4) one fresh-seed evaluation. The initial router comparison is a development study, not a confirmatory claim.

## Metadata-only seed reservation

A scan read only app, seed, trace row and offset from bounded prefixes of archived JSON results; reservation manifests were read for reserved seeds and trace windows; candidate Azure segments were generated from trace metadata. It scanned 1,209 archived result rows and 11 manifests. Four training seeds, 1307–1310, are paired across ML and MapReduce. A separate manifest reserves four evaluation seeds. The training code must not read that evaluation manifest; it is opened only after the checkpoint, feature transforms and decision rule are frozen. Same-row windows are separated from archived or reserved windows by at least 30 minutes. Conditions are nominal ρ=0.5 uncapped, 10 logical nodes, CAP-W2 rounded and HOST-1. Held-out seeds 7–10 and previously consumed seeds are excluded.

## Stage 1: deterministic projected-completion baseline

Run the F7 control and the completion-time router on each of the eight workload/seed cells: 16 paired comparison runs. Repeat each F7 control once as an integrity run, for 24 registered full simulations. Use matched arrivals, initial layouts and execution draws. The candidate set contains only nodes already holding the function and with enough input-state storage. For candidate node *k*:

1. Estimate input-ready time as current simulation time plus the modeled input transfer time.
2. Count current queued tasks and routed tasks with a tracked input-ready time no later than this candidate's input-ready time.
3. Use the simulator's list-scheduling service estimate over current idle, busy and cold replica availability and mean function execution time. Treat qualifying in-flight tasks as already ahead at the decision instant, then do not allow the predicted start to precede input readiness. This is a deliberately simple, conservative first model; predicted versus observed wait is reported so its bias is visible.
4. Add reservations for roots selected earlier in the same request before scoring the next root.

Choose the smallest projected completion time; ties go to lower transfer time, then lower node index. Add a reservation when a state-transfer or mover-enqueue event is scheduled. Update it when a newer route supersedes it, and remove it only when that exact event is consumed. Stale or cancelled events must not remain in the projected queue. If no root destination is feasible, return no plan and use the existing retry rule for this router. If no late-binding destination is feasible, retain the existing reservation and record the infeasible decision. Neither case calls F7's route scorer.

F7's non-router behavior remains fixed in both arms. The unmodified F7 repeat must match its event hash and registered headline metrics exactly. Each full run has a 30-minute wall limit. Stop and report the first mismatch, incomplete run or invariant failure; do not silently replace a seed.

Report mean/P50/P99 makespan, completion share, same-node/same-host/cross-host/relocated MB, mover and re-layout counts, decision mean/P95 time, predicted-versus-observed queue wait, and no-destination decisions.

### Queue-wait observer amendment

The first ML seed-1307 pilot completed before the read-only enqueue-to-start observer was attached. Preserve those three pilot outputs in a clearly marked archive, exclude them from pooled Stage 1 analysis, and repeat that cell's F7, F7 integrity repeat, and completion-router runs with the observer enabled. The observer records `sim.now - run.t_enq` at task start; for the completion router it also matches the latest saved prediction for that request/task. It adds no simulator events and does not change routing. This produces 27 physical executions (the 24 registered runs plus three observer-complete replacements); only the latter three outputs for ML seed 1307 enter the registered eight-cell analysis. Require the existing exact F7 repeat gate and equal event/arrival hashes against the pilot before accepting the observer measurements.

The first observer-complete replay exposed a hook-wiring omission: the generic wait observer ran, but the completion router's own prediction matcher did not receive task-start callbacks. Preserve that replay as a telemetry pilot, exclude its completion-router row from Stage 1, and rerun only that row after notifying both read-only observers. This adds one physical execution (28 total), leaves the route policy unchanged, and requires the same event/arrival/metric parity with the already-validated completion-router pilot. The analyzed Stage 1 set remains 24 rows: F7, its repeat, and the completion router for each of eight cells, with complete predicted/observed wait telemetry.

## Stage 1 results (2026-11-29)

All eight registered cells completed on the hub and isolated laptop copies. Every request completed; all eight F7 integrity repeats matched arrival and layout hashes, full metrics/resources, and adjustment counts. A separate edge-2 same-seed calibration also matched the hub exactly for F7, its repeat, the completion router, and matched predicted/observed waits. That extra calibration is excluded from the eight-cell analysis. The observer-free pilot and unmatched completion-router telemetry pilot are retained but excluded; the two F7 rows from the observer-complete pass are reused for the seed-1307 cell. There are 24 analyzed run rows.

The table reports the **mean of four seed-level run metrics**, not a percentile recomputed from pooled request records. Parentheses give the min–max across the four seeds. Paired deltas are the mean per-seed percentage change from F7.

| App | Router | Mean makespan, s | P50, s | P99, s | Paired Δ mean / P99 |
|---|---|---:|---:|---:|---:|
| ML | F7 | 0.970 (0.620–1.299) | 0.628 (0.613–0.647) | 3.877 (0.794–7.062) | — |
| ML | Completion-time | 0.977 (0.621–1.306) | 0.629 (0.614–0.648) | 3.917 (0.810–7.103) | +0.65% / +1.74% |
| MapReduce | F7 | 1.560 (1.048–2.117) | 1.049 (1.014–1.119) | 5.707 (1.800–9.269) | — |
| MapReduce | Completion-time | 1.575 (1.051–2.149) | 1.050 (1.015–1.124) | 5.781 (1.796–9.422) | +0.88% / +1.39% |

The deterministic router therefore did **not** beat F7 on these training cells. The average and P99 differences are small but consistently unfavorable on average across the four seeds. This is a development comparison, not a fresh-seed evaluation or confirmatory claim. There were zero no-destination decisions; every root and late-binding choice came from the router's own feasible-action score, with no runtime F7 route-scoring fallback.

The completion-time estimate was close to observed queue wait. Task-count-weighted mean predicted versus observed enqueue-to-start wait was 0.171 versus 0.159 s on ML (1,025,088 matched tasks), and 0.088 versus 0.076 s on MapReduce (1,146,393 matched tasks): about 12 ms of mean overprediction in each app. Weighted mean decision time was 0.112 ms for roots and 0.117 ms for late binding on ML, and 0.102/0.109 ms on MapReduce.

| App | Router | Same-node MB | Same-host MB | Cross-host MB | Relocated MB | Total state MB |
|---|---|---:|---:|---:|---:|---:|
| ML | F7 | 0 | 92,059 | 44,859 | 168 | 136,918 |
| ML | Completion-time | 0 | 86,403 | 37,460 | 121 | 123,864 |
| MapReduce | F7 | 0 | 587 | 383 | 3.48 | 970 |
| MapReduce | Completion-time | 0 | 621 | 279 | 3.47 | 901 |

Traffic values are run means over four seeds. Same-node MB is zero by the HOST-1 accounting: a dependency placed within one logical node incurs no network transfer event. The router reduced cross-host state by about 16% on ML and 27% on MapReduce, and reduced total state by about 10% and 7%, respectively, without a corresponding latency gain. This indicates that the current score's transfer reduction alone is not enough; the next training labels should preserve the queue, mover, and re-layout outcomes that determine end-to-end completion.

The measurement-only replays were excluded from the analysis rows. The first observer-free pilot contributed three extra simulations; the observer-matcher correction contributed one extra completion-router simulation; and the separate remote parity calibration contributed three. Thus 31 physical simulations were executed in total, while only the registered 24 rows enter the result tables. The run files, exact code snapshot hash manifest, and laptop worker logs are local under `results/host-network/completion-time-router-v1/`.

## Stage 2: training-only exploration and outcome labels

This is a training-label study, not a fresh-seed evaluation. It uses only the already reserved seeds 1307–1310 and the Stage 1 cells. The evaluation reservation and its results are out of scope and must not be read by capture, selection, branch, or training code.

### State capture and outcome-blind selection

Replay the frozen completion-time router once for each of the eight training cells to capture decision states. The replay must reproduce that cell's Stage 1 arrival hash, initial-layout hash, event hash, headline metrics, and resource metrics exactly. The capture callback records only decision-time inputs: decision kind, request/task identifiers, arrival and decision times, function/source, the feasible node set and its completion-time features, the completion-time choice, and an offline F7 choice. Root F7 choices are obtained from the existing queue-aware root rule; late-binding choices use the exact F7 score and tie rule without mutating the simulation. Neither offline choice affects the capture trajectory.

Select at most one state in each of four strata per cell: root decisions and late-binding decisions, each split between the first measured half `[60, 510)` seconds and second half `[510, 960)` seconds. A state is eligible only when at least three destinations are feasible. Within each stratum, choose the state with the largest decision-time projected-completion range across feasible nodes; break ties by earlier decision time, then request ID and task ID. If a stratum has no eligible state, report it as empty; do not substitute a state based on observed outcomes. This yields at most 32 states.

For each state, freeze a deduplicated action panel of at most four destinations in this order: the completion-time router's choice; the offline F7 choice; the feasible minimum-transfer destination; and one deterministic pseudo-random feasible destination selected from the remaining nodes using a seed derived from `(app, run seed, kind, request, task)`. The panel must include at least one destination different from both the completion-time and F7 choices whenever such a node exists. If deduplication or eligibility leaves fewer actions, record the smaller panel without replacement. Save and checksum all selected states and action panels before running any alternative branch.

### Same-state branch protocol and label budget

The completion-time action's full-run outcome is the captured Stage 1 completion-time run. For each other unique action in the frozen panel, replay the full simulator from the same scenario, initial layout and random execution stream. At the target decision, force only the selected node; every earlier decision must match the captured trajectory, and every later root or late-binding decision uses the frozen completion-time router. Before applying the intervention, require an exact match on decision kind, request/task, decision time, prefix event digest, feasible-node list, and unforced completion-time choice. Any mismatch invalidates that branch; do not search for a nearby state or substitute another decision. F7's sizing, placement/re-layout, mover, queue discipline, and container lifecycle remain active in every branch.

The budget is at most three alternative branches per selected state (96 full simulations), plus the eight state-capture replays. Each branch has a 30-minute wall limit. A timeout, incomplete run, invariant failure, or replay mismatch is reported as missing; no replacement is allowed. Branches may be distributed across the four machines only after an exact source/input snapshot check. Candidate selection and manifests are frozen before any branch outcome is read.

For each alternative, store the full-run mean and P99 makespan, P50, completion share, same-node/same-host/cross-host/relocated/state MB, mover and re-layout counts, and branch integrity hashes. Training targets relative to the captured completion-time outcome for that same state are `log(mean_branch / mean_completion)` and `log(P99_branch / P99_completion)`; the baseline action has zero targets. A joint-win label is one only when both log deltas are negative. Train the Graph Transformer on workflow/function dependencies and the Set Transformer over the entire feasible candidate set, masking the loss to actions with branch labels. Use equal-weight Huber losses on the two log-delta targets and a joint-win binary cross-entropy term weighted 0.25. The frozen inference rule chooses the feasible action with the smallest mean of the predicted mean and P99 log deltas; ties use the deterministic completion-time score, transfer time, then node index. It always selects its own highest-ranked feasible action: there is no F7 runtime scorer or F7 fallback. All architecture, feature normalization, optimization settings and stopping rules must be fixed in the training script before training starts; no Stage 3 outcome may affect them.

### Feature and fitting freeze (2026-11-29, before training)

Each feasible destination receives eight candidate-set features, computed from the captured decision-time score row in this order: normalized node index; `log1p(queue_now)`; `log1p(inflight_before_input_ready)`; `log1p(projected_wait_s)`; `log1p(1000 × transfer_s)`; `log1p(input_ready_s − decision_time)`; `log1p(projected_finish_s − decision_time)`; and `log1p(service_finish_if_queued_now_s − decision_time)`. Clamp time differences below zero to zero before `log1p`. These features contain no realized future values. The graph input is the existing five per-function fields (mean execution, cold-start duration, CAP-W2 weight, in-degree and out-degree) with the function dependency/state-size adjacency; the graph encoder uses edge presence and direction, while HOST-1 transfer is represented in each candidate row. Candidate and function-feature column means and standard deviations are fitted over the training cells only and saved with the checkpoint; near-zero standard deviations are replaced with one.

Fit one width-16 Graph–Set model with its two graph-attention blocks, candidate-set attention and three outputs (mean log-delta, P99 log-delta, joint-win logit). Use the full set of 32 state groups, mask unlabelled candidates, average the two Huber losses equally (Huber beta 0.01), and add joint-win binary cross-entropy at weight 0.25. Use Adam (learning rate 0.001, weight decay 0.0001), fixed initialization seed 1307, 400 epochs, and no validation-based checkpoint selection or early stopping. The final epoch is the frozen checkpoint. This is a deliberately small development prototype; its fit on the training labels is descriptive, and the reserved-seed result is opened only once after freezing the model, transforms and routing rule.

### Stage 2 fit and training-seed smoke (2026-11-29)

The fixed 400-epoch fit used 32 registered training states and 68 labelled actions from seeds 1307–1310. Training-set diagnostics were RMSE 0.00511 for log mean ratio and 0.00476 for log P99 ratio, with 92.6% joint-win classification accuracy. These are resubstitution measures, not evidence of generalization.

A shortened full-simulator smoke used the first 75 seconds of ML seed 1307. It completed 1,998/1,998 requests; exercised root and late-binding routes, five scheduled adjustments, fourteen no-op adjustments and 427 request moves; and recorded no infeasible choices. The scorer made 6,306 decisions at 0.81 ms mean and 1.45 ms P95 inference time. This validates integration and invariants only; the truncated window is not a performance comparison.

### Stage 3 operational freeze (before opening evaluation metadata)

The evaluation runner verifies a freeze record hashing the checkpoint, training labels and transforms, route and F7 simulator code, scenario/network inputs, preregistration and runner. It opens the separate evaluation reservation only after all hashes match. The 24 registered runs are four reserved seeds × two applications × three arms (F7, deterministic completion-time, learned Graph–Set), with identical arrivals and initial layout within each cell. Each run has a 1,800-second wall-clock limit; timed-out or incomplete cells are reported as missing and are not replaced with new seeds. No outcome-based tuning or checkpoint changes are allowed after the reservation is opened.

## Stage 3: one-time fresh-seed evaluation

After freezing and checksumming the router, open the separate evaluation reservation. Compare F7, the deterministic completion-time router and the learned router on four reserved seeds across ML and MapReduce, with F7's non-router mechanisms identical. Report paired cell metrics and seed spread. The learned router must choose from feasible destinations at every routed decision and must not invoke F7's route scorer. Missing checkpoint, invalid model scores or no feasible action fail the run explicitly; they never trigger a silent F7 substitution. This four-seed result is a development evaluation, not a confirmatory claim.

### Stage 3 results (2026-11-29)

All eight paired cells completed on the four reserved seeds (1311, 1312, 1314, 1315): 24/24 arm runs, with every request completed. Each cell had matching arrival and initial-layout hashes across F7, deterministic completion-time and Graph–Set. The learned scorer made 2,320,287 calls, exactly matching its routed decisions; there were no infeasible destinations and no F7 route-score fallback. The checkpoint remained `8df487b0bc8e806ea60052dd97d52c90b7bfceb99ed1ebd6d6010e694b4e31d4`.

The table reports the mean of the four per-seed statistics, with the observed seed range in brackets. P99 is the mean of the four per-seed P99s, not a P99 recomputed from pooled request-level samples.

| App | Router | Mean makespan (s) | P50 (s) | P99 (s) | Cross-host MB | State MB |
|---|---|---:|---:|---:|---:|---:|
| ML | F7 | 0.862 [0.620, 1.282] | 0.626 [0.614, 0.642] | 3.250 [0.784, 8.800] | 48,523 | 133,564 |
| ML | Completion-time | 0.866 [0.620, 1.286] | 0.626 [0.614, 0.642] | 3.285 [0.785, 8.843] | 42,531 | 117,847 |
| ML | Graph–Set | 3.768 [3.079, 4.212] | 3.254 [2.604, 4.193] | 9.421 [7.751, 13.515] | 261,624 | 379,928 |
| MapReduce | F7 | 1.319 [1.060, 1.765] | 1.034 [1.022, 1.051] | 3.990 [1.790, 9.126] | 406 | 986 |
| MapReduce | Completion-time | 1.337 [1.062, 1.786] | 1.036 [1.023, 1.052] | 4.156 [1.796, 9.383] | 295 | 911 |
| MapReduce | Graph–Set | 4.900 [3.765, 5.547] | 3.379 [2.747, 4.972] | 13.931 [11.047, 19.243] | 1,389 | 1,796 |

Graph–Set was worse than F7 on mean and P99 in all eight cells. Ratios of the four-seed mean statistics are +337% mean / +190% P99 for ML and +272% / +249% for MapReduce. The deterministic completion-time router was close to F7 but slightly worse: +0.5% mean / +1.1% P99 for ML and +1.4% / +4.1% for MapReduce.

The degradation is not explained by inference cost: Graph–Set inference averaged 0.64 ms per decision, with the per-run P95 averaging 0.83 ms. The closed loop changed substantially, however. Graph–Set averaged about 233 non-no-op adjustment ticks per cell on each app, versus 48 for F7 on ML and 133 for F7 on MapReduce. Periodic mover actions can increment this counter even when the replica matrix stays unchanged. The [[router-mover-interaction]] diagnostic counts matrix changes separately. Its reported request-move count averaged 69,462 on ML and 61,965 on MapReduce, versus 207 and 869 under F7. Cross-host traffic and state moved also rose sharply. This is consistent with poor route choices feeding back into F7's re-layout and mover; this end-to-end study does not isolate the mover as the sole cause.

The model was fit to only 32 training states and 68 labelled actions, including five strict joint-win labels. Its 92.6% training accuracy was resubstitution accuracy and did not predict generalization. The result is consistent with overfitting or missing closed-loop context, but does not distinguish those explanations. It is a negative development result, not evidence that the Graph–Set router improves F7. The consumed evaluation seeds must not be used for tuning or retraining; another model requires a new training reservation and a fresh evaluation reservation.

The first distributed launch had a path-quoting error on three workers and produced no arm results there. After correcting the isolated worker paths, all registered cells completed. A redundant hub resume was stopped after the original cell had written its complete results. Only one result row per registered arm is analyzed. Local validation and seed-level CSVs are saved under `results/host-network/completion-time-router-v1/evaluation/`.

## Evidence base

### Training diagnostic results (29 November 2026)

All six seed-1307 runs completed. The mover-enabled Graph–Set replays reproduced the saved event hashes. Periodic moves were disabled in the off arms while re-layout and orphan reroutes remained active. Orphan reroutes caused one move for completion-time and 20 for Graph–Set on MapReduce.

| App | Mover | Router | Mean (s) | P99 (s) |
|---|---|---|---:|---:|
| ML | on | completion-time | 1.287 | 6.194 |
| ML | on | Graph–Set | 3.348 | 11.138 |
| ML | off | completion-time | 1.287 | 6.195 |
| ML | off | Graph–Set | 7.443 | 19.250 |
| MapReduce | on | completion-time | 2.149 | 9.422 |
| MapReduce | on | Graph–Set | 4.492 | 14.369 |
| MapReduce | off | completion-time | 8.064 | 31.918 |
| MapReduce | off | Graph–Set | 12.076 | 34.537 |

The learned penalty persists with periodic moves disabled. On ML the penalty increases from 2.061 to 6.156 s for mean and 4.944 to 13.054 s for P99. On MapReduce the mean penalty increases from 2.343 to 4.013 s while the P99 penalty decreases from 4.947 to 2.620 s. The mover improves both routers on MapReduce and improves Graph–Set on ML.

The first disagreement in each run is the first root decision with all candidate queues empty. For ML the predicted finish on completion-time node 7 was 0.375477232 s and on learned node 6 was 0.375477732 s. Corrections were +2.907 s and −4.770 s respectively. For MapReduce the corresponding nodes were 7 and 2, with predicted finishes 0.410833276 and 0.411216609 s and corrections +3.539 and −2.840 s. Both selected tasks started immediately and moved zero times. Their completion timestamps were not recorded. First disagreement alone cannot establish the aggregate slowdown's cause.

The full candidate scores and move logs are stored under results/host-network/completion-time-router-v2/training/diagnostic-1307/. These are descriptive training-trace findings.

- [[learned-placement-engine]] documents the proposal alignment, previous Graph–Set route results, consumed evaluations, and the corrected training-seed interval diagnosis.
- `testbed/diag/router_mover_interval_trace.py` and `testbed/diag/analyze_router_mover_interval_trace.py` contain the registered observer replay and descriptive analysis. All four ML/MapReduce × seeds 1303–1304 instrumented runs matched their references exactly.
- Metadata-only reservation manifests, per-seed and pooled Stage 3 summaries, validation records and all outcome data are local under `results/host-network/completion-time-router-v1/` and are ignored by Git.

## What stays open

- Whether the conservative in-flight queue estimate is calibrated enough, and whether another past-only completion predictor is better.
- How many states and candidate branches the training-only label stage can afford without making labels too sparse.
- Which training-only changes address the large closed-loop routing/re-layout feedback without tuning on the consumed Stage 3 seeds.
- Whether a future, independently reserved evaluation can establish performance across more workloads and loads; the current two-workload development result is not confirmatory.

### Training diagnostic registered 29 November 2026

For ML and MapReduce training seed 1307, replay the frozen bounded Graph–Set and completion-time routers with periodic moves disabled and scheduled re-layout active. Compare absolute mean and P99 penalties against their saved mover-enabled training runs. Trace the first disagreement in a mover-enabled Graph–Set replay, including each eligible node's predicted finish, learned correction and queue state, and follow the selected task through moves and execution. Verify mover-enabled replay event hashes against the saved runs and report incomplete or timed-out cells. The checkpoint and scoring rule are frozen, and reserved evaluation traces remain closed. This is a descriptive diagnostic of two training traces.

### Remaining-duration target repair registered

Train one new checkpoint on the same 99 actions using the reference task's remaining duration when converting outcome ratios to finish-time targets. Preserve architecture, features and training settings. Test the frozen checkpoint on the eight training cells with mover and scheduled re-layout active, against the saved old checkpoint and completion-time runs. Record by 60-second interval the count of routing choices whose predicted wait exceeds the completion-time winner by over 0.1 s, alongside maximum observed candidate queue. Report full-run mean, P99, completion and arrival/layout hash matches. Evaluation traces remain closed. This is a development comparison.

All eight cells completed with matched arrival and initial layout hashes. The new correction bound is 2.628 s, versus 7.948 s before. A 900 s clock shift preserved the correction in the targeted check. Averages of four per-seed statistics follow.

| Workload | Router | Mean (s) | P99 (s) |
|---|---|---:|---:|
| ML | completion-time | 0.977 | 3.917 |
| ML | old Graph–Set | 2.262 | 8.512 |
| ML | repaired Graph–Set | 1.793 | 6.208 |
| MapReduce | completion-time | 1.575 | 5.781 |
| MapReduce | old Graph–Set | 2.882 | 10.217 |
| MapReduce | repaired Graph–Set | 2.696 | 9.465 |

During measurement intervals where at least one decision observed a nonempty candidate queue, the repaired router selected a node with over 0.1 s greater predicted wait than the completion-time winner on 699,891 of 1,024,644 ML decisions and 654,503 of 1,144,737 MapReduce decisions. All 60 measurement intervals per workload met this permissive queue criterion. This compares predicted waits at the same decision states and does not establish the impact of individual choices. Results remain training-only and the reserved evaluation set was not opened.

### Repaired-router decision audit preregistered (2026-11-29)

Replay only ML and MapReduce training seed 1307 with the repaired checkpoint and the same F7-managed layout, scheduled re-layout, mover, lifecycle, arrivals and execution stream. Do not read evaluation manifests or evaluation outcomes. Require exact event-hash and headline-metric parity with the saved repaired-router runs before interpreting the trace.

At each root or late-binding decision, record every feasible node's projected finish, projected queue wait, transfer, learned correction, adjusted finish and queue/replica features. A decision is audit-eligible when Graph–Set selects a different node from the minimum projected-finish action and either (a) its projected finish is at least 0.1 s later or (b) its projected queue wait is at least 0.1 s longer. Select at most two eligible decisions per 60-second interval after the run, ranked by projected-finish penalty, then queue-wait penalty, then earlier decision time and stable request/task ID. This selection uses decision-time scores only, not realized outcomes.

For each selected task, record its final route decision before start, enqueue-to-start wait, execution duration, every request-mover/reroute relocation, task completion time, request completion time, and scheduled layout changes between decision and task completion. The audit is descriptive; it does not claim a single decision caused the request's end-to-end outcome. Keep the repaired checkpoint fixed. If parity fails, stop and diagnose instrumentation before using any trace. No training, tuning, or evaluation-seed access is part of this audit.

### Repaired-router decision audit results (2026-11-29)

The two seed-1307 replays completed all requests and exactly matched the saved event hashes, arrival/layout hashes, and headline metrics. They contained 186,342 eligible override decisions in ML and 198,127 in MapReduce. The registered sample retained the two largest decision-time overrides per 60-second interval: 34 task decisions per workload, including 32 at or after the 60-second measurement boundary. This is an intentionally high-risk sample, not a random sample of routing decisions.

In those samples, the learned choice's projected finish was later than the minimum projected-finish candidate by 2.81 s on average in ML (range 0.51–4.76 s) and 2.87 s in MapReduce (1.31–5.24 s). The chosen candidate had 46 more queued tasks on average in ML and 44 more in MapReduce. Its learned correction was within 5% of the ±2.628 s bound in 34/34 ML samples and 31/34 MapReduce samples, so opposite-signed corrections could shift the ranking by nearly twice that bound.

The F7 mover relocated the sampled task before it started in 27/34 cases in each workload; the task then started on a node other than the transformer's chosen node in those same 27 cases. The sampled tasks' observed enqueue-to-start wait averaged 0.61 s in ML and 0.74 s in MapReduce, with zero wait in 22/34 and 18/34 cases, respectively. No scheduled layout change occurred between a sampled decision and that task's completion; these tasks generally finished well before the next 60-second re-layout. Thus, the strongest overrides often sent work into a much longer predicted queue and the mover corrected the route shortly afterward. This is a descriptive association from a deliberately selected sample; it does not establish the overall causal contribution of those individual decisions.

Protocol deviation: request completion was captured only when the sampled task itself was the request's final task, so the audit supports task-level timing and move conclusions, not a complete request-level comparison. The repaired checkpoint remains unchanged. The evidence points to the whole-run-ratio-to-seconds target and unconstrained pairwise correction spread as the next issue; it does not point to Graph–Set inference latency.

### Direct joint-outcome ranking preregistered (2026-11-29)

Train a separate Graph–Set scorer from the same 48 training states and 99 same-state branch outcomes. For action *a* in state *s*, the scalar target is the already-recorded joint utility `U(s,a) = 0.5 × (log(mean_a / mean_ref) + log(P99_a / P99_ref))`; lower is better. Do not convert this ratio into an absolute timestamp or a seconds-valued correction. These branch outcomes include F7's scheduled re-layout, mover and lifecycle because they were generated with those components active.

Keep the 16-wide, two-layer workflow Graph Transformer, host-level aggregation, Set Transformer, candidate/function features, training-only normalization, initialization seed 1307, Adam settings, 400 epochs and final-epoch checkpoint rule. Replace only the scalar head's target/objective: Huber regression on `U` with delta 0.01 plus pairwise logistic ranking at weight 0.5 for labeled action pairs whose observed utility difference exceeds 0.001. A preliminary label audit found 20 such pairs among the 58 within-state labeled pairs; report this sparsity. The frozen runtime rule selects the feasible candidate with the lowest predicted `U`; exact score ties use projected finish, transfer, then node index. It never calls F7's route scorer and has no F7 fallback.

Compare this development checkpoint on the same eight training cells (ML/MapReduce × seeds 1307–1310) with the saved repaired Graph–Set, completion-time router and F7 rows. Require complete requests and matching arrival/layout hashes; report mean/P50/P99, per-cell differences, mover actions, state/cross-host traffic, decision overhead and training-label fit. Each cell has a 30-minute limit. This is a training-only target ablation; it cannot be presented as a fresh-seed or confirmatory result, and no evaluation outcomes are inputs.

### Direct joint-outcome ranker fit (2026-11-29)

Implementation follows the registered objective: the hierarchical Graph–Set encoder and 20 decision-state features are unchanged; only the output is a scalar prediction of the recorded joint log mean/P99 utility. The scorer ranks every feasible node directly by that prediction, with projected finish, transfer, then node index as deterministic ties. It has no F7-route fallback.

The fit used all 48 registered training states and 99 action outcomes from seeds 1307–1310. There were 20 informative within-state pairs among 58 total pairs at the registered 0.001 utility threshold. The final-epoch checkpoint reduced the training objective from 0.1026 to 0.00860; it selected the best labeled action in 34/48 training states when ranking only the labeled actions. This is an in-sample fit measure, not evidence of generalization. The frozen checkpoint SHA-256 is `cb46cea1d2c4926b93bb488cfe3a372f43d416fe942d0c07164f3138bf89be11`.

### Direct ranker matched comparison (2026-11-30)

All eight full-simulator training cells completed with zero unfinished requests and matching arrival and initial-layout hashes. Evaluation metadata and outcomes were not opened. Values below are arithmetic means of the four per-seed metrics for each workload, in seconds.

| Workload | Router | Mean | P50 | P99 |
|---|---|---:|---:|---:|
| MapReduce | Direct outcome Graph–Set | 3.585 | 2.918 | 10.591 |
| MapReduce | Repaired Graph–Set | 2.696 | 1.755 | 9.465 |
| MapReduce | Completion-time | 1.575 | 1.050 | 5.781 |
| MapReduce | F7 | 1.560 | 1.049 | 5.707 |
| ML | Direct outcome Graph–Set | 2.349 | 1.592 | 8.817 |
| ML | Repaired Graph–Set | 1.793 | 1.201 | 6.208 |
| ML | Completion-time | 0.977 | 0.629 | 3.917 |
| ML | F7 | 0.970 | 0.628 | 3.877 |

The direct outcome Graph–Set router lost to F7 on all four seeds in both workloads for mean, P50 and P99. Its average per-seed P99 penalty versus F7 was 4.884 s on MapReduce and 4.941 s on ML. Completion-time routing remained close to F7. These are development-trace comparisons, not fresh-seed evaluation. The next registered step is the paired MapReduce task-level route-opportunity diagnostic below.

### MapReduce task-level route opportunity diagnostic registered (2026-11-30)

Use only the frozen Stage 2 training selection and seeds 1307–1310. For each seed, take its already-selected early and late single-parent MapReduce decisions. At each decision, compare the saved completion-time destination with the one saved seeded-exploration destination. These two destinations are fixed by the existing outcome-blind selection file. Replay the same scenario and initial placement for both routes, with identical arrival and service draws, and keep F7's scheduled re-layout and request mover enabled. Force only the destination at the recorded decision. Do not access evaluation manifests or outcomes.

Record decision-time queue and transfer predictions, actual start and finish time of the target task, completion time of its workflow request measured from request arrival, and whether the mover relocated the target task before it started. Also record the full-run mean and P99 as context, not as a causal label for that single decision. Require the matched arrival/layout hashes, the expected decision prefix, exactly one forced choice, complete requests, and simulator invariants. Stop a branch after 30 minutes of wall time and report it as incomplete. Report how often the alternative finishes the target task and its request earlier, with paired seconds saved. This is a training-only diagnostic to estimate whether destination choice has measurable downstream opportunity. It does not train or tune a router.

### MapReduce task-level route opportunity results (2026-11-30)

All 12 training replays completed, yielding eight matched routing comparisons across seeds 1307–1310. The baseline task started immediately in every case. The mover relocated none of the eight target tasks before execution in either branch. In five comparisons the alternative had a positive predicted queue wait and delayed task completion by 0.068–0.463 s. In the other three, both candidates had zero predicted queue wait and the alternative delayed completion by less than 0.001 s.

For the affected workflow, the alternative was faster once (0.030 s), unchanged four times, and slower three times (0.039, 0.239 and 0.312 s). On seed 1309's early decision the task finished 0.068 s later while its workflow finished 0.030 s earlier. The downstream mechanism is unresolved. Each comparison tests one exploration node and one single-parent decision. The sample supplies no reference decision where the target waited to start. It therefore gives limited evidence about routing opportunities in congestion. The saved summary lists all eight comparisons and zero branch failures. The service's final console print raised an exception after saving that summary.

### Zero-head parity and targeted training replay registration (2026-11-30)

Use MapReduce training seeds 1307–1310 with the completion-time router, F7 sizing, scheduled re-layout, mover, HOST-1 and the existing arrival and execution streams. Run the hierarchical Graph–Set model with a zero final output layer on seed 1307. Require every routing choice, event hash, mean, P50, P99 and completion count to match its saved completion-time control. Report inference time separately. A failed parity check blocks learned-router comparisons.

On each of the four training seeds capture the first measured-window late-binding state with at least two destinations in each category: (1) the best predicted wait is at least 0.05 s, (2) the top two finishes differ by at most 0.05 s and their incoming counts or transfer times differ (transfer difference at least 0.000001 s), (3) the best predicted wait is at most 1e-9 s. Use different request IDs within each seed; categories may overlap and selection uses decision-time information alone. Count all measured late-binding decisions, decisions with multiple destinations and category membership. For each selected state, replay the baseline and the next two projected-finish candidates if available. Require event-prefix and candidate identity, matching control event hash, identical arrivals and initial layout, complete requests and invariants. Record task and workflow completion and pre-start moves. Stop any branch after 30 minutes and report failures. These development results determine whether further training is warranted. Reserved evaluation traces remain closed.

### Zero-head parity result (2026-11-30)

For MapReduce training seed 1307, the actual zero-output Graph–Set scorer was invoked 313,857 times. All choices matched completion-time routing, and event hash, mean, P50, P99, arrival count and completion count were identical. All requests completed. The first parity output omitted the recorded inference duration; decision overhead therefore remains unreported for this run. The scorer controls every choice and F7's placement and mover remain active.

### Targeted MapReduce replay results (2026-11-30)

All four selection scans matched their saved completion-time event hashes. Among 1,018,280 measured late-binding decisions, 125,879 (12.36%) had a best predicted wait of at least 0.05 s. The seed-level fractions were 20.97%, 9.27%, 15.22% and 3.93% for seeds 1307–1310 respectively. These are predicted waits, not observed waits. Categories overlap.

All 24 alternatives (two for each of twelve distinct states) completed with their matched controls. Neither the immediate-start nor the near-tie alternatives shortened their corresponding workflows. Among eight congested alternatives, four finished the task sooner. Two shortened the workflow by 0.076591 s; both came from the same seed-1308 state. Two alternatives made the workflow slower by 0.028672 and 0.297885 s; four tied the control. None of the selected alternative tasks moved before starting. One congested alternative shortened its workflow despite finishing the target task later, so the mechanism is not established by this trace. These examples demonstrate one workflow-win state among four selected congested states, rather than a population win rate. The two alternatives were the next nodes by predicted finish and do not exhaust eligible destinations.

The selection retains decision-time candidate estimates and paired task/workflow results. Full graph-and-set feature tensors were not captured in this pilot, so an additional state replay is required to construct a trainable dataset. The zero-head check omitted inference timing, as recorded above. No evaluation manifests were opened and no new model was trained.

### Replica-age residual study preregistered (2026-11-30)

**Question.** Does elapsed execution time improve the completion-time router's estimate of when a busy replica becomes available, and does that signal produce material workflow-latency savings in matched one-route counterfactuals?

**Scope and data split.** This is Stage 1 only, on MapReduce (`660.map-reduce`), registered training seeds 1307–1310, the existing HOST-1/CAP-W2 scenario, F7 sizing, scheduled re-layout, lifecycle and mover. Every route at the current root and single-parent late-binding points is observed. The measurement interval is 60–960 s. No held-out or evaluation manifest/result is read. No transformer is trained in this stage.

**Decision-state capture and outcome-blind sampling.** Count all eligible root/late-binding decisions and all decisions with at least two feasible destinations. For each, save the target function, complete workflow DAG and graph inputs, all feasible nodes and candidate tensors, candidate queue lengths and queued tasks, incoming-work reservations and ready times, transfer/input-ready estimates, current projected waits/finishes, and every target-function replica's state and elapsed busy time. Do not record scheduled future completion times as model inputs. Partition the measurement window into [60,285), [285,510), [510,735), and [735,960) seconds. A busy near-tie is a state with at least two feasible nodes, a top-two projected-finish gap at most 0.05 s, and a currently busy target-function replica on one of those two nodes. Select at most one per seed per time bin by the minimum SHA-256 of its stable state ID. Immediate-start controls have at least two feasible nodes and a best predicted wait no greater than 0.001 s; select at most one distinct control per seed in [60,510) and one in [510,960), again by a stable hash. This is at most six distinct states per seed (24 total), selected without reading any outcome. Report occurrence counts by time bin and decision kind, plus selected-state counts.

**Age estimator and fold rule.** For each sampled busy replica of function f with observed age a, use only completed in-window execution durations T for f from the other three registered seeds. Estimate remaining time as the mean of (T−a) among durations T>a. Shrink this conditional mean toward the existing scenario mean execution time μ_f with a fixed prior strength of five durations: (n·mean(T−a)+5·μ_f)/(n+5), where n is the number of eligible completed durations. With n=0, the estimate is μ_f. Use leave-one-seed-out folds, so no duration from the scored seed contributes. Replace only busy-replica availability estimates; retain the completion-time router's queue, incoming-work, transfer and mean-service calculations. Rank by projected finish, then transfer, then node index. This is a simple diagnostic estimator, not a transformer.

**Matched replay and fixed budget.** For each selected state, replay the completion-time control and up to two feasible alternatives ranked by the age estimator (excluding the control node). Force only that one node choice; let F7's mover and scheduled re-layout react normally afterward. All branches use the same arrivals, initial placement and common per-request/task service draws. Each branch has a 30-minute wall limit. Require the control to reproduce the registered event hash and full-run metrics; require every alternative to match the stored decision time, event prefix and feasible-node list, apply exactly one forced choice, complete all requests, and pass simulator invariants. Incomplete or failed branches remain reported and are not silently replaced.

**Outcomes and decision gate.** Report distinct states separately from alternative branches. For every state and branch, report target-task time from decision to start and finish, queue time from its last enqueue to start, pre-start moves, and request makespan from arrival. Report (1) the fraction of tested alternatives that help the workflow, (2) how often the age rule selects an alternative and its paired workflow outcome, and (3) mean and worst workflow-seconds lost on harmful selections. Include wins, losses and exact ties, per-seed paired workflow seconds, and condition occurrence rates. Define a material workflow saving as at least max(0.25 s, 5% of that state's control workflow makespan).

Advance to transformer training only if: (a) at least eight distinct busy-near-tie states have complete matched outcomes; (b) pooled pairwise concordance between age-predicted task-finish order and observed task-finish order is at least 0.60; and (c) the age-selected route's mean saving on busy-near-tie states is at least max(0.25 s, 5% of mean control makespan) on at least three of four seeds. Otherwise stop and state which gate failed. A failed hash, prefix, completion or invariant check is a measurement failure to fix before interpreting performance; do not open evaluation data.

### Replica-age residual study results (2026-11-30)

All four completion-time controls reproduced the stored event hashes, arrival hashes and initial-layout hashes, and completed every request. All 48 one-destination branches matched their recorded decision prefixes and candidate lists, applied exactly one forced choice, completed all requests and passed simulator invariants. The study remained training-only; no evaluation manifest or result was opened.

The eligible-decision condition occurred often in these runs: across 1,145,657 decisions with at least two feasible destinations, 998,564 (87.16%) met the busy-replica near-tie definition. The immediate-start condition occurred in 1,002,075 decisions (87.47%); these categories overlap. The outcome-blind sample contained 16 distinct busy-near-tie states and 8 immediate-start controls, with two alternative branches per state.

The leave-one-seed-out age scores achieved 0.917 pairwise concordance with observed target-task finish order across 72 comparisons, passing the registered ranking gate. Across the 48 tested alternatives, 9 shortened workflow makespan, 12 lengthened it, and 27 tied; none met the material-savings threshold. The largest observed gain was 0.0346 s and the largest loss was 0.0525 s.

The age rule selected a non-control destination in only 2 of 24 sampled states. On seed 1308, the target task started 0.414 s earlier, but its workflow finished 0.0525 s later. On seed 1309, the task started 0.109 s earlier and its workflow finished 0.0346 s earlier. Neither effect reached 0.25 s. The four seed-level busy-state means were 0.000, −0.0131, +0.0087 and 0.000 s, so zero of four seeds met the registered 0.25 s repeatability threshold.

**Decision: stop Stage 1 here.** The sample-size and ranking gates passed, but the repeatable workflow-savings gate failed. Replica age appears to improve task-finish ordering, yet the resulting route changes are rare and their workflow effects are small and inconsistent. Do not train the Graph–Set correction under this preregistration; keep Stage 2 and Stage 3 closed. A follow-up would need a different, separately registered source of actionable workflow-latency headroom, not more tuning of this age estimator on these consumed traces.

**Artifacts.** The capture, out-of-fold age scores, controls, alternatives, occurrence counts and report are stored under the ignored `results/host-network/completion-time-router-v2/training/replica-age-stage1/` directory. The driver is `testbed/diag/replica_age_router_stage1.py`.

### Critical-task bottleneck measurement preregistration (2026-11-30)

**Question and decision.** Locate where slow MapReduce and ML workflows lose time, then test whether a feasible alternative at an existing F7 route decision can reduce both task and workflow completion time while F7's scheduled re-layout and request mover remain active. This is a training-only diagnostic. It does not train a transformer. The registered outcome determines whether to build a simple feature scorer, investigate capacity/lifecycle, or stop routing-only work.

**Fresh data split and scenario.** Use only Azure 2019 development traces reserved from metadata for seeds 1400–1403, for ML (`690.ml`) and MapReduce (`660.map-reduce`): eight cells total. The metadata-only reservation scanned archived result prefixes for app, seed, trace row and offset, and existing reservation manifests for used seeds/windows; it read no outcome metrics and created no evaluation manifest. Use the recorded 16-minute trace segment, nominal load 0.5 uncapped, 10 logical nodes, CAP-W2 rounded, HOST-1, 60 s warm-up, measurement arrivals in [60,960) s, and at most 600 s drain. Run the frozen F7 controller, including its native sizing, scheduled re-layout, container lifecycle, queue discipline, root rule, late binding and mover. Use identical per-request/task service draws in all paired branches. Do not read or create a confirmatory evaluation reservation or result.

**Baseline trace and parity.** For each cell, run stock F7 and an observationally instrumented F7 from identical arrivals, initial layout and service draws. Require equality of arrival and initial-layout hashes, event hash, mean/P50/P99 makespan, arrival/completion/unfinished counts, move count and relocated MB. Any difference is a measurement failure; do not interpret that cell until fixed. Trace task input-ready times and input transfer durations, queue-entry and start times, execution durations, task completion, workflow arrival/finish, and every pre-start move with its transfer delay. Preserve each workflow DAG and the per-task root/late-binding decision, chosen node, feasible nodes, and decision-time queue/transfer estimates. Future event completion times may be used only to reconstruct outcomes, never as decision features.

**Critical-path accounting and sampling.** For every completed in-window workflow, reconstruct the realized workflow path by starting at its last-finishing task and following the parent input that became ready last; break ties by lower parent task ID. On this path, report initial state-transfer time, queue time accumulated between queue entry and start (including separate queue segments before any move), pre-start relocation transfer time, execution time, and any residual unclassified delay. Report component frequencies (positive means >0.01 s) and seconds for all workflows and separately for the slowest 1% by arrival-to-finish makespan in each cell; round the tail sample size up and break equal-makespan ties by lower request ID. A workflow is actionable for this routing diagnostic only if a root or F7 single-parent late-binding choice lies on its realized critical path and has at least two feasible destinations.

For each cell, select at most two distinct slow-tail workflows without looking at replay outcomes: first the eligible workflow/critical-path decision with the largest measured queue contribution, then a different eligible workflow/decision with the largest measured input-transfer plus pre-start relocation contribution. Ties use higher workflow makespan, then lower request ID and task ID. If the same decision wins both strata, use the next eligible distinct decision; if none exists, record the stratum as unavailable. This yields at most 16 distinct decision states.

**Matched destination counterfactuals.** At each selected state, record the exact feasible set and F7's native score components. Test up to two distinct alternatives, chosen before outcomes: (1) the feasible node with minimum input-transfer time, breaking ties by F7 queue-wait estimate then node ID; (2) the feasible node with minimum F7 queue-wait estimate, breaking ties by input-transfer time then node ID. Exclude the F7 destination and deduplicate alternatives. If neither yields a different feasible node, record no alternative for that state. Replay the whole simulator from the same initial layout with identical arrivals and service draws; force only that one root or late-binding destination. Keep all later F7 routing decisions and its mover, scheduled re-layout, lifecycle and queue discipline active. Require exact prefix digest, decision timestamp and feasible-set match before forcing; exactly one force; full request completion; and simulator invariants. Limit each branch to 30 minutes. Report failed or incomplete branches without replacement.

**Outcomes and preregistered decision.** For each state/alternative, report target-task start and finish relative to the decision, queue wait, input and pre-start move transfer, moves before start, and paired workflow makespan from arrival. Count separately: (a) how often a tested feasible alternative improves workflow completion, (b) how often the two fixed observable rules select an improving alternative, and (c) the seconds gained and lost, including ties. A material workflow improvement is at least max(0.25 s, 5% of that state's F7 workflow makespan). Also report the eligible-state rate among slow-tail workflows and the fraction of slow workflows with no alternative route decision on their realized critical path.

Advance to a separately preregistered simple feature scorer only if at least one fixed rule (minimum-transfer or minimum-F7-queue-wait) yields material workflow improvements on at least three of four seeds in either workload, with no seed-level mean workflow penalty exceeding 0.25 s over its selected states. If feasible alternatives produce material wins repeatedly but neither fixed rule identifies them, register a new feature-only diagnostic before collecting further outcomes. If no rule passes and material alternatives are rare, stop routing-only work and report the measured headroom limit. If critical delay is instead dominated by queueing with no idle eligible replica, report the capacity/lifecycle evidence and investigate that mechanism separately. All current evaluation/held-out data and future evaluation seeds remain closed.

**Reservation and code.** Fresh training-only metadata is in ignored `results/host-network/critical-task-bottleneck-v1/training-seed-reservation.json` (seeds 1400–1403; evaluation manifest absent). The driver is `testbed/diag/critical_task_bottleneck.py`; outputs are kept under the same ignored study directory.

### Critical-task bottleneck measurement results (2026-11-30)

All eight registered cells completed on training traces: ML and MapReduce, seeds 1400–1403. Stock and instrumented F7 matched exactly on event hash and registered metrics in every cell. All 15 alternative branches matched the saved decision prefix, forced exactly one route, completed all requests, and passed simulator invariants. No evaluation manifest or evaluation result was opened. Two invalid pilots were quarantined: one used the simulator's default extended drain and was stopped before interpreting outcomes; another failed to capture root decisions and was excluded after the observer was corrected.

The tables below give F7's per-cell absolute metrics and the mean critical-path components among that cell's slowest 1% of completed workflows. The unusually large tails in seed 1403 occurred in both workloads.

| App | Seed | F7 mean (s) | P50 (s) | P99 (s) | Tail queue (s) | Tail input transfer (s) | Tail pre-start move transfer (s) | Tail execution (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | 1400 | 0.626 | 0.617 | 0.843 | 0.214 | 0.026 | 0.000 | 0.658 |
| ML | 1401 | 0.620 | 0.613 | 0.786 | 0.082 | 0.013 | 0.000 | 0.728 |
| ML | 1402 | 0.620 | 0.613 | 0.781 | 0.064 | 0.013 | 0.000 | 0.736 |
| ML | 1403 | 2.309 | 0.642 | 16.548 | 16.335 | 0.014 | 0.000 | 0.612 |
| MapReduce | 1400 | 1.044 | 1.019 | 1.579 | 0.751 | 0.0004 | 0.000 | 0.982 |
| MapReduce | 1401 | 1.023 | 1.007 | 1.457 | 0.628 | 0.0003 | 0.000 | 0.989 |
| MapReduce | 1402 | 1.045 | 1.019 | 1.595 | 0.792 | 0.0003 | 0.000 | 0.984 |
| MapReduce | 1403 | 2.426 | 1.074 | 13.676 | 13.160 | 0.0006 | 0.000 | 0.923 |

All 2,934 sampled slow-tail ML workflows had two routeable critical-path task decisions each (5,868 tasks total). In MapReduce, 3,288 of 4,384 critical-path tasks (75%) had at least two feasible destinations; every workflow also had a routeable root decision. “Routeable” means multiple destinations passed feasibility; it does not mean an idle replica was available.

At the 16 outcome-blind selected states, 15 alternatives were replayed; two states had no distinct destination selected by the registered rules, and one state produced two different rule choices. Eleven alternatives improved workflow makespan, one tied, and three worsened it. None reached the registered material threshold. The best workflow gain was 0.1715 s in ML (13.4% of that workflow, but below the preregistered 0.25 s absolute floor); the best MapReduce gain was 0.1176 s. The worst loss was 0.0596 s. Task finish improved in 13/15 branches, showing that task-level gains often did not carry through to workflow completion.

| App | Branches | Workflow wins / ties / losses | Mean paired workflow saving (s) | Largest gain (s) | Largest loss (s) | Material branches |
|---|---:|---:|---:|---:|---:|---:|
| ML | 8 | 7 / 0 / 1 | 0.0822 | 0.1715 | 0.0194 | 0 |
| MapReduce | 7 | 4 / 1 / 2 | 0.0201 | 0.1176 | 0.0596 | 0 |

Per-seed mean paired savings across selected states were ML: +0.1318, +0.0645, +0.1389, −0.0063 s for seeds 1400–1403; MapReduce: +0.0200, −0.0577, 0.0000, +0.0529 s. No seed had a material branch, so neither workload met the registered three-of-four-seeds gate. The run is a diagnostic of selected alternatives, not an end-to-end comparison of a learned router.

**What the trace points to.** On the six selected non-burst ML states (seeds 1400–1402), F7's chosen node had one or two idle replicas and its recorded queue estimate was zero, but the critical task later waited 0.133–0.704 s after becoming input-ready. In all eight selected ML states, observed queue wait exceeded F7's decision-time estimate. This is consistent with the queue state becoming stale while the task's input is in flight or while concurrent decisions consume idle replicas; the current capture does not causally separate those two effects. In the four selected seed-1403 burst states (both workloads), no eligible node had an idle replica. Candidate wait estimates were already about 11–13 s and observed critical-task waits were about 11–14 s. The selected critical tasks had no pre-start moves, and critical-path move-transfer time was zero throughout. Thus the evidence points to two distinct issues: short-horizon queue projection in non-burst ML states, and system-wide capacity pressure during the seed-1403 burst. Transfer locality and the mover did not explain these sampled delays.

Several alternatives reduced the selected task's finish time—by as much as 0.6655 s in ML and 0.4431 s in MapReduce—but workflow savings were smaller (at most 0.1715 s and 0.1176 s). The rest of each workflow absorbed much of the task gain. This supports measuring workflow-level consequences, rather than training on task finish alone.

**Registered decision: stop routing-only scorer development at this stage.** Neither fixed rule found a material workflow gain on any seed. Do not train the Graph–Set router from these outcomes and do not open evaluation data. The next useful action is a separately preregistered, training-only capacity/queue-projection diagnostic: record work already committed to each node but not yet input-ready, and test whether projecting that work to input-ready time explains the ML estimate errors; characterize the seed-1403 all-nodes-busy periods separately. Reconsider routing only if that diagnostic demonstrates repeatable workflow-level headroom beyond the registered threshold.

**Artifacts and measurement note.** The training reservation, eight captures, 15 replay branches, invalid pilots, heartbeats, and final report are under the ignored `results/host-network/critical-task-bottleneck-v1/` directory. `report.json` records 8/8 cells, 15/15 branches, `training_only=true`, `evaluation_manifest_opened=false`, and the preregistered stop decision. The driver is `testbed/diag/critical_task_bottleneck.py`.
