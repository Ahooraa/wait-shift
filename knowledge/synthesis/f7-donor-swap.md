---
title: "F7 Event-Triggered Donor Swap Diagnostic"
type: synthesis
created: 2026-11-30
updated: 2026-12-01
status: review
author: llm
---

# F7 event-triggered donor-swap diagnostic

## Evidence base

The [[capacity-headroom-diagnostic]] found recurring MapReduce queue pressure and idle donor-replica options, but changing the forecast did not produce repeatable latency gains. This study tests the capacity-reallocation opportunity directly before training either transformer. It changes no F7 router, request mover, lifecycle rule, or scheduled re-layout policy.

## Preregistration — donor-swap v1

**Registered:** 30 Nov 2026, before metadata-only seed reservation and before inspecting outcomes. **Scope:** MapReduce training traces only. **No model training or formal evaluation is authorized by this study.**

### Question and hypotheses

When a MapReduce task is queued and no usable idle replica of its function can start it, can converting one idle replica of a currently unqueued function on that same logical node reduce workflow latency without causing comparable queueing harm to the donor function?

- **H1 (opportunity):** the trigger occurs in multiple fresh traces, with at least two successful conversions in at least three of four seed pairs.
- **H2 (latency):** F7 plus donor swaps reduces mean or P99 workflow makespan by at least 1% in at least three of four pairs, while the equal-seed average of neither metric regresses by more than 1%.
- **H3 (cost transfer):** any target-function queue-wait reduction is reported alongside donor-function queue-wait changes, cold starts, subsequent F7 re-layouts and mover activity.

### Frozen intervention

Compare stock `frozen7` against `frozen7-donor`, which uses the exact same F7 configuration and adds only the following dispatch-triggered conversion:

1. After F7's ordinary dispatch attempt at node `k` for function `f`, act only during the measured arrival window `[60, 960)` seconds and only if `queue[k][f]` remains nonempty.
2. Inspect the first queued task. Do nothing if any idle replica of `f` on any node can accept its reserved input state, if a compatible replica of `f` is cold or pending anywhere, or if function `f` was converted less than 60 simulated seconds ago.
3. Otherwise, consider only actual idle, non-pending replicas of donor functions `g != f` on node `k`. A donor is eligible only if `g` has at least two replicas cluster-wide, has no queued tasks on any node, and replacing its weight by `f` keeps the node within its rounded CAP-W2 capacity. The per-node container count stays unchanged, and at least one replica of every function remains cluster-wide.
4. Choose the eligible donor function with the largest current cluster-wide replica count; break ties by lower function index. Convert its idle instance using the simulator's normal conversion and cold-start path. Do not move queued work manually. The existing F7 mover and its 60-second re-layout continue normally and may react to the changed layout.

There is at most one conversion per target function per 60 simulated seconds, and a second conversion cannot start while a converted target replica is still cold or pending. All skipped opportunities are counted by reason. The intervention uses no future arrivals or future task durations. No conversion is forced if the capacity, donor-demand, or target-availability conditions fail.

### Scenario and pairing

Use four fresh, metadata-reserved Azure 2019 MapReduce development traces, one seed paired across both arms. Per pair: nominal load 0.5 uncapped, 10 logical nodes, CAP-W2 rounded, HOST-1 with the registered local/cross-host rates, 60-second warm-up, 900-second arrival window and at most 600 seconds of drain. Keep F7's initial placement seed, queue-aware root routing, late binding, scheduled re-layout, request mover, execution model and all other settings unchanged.

Run the two arms from independently reconstructed copies of the same scenario. Verify equal arrival hashes, initial-layout hashes and task-service-draw hashes within every pair. A pair with a parity failure or incomplete primary outcomes is reported as invalid and is not silently replaced. Held-out seeds 7–10 and all evaluation traces remain closed.

### Measurements

Primary outcomes per seed are request-to-completion mean, P50 and P99 workflow makespan in absolute seconds, completion count and unfinished count. Also report:

- eligible trigger opportunities, successful conversions and each skip reason;
- target and donor function, node, decision time, queue length and weighted-capacity margin for every conversion;
- per-function task queue-wait mean/P50/P99 and task counts, including tasks moved before start;
- cold starts, request moves, state MB split into same-host and cross-host under HOST-1;
- F7 re-layout times and whether each conversion remains in the applied layout at the next re-layout;
- F7 adjustment, planning and mover decision overhead, plus simulator wall time.

Do not treat requests or trigger events as independent experimental replicates. Report all four paired seed rows and the equal-weight seed-level mean changes.

### Frozen stop/advance rule

Recommend a follow-up only if (a) at least two conversions occur in at least three of four seed pairs, and (b) at least three of four pairs improve either mean or P99 by at least 1%, while the equal-weight average change in both metrics is no worse than +1%. Otherwise stop this intervention and report whether it failed because opportunities were rare, the target queue did not improve, donor queueing paid back the gain, or end-to-end latency did not respond. Passing this diagnostic permits a separately registered transformer study; it does not itself authorize training or evaluation.

### Data reservation and provenance

Reserve seeds and non-overlapping 16-minute Azure trace windows from metadata only, after this protocol is written. Exclude every seed or trace window already used or reserved by an earlier study, including evaluation reservations; read no metric or outcome fields for reservation. Record the selector, scan counts, chosen trace metadata, commit and dirty-tree state. The runner must save each arm atomically and retain pair-level hashes and provenance.

**Reservation (metadata-only; 30 Nov 2026):** four fresh MapReduce training seeds were selected after scanning 1,387 archived result prefixes (first 8 KiB only) and 27 reservation/manifest files. Selected seeds are 1700–1703, with distinct 16-minute Azure trace windows and peak-to-mean values 1.974, 2.017, 1.523 and 1.515, respectively. Full row/offset metadata is in the ignored local manifest `results/host-network/f7-donor-swap-v1/training-seed-reservation.json`. No metrics or outcomes were used; no evaluation manifest was created or opened.

### Amendment 1 — function labels in runner (30 Nov 2026, before valid paired results)

The first execution attempt stopped during result assembly because simulator `Function` records expose integer IDs, not `.name` fields. No arm result was written or analyzed. The runner now labels functions by their stable IDs (`f0`, `f1`, …); the trigger, scenario, registered seeds and analysis rules are unchanged. The incomplete attempts are excluded from the result count.

## Evidence base limits

The prior capacity-headroom result only established that idle donor options sometimes coexist with queue pressure at interval snapshots. It did not establish that a donor conversion helps, nor that event-triggered reallocations are beneficial between F7 re-layouts. This experiment is the direct counterfactual for that claim.

## Results — 1 Dec 2026

All four matched training-seed pairs completed: 116,806 MapReduce requests per arm, all completed, with zero unfinished. Arrival, initial-layout and keyed task-service-draw hashes matched within every pair. No evaluation data were opened.

### Absolute workflow makespan

Values are mean / P50 / P99 request-to-completion makespan in seconds. Each row is one matched seed; aggregate rows are equal-weight averages of the four seed metrics, not pooled-request percentiles.

| Seed | Requests | F7 (mean / P50 / P99 s) | F7 + donor swap (mean / P50 / P99 s) | Successful swaps |
|---:|---:|---:|---:|---:|
| 1700 | 26,207 | 1.915 / 1.142 / 8.060 | 1.904 / 1.115 / 8.156 | 40 |
| 1701 | 27,475 | 1.666 / 1.323 / 3.566 | 1.797 / 1.335 / 4.795 | 36 |
| 1702 | 34,171 | 1.032 / 1.006 / 1.716 | 1.010 / 0.995 / 1.506 | 33 |
| 1703 | 28,953 | 1.014 / 1.003 / 1.371 | 1.007 / 0.998 / 1.352 | 41 |
| Equal-seed average | — | 1.407 / 1.119 / 3.678 | 1.430 / 1.111 / 3.952 | 37.5 |

The paired average changes were **+0.023 s (+1.13%) for mean**, **−0.008 s (−0.78%) for P50**, and **+0.274 s (+5.51%) for P99**; positive is worse. Three seeds improved mean by any amount, but only two seeds improved either mean or P99 by at least 1% (1702 and 1703). The registered H2 gate therefore failed.

### What changed inside the simulator

The intervention made 150 successful conversions (33–41 per seed). It most often created `shuffle` replicas (51 swaps) and most often took idle replicas from `reduce` (69 swaps). An idle donor with no queue at the instant of conversion was not reliably a low-demand donor over the following burst.

Across the four equal-weight seed averages, mean task queue wait changed from 0.129 to 0.139 s for `map`, 0.024 to 0.042 s for `reduce`, 0.204 to 0.209 s for `shuffle`, and 0.065 to 0.049 s for `split`. Thus the split queue improved, but the other three did not improve on average. In seed 1701—the largest regression—`reduce` mean task wait rose by 0.062 s and `shuffle` P99 wait rose by 1.294 s. This coincided with 478 additional request moves and 49.3 MB additional cross-host state traffic. It is consistent with donor-demand and mover interaction, but this experiment does not isolate which caused the regression.

On average, donor-swap runs had about 51 extra cold starts, 107 extra request moves, 68.3 MB more total state traffic (50.8 MB cross-host), and 13.2 seconds of aggregate dispatch-check CPU time across the four runs. The added per-check work itself was small: 0.015–0.034 ms mean and 0.060–0.110 ms P99 per blocked-dispatch check. After the next F7 re-layout, both the local target-count increase and donor-count decrease were still present for 80 of the 147 swaps with an observed next-layout snapshot.

### Preregistered decision

H1 passed: swaps occurred repeatedly in all four traces. H2 failed: the required repeatable latency improvement and non-regressing equal-seed averages were not met. The direct rule moves capacity often, but its decision that a donor has no *current* queue is not enough to predict whether that function can spare a replica through the next burst. The added cold starts and, in the worst seed, many additional moves also show that the active mover responds to the new allocations. **Stop this donor-swap rule; do not train the transformers from these outcomes.** A follow-up should first target donor future-demand estimation and the mover feedback specifically, with a new preregistration before another comparison.

### Amendment 2 — dispatch-check timing units (1 Dec 2026)

The instrumentation measured dispatch-check durations in milliseconds but its first result writer labeled summary fields with a `_s` suffix. The raw numeric values were unchanged; the analysis report and runner now label them `mean_ms`, `p50_ms` and `p99_ms`. This reporting correction does not change any simulator outcome or preregistered decision.

## What stays open

- Whether local event-triggered count-preserving conversions improve MapReduce workflow latency after donor queue costs are counted.
- Whether a learned graph-and-set allocation decision adds value beyond this simple deterministic trigger.
