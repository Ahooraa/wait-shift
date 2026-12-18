---
title: "F7 Capacity-Headroom Diagnostic"
type: synthesis
created: 2026-11-30
updated: 2026-11-30
status: review
author: llm
---

# F7 capacity-headroom diagnostic

## Evidence base

The [[f7-queue-order-headroom]] study found that F7 dispatches among multiple waiting workflows often during Azure bursts, but completed-sibling progress rarely distinguishes those choices and the preregistered sibling-progress intervention did not produce repeatable net gains. Earlier critical-task traces found runnable queueing while no idle eligible replica was available in selected MapReduce burst states. This diagnostic therefore tests whether the more actionable gap is a mismatch between recent workload history, F7's replica counts/layouts, and near-future function demand.

The study is training-only. It does not train a model, use held-out seeds 7–10, or open any evaluation reservation.

## Preregistration — capacity headroom v1

**Registered:** 30 Nov 2026, before metadata seed reservation and before inspecting outcomes. **Status:** complete; the history-forecast path failed its preregistered advance gate.

### Question and hypotheses

At F7 scheduled re-layouts, does a simple trailing-history forecast predict next-interval function demand and capacity pressure better than F7's existing past-only forecast, and does replacing only that forecast input create feasible layouts that reduce queueing and workflow latency?

- **H1 (forecast):** the 60-second trailing-history forecast has lower next-interval function-work prediction error than F7's 30-second persistence forecast in at least three of four seeds for an application.
- **H2 (actionability):** in those same seeds, forecast error aligns with queued runnable work and lack of idle capacity for the affected functions, while another feasible allocation can redirect capacity without causing equal or larger pressure elsewhere.
- **H3 (outcome):** the simple-history variant improves paired full-run latency often enough to justify a transformer study.

This is a diagnostic of a simple history-based alternative, not a claim that the forecast is optimal.

### Scenario and systems

Use the same four reserved development seeds for `690.ml` and `660.map-reduce` (eight workload-seed pairs). For each pair, run two matched full simulations:

1. **F7 reference:** `frozen7`, including its current 30-second past-only persistence forecast, existing count sizing and affinity placement, 10-second first re-layout, 60-second scheduled interval, late binding, queue-aware root routing, request mover, lifecycle, and all other settings.
2. **History variant:** identical F7 controller and settings, replacing only the rate estimator supplied to the existing sizing and placement routines with the mean workflow arrival rate in the trailing 60 seconds. Convert workflow rates to per-function rates with the existing workflow graph; apply the same `sizing_counts`, CAP-W2 rounded weights, fixed cluster budget, feasibility rules, and placement routine as F7. It receives no future arrivals.

Use Azure 2019 trace-driven arrivals, nominal ρ=0.5 uncapped, 10 logical nodes, CAP-W2 rounded, HOST-1, 60-second warm-up, 900-second arrival window, and 600-second maximum drain. Keep the existing request router, mover, and lifecycle fixed in both runs. Use common random numbers for task service durations. Before interpreting outcomes, verify equal arrival, initial-layout, and service-draw hashes within each pair; all requests must complete for the primary paired latency analysis. Any failed parity or incomplete pair is reported and not silently replaced.

### Re-layout windows and observations

Observe every scheduled F7 decision in the measured arrival period with a full 60-second follow-up interval inside that period. The initial registration estimated these at 70, 130, ..., 850 seconds; see the pre-outcome timing amendment below for the actual simulator tick schedule. The future interval is used only for offline scoring and is never passed to either controller.

At each decision, save:

- F7's past-only workflow and function rates, requested replica counts, target node-by-function layout, and applied layout after its normal change limits;
- the corresponding values from the trailing-60-second variant;
- per-function queue length, runnable queued work, busy/idle replicas, incoming tasks, and weighted free capacity by node;
- over the next 60 seconds, realized task arrivals and work (arrival count times nominal function duration), queue-length change, queue task-seconds, runnable-wait seconds, and maximum queue length;
- layout change count, container-seconds, transferred state by same-node/same-host/cross-host category, and controller decision time.

Define a **capacity-pressure interval for function f** as one where at least one runnable task of f waits while no idle replica of f is available anywhere. Separately record whether some node has enough free weighted capacity to host an additional f replica, or whether moving an idle other-function replica could create that capacity without violating node capacity. This separates insufficient total capacity from a placement/packing opportunity. Report these as observables, not as proof that a different layout would improve end-to-end latency.

For forecasting, compare each method's predicted per-function task work in the next 60 seconds with realized work, using MAE and signed error, both per function and aggregated by seed. The burst label is descriptive only: within each seed, mark the top quartile of observed 60-second arrival counts as burst intervals after the run. It is not a controller input.

### Outcomes and analysis

Primary outcomes are paired per-request mean and P99 workflow makespan in absolute seconds, completion counts, and unfinished requests. Also report per-seed P50; queue task-seconds and runnable-wait; number and duration of capacity-pressure intervals; whether unused or relocatable capacity existed; requested versus realized counts/layouts; container-seconds; state traffic in all three HOST-1 categories; and sizing/placement decision time. Report the individual workload-seed pairs, not only pooled means.

For each application, report paired percentage and absolute latency changes for the history variant versus F7 across its four seeds, with the seed-level spread. Do not treat re-layout intervals or requests as independent experimental replicates. Include interval-level records descriptively to show whether forecast errors precede queue growth and whether any feasible capacity reallocation addresses it.

### Frozen advance/stop rule

Advance to designing a Graph–Set allocation policy only for an application if all of the following hold:

1. The history forecast reduces next-interval work MAE by at least 5% versus F7 in at least three of four seeds.
2. In those seeds, the forecast differences coincide with repeated capacity-pressure intervals, and the proposed counts/layouts remain feasible under the existing capacity rules.
3. The full-run history variant improves mean or P99 by at least 1% in at least three of four seeds, while neither of those two latency metrics regresses by more than 1% on average across the four paired seeds.

If the history variant does not meet the latency gate but F7 shows repeatable capacity pressure, do not train immediately: report the unmet condition and register a separate placement-headroom counterfactual before model work. If the history forecast does not improve prediction or pressure is mainly due to no spare capacity anywhere, stop this forecast/placement path. These rules are fixed before outcome runs.

If the study advances, the **hierarchical graph transformer** may encode workflow dependencies and predict which functions are approaching bottlenecks; the **set transformer** may rank feasible node-by-function replica allocations. The simple-history variant remains the required comparator. Formal evaluation seeds remain closed.

### Seed reservation and data boundary

Reserve four globally unused development seeds by scanning archived result prefixes and reservation/manifest files for metadata only. Select the corresponding 16-minute Azure development-trace windows deterministically; do not read result metrics, labels, or outcomes during selection. The reservation records trace row and offset and must be created after this protocol. Do not create or inspect an evaluation reservation. Held-out seeds 7–10 remain excluded.

### Stop rule

This registration does not authorize model training or formal evaluation. The run stage is a separate action after the metadata reservation and implementation review. Any failed pair or instrumentation/parity failure is reported as a measurement failure; do not tune the forecast, thresholds, or controller on these outcomes.

### Amendment 1 — actual re-layout tick times (30 Nov 2026, before valid outcome runs)

Code inspection showed that `Sim` invokes the adjuster every 4 seconds and `frozen7` sets its first re-layout threshold to 10 seconds. Therefore the first actual re-layout is at 12 seconds, followed by 60-second intervals. For the measured window, use the full-follow-up decision points 72, 132, ..., 852 seconds, each with a subsequent interval ending by 912 seconds. This replaces the estimated timestamps above; scenario settings and analysis are unchanged. The amendment was made before any valid pair was saved or outcomes were interpreted.

The initial implementation attempts are excluded: the first exposed an observer-hook collision with native late binding; the second exposed the schedule clarification and a floating-point tolerance that was too strict for rate accumulation. The observer now delegates to F7's unchanged late-binding function, and the past-only rate audit allows only 1e-9 tasks/s numerical tolerance. No study result files were saved by those attempts.

### Amendment 2 — enforce the registered maximum drain (30 Nov 2026, before valid outcome runs)

An implementation attempt used the simulator's default drain factor of 20, which allowed a much longer simulated horizon than the registered 600-second maximum. It was stopped before any paired result file was written and is excluded. The runner now explicitly sets the drain factor to `600 / 960`, asserts that the maximum horizon is 1,560 seconds (960-second scenario duration plus at most 600 seconds of drain), and writes attempt-unique heartbeat files. This is an implementation correction; the registered scenario and outcome rules are unchanged.

### Amendment 3 — preserve non-finite diagnostic fields (30 Nov 2026, before valid paired results)

The first corrected batch completed both ML arms for seed 1601 but strict JSON serialization rejected `NaN` values in F7's diagnostic adjustment log; no pair file was written. Other in-flight pairs were stopped before saving. The writer now records non-finite diagnostic values as JSON `null` and records their count and sample paths. Mean, P50, and P99 are separately required to be finite; a non-finite primary outcome still fails the pair. This is a serialization correction only; no outcomes were interpreted and no registered pair file existed.

## Reservation status

The metadata-only reservation is recorded in the ignored study directory `results/host-network/capacity-headroom-v1/training-seed-reservation.json`. The selector examined the first 8,192 bytes of 15,450 archived result JSON files for provenance fields and read seed/window metadata from 26 reservation or manifest files. It then selected four globally unused seeds and four distinct 16-minute Azure trace windows:

| Seed | Trace row | Offset (min) | Peak/mean |
|---:|---:|---:|---:|
| 1600 | 88 | 6778 | 2.344 |
| 1601 | 199 | 10730 | 1.838 |
| 1602 | 190 | 9460 | 1.547 |
| 1603 | 40 | 1330 | 2.199 |

Each seed is paired across ML and MapReduce, for eight workload-seed pairs and sixteen full runs (F7 plus history variant). No evaluation manifest was created or opened, and held-out seeds 7–10 remain excluded. The metadata reservation helper is `testbed/diag/reserve_capacity_headroom.py`.

## Results — 30 Nov 2026

All 8 paired rows completed: 322,374 ML requests and 119,835 MapReduce requests (442,209 total), with all requests completed and zero unfinished in every arm. Within every pair, arrivals, initial layout, and task service draws matched exactly. Results are training-only; no evaluation data was opened. The first implementation attempts described in Amendments 1–3 are excluded and produced no paired results.

Run provenance recorded in each pair: repository commit `373ac0caee8fc0a541e6dfc8b78ae4687bd2a127`, runner SHA-256 `5db42c66ef5be49b2242e1e3b9dc3250221414cd78f47899970ea26cd1202965`. The report aggregation was expanded after runs to include per-function and pressure summaries; that reporting-only runner hash is recorded separately in `report.json`.

### Full-run workflow latency

Absolute makespan is measured from request arrival, in seconds. Each row is one matched seed; values are `mean / P50 / P99`.

| Application | Seed | Requests | F7 (s) | History-60 (s) |
|---|---:|---:|---:|---:|
| ML | 1600 | 76,730 | 3.207 / 0.651 / 20.452 | 3.207 / 0.651 / 20.452 |
| ML | 1601 | 70,406 | 0.644 / 0.625 / 1.025 | 0.644 / 0.625 / 1.025 |
| ML | 1602 | 80,181 | 0.620 / 0.613 / 0.784 | 0.620 / 0.613 / 0.784 |
| ML | 1603 | 95,057 | 1.200 / 0.623 / 8.296 | 1.200 / 0.623 / 8.296 |
| MapReduce | 1600 | 28,417 | 3.405 / 1.064 / 18.079 | 3.381 / 1.064 / 17.987 |
| MapReduce | 1601 | 25,819 | 1.125 / 1.033 / 2.586 | 1.257 / 1.050 / 2.981 |
| MapReduce | 1602 | 30,031 | 1.017 / 1.006 / 1.402 | 1.013 / 1.004 / 1.368 |
| MapReduce | 1603 | 35,568 | 1.580 / 1.021 / 8.746 | 1.592 / 1.032 / 8.462 |

Equal-weight averages of the four seed-level metrics (descriptive, not pooled-request percentiles):

| Application | Arm | Mean (s) | P50 (s) | P99 (s) |
|---|---|---:|---:|---:|
| ML | F7 | 1.418 | 0.628 | 7.639 |
| ML | History-60 | 1.418 | 0.628 | 7.639 |
| MapReduce | F7 | 1.782 | 1.031 | 7.703 |
| MapReduce | History-60 | 1.811 | 1.038 | 7.700 |

ML's outcomes, moves, and traffic are exactly unchanged: the different forecast values never changed the target count or target layout at any captured decision. In MapReduce, History-60 improved mean makespan in 2/4 seeds and P99 in 3/4, but seed 1601 regressed by 11.71% in mean and 15.27% in P99. The equal-weight mean paired changes were -2.85% for mean and -2.27% for P99 (negative means worse). Only 2/4 MapReduce seeds passed the per-seed latency gate; the requirement was 3/4.

### Forecast accuracy and capacity pressure

Work MAE is across the preregistered function-by-interval comparisons, in seconds of nominal function work. Signed bias is predicted minus realized work; negative values mean underprediction.

| Application | Seed | F7 MAE | History-60 MAE | F7 pressure intervals | With target-count change | With target-layout change | Start snapshot with idle-donor option | Queue task-s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ML | 1600 | 279.9 | 372.4 | 3 | 0 | 0 | 2 | 154.0 |
| ML | 1601 | 544.6 | 741.2 | 8 | 0 | 0 | 8 | 70.2 |
| ML | 1602 | 214.9 | 270.2 | 3 | 0 | 0 | 3 | 1.5 |
| ML | 1603 | 370.7 | 490.9 | 4 | 0 | 0 | 4 | 22.8 |
| MapReduce | 1600 | 162.9 | 202.6 | 13 | 4 | 9 | 12 | 285.0 |
| MapReduce | 1601 | 272.5 | 361.7 | 14 | 10 | 14 | 14 | 229.7 |
| MapReduce | 1602 | 109.4 | 145.1 | 14 | 3 | 6 | 14 | 72.7 |
| MapReduce | 1603 | 193.2 | 252.2 | 14 | 9 | 14 | 14 | 65.8 |

History-60 raised mean work MAE by 32.9% in ML and 30.3% in MapReduce. Per-function MAE and signed bias (F7→History-60) were: ML `generate` 281.5→374.3 s, bias −79.2→−94.5 s; `train` 423.5→563.0 s, bias −119.1→−142.2 s. MapReduce `map` 265.6→346.0 s, bias −74.1→−85.2 s; `reduce` 351.9→458.4 s, bias −98.2→−112.9 s; `shuffle` 18.7→24.3 s, bias −5.2→−6.0 s; `split` 101.9→132.8 s, bias −28.4→−32.7 s. Both forecasts underpredicted realized work on average, with History-60 more negative for each function.

The reference F7 had runnable-queue pressure in 3–8 of the 14 sampled intervals for ML and 13–14 for MapReduce. No interval-start snapshot showed directly free weighted capacity for the pressured function. An idle-donor reallocation option was recorded in 2–8 ML intervals and 12–14 MapReduce intervals that also had pressure. This is a feasibility signal at the interval start, not proof that sacrificing the donor replica would improve end-to-end latency. In MapReduce, History-60 changed target counts for pressured functions in 3–10 intervals per seed and target layouts in 6–14, but the latency effect did not repeat reliably.

Mean per-run adjustment p95 was 7.9 ms (F7) vs 8.6 ms (History-60) for ML and 5.1 vs 5.0 ms for MapReduce. Mean plan p95 stayed below 1.1 ms in both applications. The history variant did not improve forecast accuracy or deliver repeatable latency gains; it is not evidence for training the transformers on this forecast target.

### Preregistered decision

**Stop this 60-second history-forecast path; do not train the transformers from these outcomes.** The forecast-accuracy gate passed in 0/4 seeds for both apps (it required at least 3/4). The latency gate passed in 0/4 ML seeds and 2/4 MapReduce seeds (it required at least 3/4). MapReduce did show repeatable pressure and possible idle-donor reallocations, so a separate, preregistered count-preserving placement counterfactual is a reasonable next diagnostic. It should test those reallocations directly before any learned allocator is trained. No formal evaluation traces were opened.

## What stays open

- Whether a count-preserving reallocation of idle donor capacity can reduce MapReduce queue pressure without harming the donor function.
- Whether a separate, outcome-blind measurement is needed for placement headroom in ML, where pressure was present but F7 and History-60 proposed identical layouts.
- Whether either transformer adds value beyond a simple, directly tested allocation rule.
