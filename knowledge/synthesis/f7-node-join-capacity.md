---
title: "Node-Specific Capacity Placement for Join Demand"
type: synthesis
created: 2026-12-01
updated: 2026-12-01
status: review
author: llm
---

# Node-specific capacity placement for join demand

## Evidence base

Post-hoc traces from the consumed MapReduce donor-selection study (seeds 1802–1804) found a location mismatch: a join-bound shuffle task could wait at its arrival-planned node while a new shuffle replica was added elsewhere. F7 late-binds single-parent tasks, but this join task remained node-bound. The earlier global function-work score did not represent this node-specific demand. These traces motivate this study only; they are excluded from new trace selection, scoring, and analysis.

## Preregistration — node-local join-pressure capacity rule v1

**Registered:** 1 Dec 2026, before fresh trace reservation and outcome runs. **Scope:** MapReduce, HOST-1 simulator, fresh development traces only. **Primary objective:** reduce workflow P99 from request arrival, in absolute seconds. Cross-host state MB is diagnostic only. This stage tests a simple deterministic predictor; it does not train a transformer and does not open held-out or formal-evaluation traces.

### Question and hypothesis

When a multi-parent task is waiting for its function on its already-bound node, can a simple node-local work estimate choose a feasible idle donor replica to convert there, improving P99 over unmodified F7? The hypothesis is that local join demand and local donor work provide a more useful placement signal than cluster-wide function totals.

### Matched arms and fixed setup

For each of six fresh MapReduce development traces, run:

1. **F7:** stock `frozen7`.
2. **F7-node-join:** the same F7 controller plus the deterministic node-local donor rule below.

Both arms use identical Azure 2019 arrivals, initial layout, keyed task-service draws, CAP-W2 rounded weights, 10 logical nodes, HOST-1, nominal rho 0.5 uncapped, 60 s warm-up, 900 s measurement window, and maximum 600 s drain. F7 sizing, scheduled re-layout, router, request mover, lifecycle, queue priority, network and all other settings remain unchanged. A pair is valid only if arrival, initial-layout and keyed service-draw hashes match and both arms complete every arrived workflow.

### Frozen predictor and action rule

At each dispatch on node `k` for function `f`, first let F7's ordinary dispatch run. Continue only when a join task (at least two DAG parents) of `f` remains queued on `k`, there is no usable idle `f` replica on `k`, no `f` replica is cold or pending anywhere, and the 60 s cooldown for `(k,f)` has expired. An idle `f` replica on a different node does not satisfy this local condition because the queued join remains bound to `k` under the fixed F7 join behavior.

For every candidate donor function `g`, require an idle, non-pending `g` container on `k`; at least two `g` replicas on `k` so one remains locally; no queued `g` work anywhere; and enough rounded weighted capacity to replace one `g` container with one `f` container. The conversion preserves the node's container count and total cluster capacity. If no candidate meets all conditions, do nothing.

For each function `x` on node `k`, estimate its next-60-second work using only observable state:

`W(x,k) = nominal work of already-arrived, not-yet-started tasks currently assigned to (x,k) + remaining nominal work of busy (x,k) tasks + 60 × trailing-30-second enqueue rate(x,k) × nominal mean service time(x)`.

The first term includes already-arrived DAG tasks not yet ready, with tasks counted once; it uses the F7 plan for tasks not yet enqueued and the current node for queued or moved tasks. The second uses elapsed execution and nominal duration, never the hidden service draw or scheduled completion time. The enqueue rate is historical simulator state available at the decision. Price the target replica's cold-start delay explicitly. For each feasible `g → f` conversion, score the maximum local pressure before and after the action:

`gain = max(W(f,k)/n(f,k), W(g,k)/n(g,k)) − max(CS(f) + W(f,k)/(n(f,k)+1), W(g,k)/(n(g,k)−1))`,

where `CS(f)` is the configured cold-start duration of the target function. This conservative one-time penalty prevents treating the converted container as immediately available.

Choose the candidate with the largest strictly positive gain. Ties go to the lower donor-function index. Otherwise do nothing. Cooldown is per `(k,f)` and is 60 simulated seconds. No future arrival, task duration, or completion event may be read. Log every eligible action set, join-work estimate, candidate score, chosen action, and decision time.

### Outcomes and analysis

Primary per-trace outcome: P99 workflow makespan in seconds from arrival. Report arrived, completed, and unfinished counts beside every P99. The across-trace estimand is the mean of the six paired per-trace relative reductions `(P99_F7 − P99_predictor)/P99_F7`; compute a paired bootstrap 95% interval by resampling traces (10,000 replicates, RNG seed 20261201). The trace is the experimental unit; individual tasks and conversion events are not independent samples.

Diagnostics: eligible join-demand opportunities and actual conversions by trace; local join work and queue length at each opportunity; mean/P50 makespan; cross-host MB per completed workflow; request moves; cold starts; and predictor decision time. These diagnostics cannot substitute for a P99 improvement.

### Frozen advance and stop rule

Advance to a separately preregistered transformer study only if all conditions hold:

1. The predictor's mean paired per-trace P99 reduction is at least 1%, and its paired trace-bootstrap 95% interval excludes zero.
2. P99 improves by at least 1% on at least 4 of 6 traces.
3. There are at least 12 successful conversions, occurring on at least 4 of 6 traces, so any measured gain is not driven by one rare action or trace.
4. All six pairs pass scenario/service matching and completion checks.

Otherwise stop this rule and report the failed condition; do not tune it on these traces. A pass establishes development-trace promise only, not a confirmatory claim.

### Fresh trace reservation and execution

After this registration, reserve six previously unused MapReduce development seeds and 18-minute Azure F1 windows using metadata only. Scan bounded result-file prefixes only for seed and trace-window identifiers, and reservation/manifests only for reservation identifiers. Exclude seeds 7–10, all seeds/windows already used or reserved, and all prior donor-study windows. Keep at least a 60-minute same-row start separation from every recorded trace window. Do not inspect metrics, labels or outcomes during selection. Freeze the reservation and source hashes before outcome runs. Each cell has a 45-minute limit; stopped or failed cells are reported without replacement or changing the predictor.

**Metadata-only reservation (1 Dec 2026):** the selector scanned 15,532 bounded result prefixes and 31 reservation/manifest files. It read only seed and trace-window metadata; no outcome fields were read.

| Seed | Trace row | Offset (min) | Span (min) | Peak/mean |
|---:|---:|---:|---:|---:|
| 1900 | 63 | 2672 | 18 | 1.879 |
| 1901 | 108 | 3313 | 18 | 1.975 |
| 1902 | 102 | 10967 | 18 | 1.594 |
| 1903 | 117 | 2136 | 18 | 1.509 |
| 1904 | 193 | 2757 | 18 | 2.089 |
| 1905 | 144 | 8590 | 18 | 2.274 |

The immutable local reservation is `results/host-network/f7-node-join-capacity-v1/training-seed-reservation.json`. The formal evaluation manifest was not created or opened.

**Pre-outcome amendment (1 Dec 2026):** (1) added the target function's configured cold-start duration to its post-conversion projected pressure, because the original equation treated a new replica as immediately usable; and (2) clarified that queued or moved tasks use their current assigned node, while tasks not yet enqueued use the current F7 plan. No outcome run had started and no threshold, trace, or arm changed.

**Capture amendment (1 Dec 2026):** the first execution attempt failed while serializing the predictor's internal bookkeeping (`set` and tuple-keyed cooldown cache). The F7 seed-1901 control had been saved and its summary printed; the predictor run completed internally but its metrics were not saved or used for analysis. Two other running cells were interrupted to prevent additional capture failures. The output serializer now stores only the preregistered scalar/list diagnostics. The failed/partial attempt is archived; the same reserved cells will be rerun under the corrected capture code, with no seed replacement and no change to the predictor, scenario, or decision thresholds. The amendment is recorded before rerunning.

## Results

**Completed:** 12/12 registered cells on six fresh development traces. Every pair had matching arrival, initial-layout, and keyed service-draw hashes; all arrivals completed with zero unfinished workflows. No formal evaluation traces were opened. The first capture attempt is archived under `results/host-network/f7-node-join-capacity-v1/attempt-1-capture-failure/`; only the corrected, frozen-capture results below enter analysis.

| Seed | Completed/arrived | F7 P99 (s) | Predictor P99 (s) | P99 reduction | F7 mean (s) | Predictor mean (s) | F7 P50 (s) | Predictor P50 (s) | Conversions | Cross-host MB/workflow F7 → predictor |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1900 | 31,660/31,660 | 10.080 | 6.945 | +31.10% | 3.649 | 2.709 | 2.598 | 2.022 | 19 | 0.0271 → 0.0266 |
| 1901 | 21,882/21,882 | 5.886 | 5.815 | +1.21% | 1.506 | 1.462 | 1.016 | 1.005 | 15 | 0.0134 → 0.0144 |
| 1902 | 26,851/26,851 | 1.738 | 1.531 | +11.92% | 1.050 | 1.007 | 1.015 | 0.990 | 15 | 0.0099 → 0.0107 |
| 1903 | 30,998/30,998 | 1.509 | 1.472 | +2.46% | 1.022 | 1.012 | 1.006 | 0.998 | 18 | 0.0077 → 0.0081 |
| 1904 | 24,455/24,455 | 2.291 | 1.417 | +38.14% | 1.099 | 1.008 | 1.029 | 0.995 | 13 | 0.0143 → 0.0148 |
| 1905 | 31,140/31,140 | 6.757 | 7.449 | −10.24% | 1.683 | 1.696 | 1.071 | 1.046 | 28 | 0.0158 → 0.0166 |

The registered primary mean paired per-trace P99 reduction is **12.43%**, with a paired trace-bootstrap 95% interval of **−0.61% to +26.04%**. The predictor improved P99 by at least 1% on **5/6** traces and made **108 conversions on all six traces**. The capacity/action and per-trace frequency gates pass; the confidence-interval gate fails because its lower bound includes zero. Therefore the registered decision is **do not train Graph–Set from this study and do not tune the frozen rule on these seeds**.

Equal-weight absolute means across traces (descriptive): P99 was 4.710 s for F7 and 4.105 s for the predictor; mean makespan was 1.668 and 1.482 s; P50 was 1.289 and 1.176 s. Mean cross-host traffic was 0.01470 versus 0.01519 MB/workflow (+3.3%), so this P99-oriented rule did not also reduce cross-host traffic. The predictor made 110,008 join-queue checks and 75,770 feasible action-set evaluations. Per-seed mean decision time ranged from 0.35 to 1.76 ms; per-seed decision-time P99 ranged from 2.00 to 7.73 ms.

### Registered queue diagnostics

All 108 conversions targeted MapReduce's join function `shuffle` (function index 2). Its task-queue P99 fell in all six traces: 3.959→1.314 s (1900), 1.926→1.780 (1901), 0.750→0.513 (1902), 0.469→0.439 (1903), 1.284→0.397 (1904), and 1.193→0.421 (1905). This shows that the local rule consistently relieved the targeted join queue; it did not consistently improve the whole-workflow tail.

The clearest regression was seed 1905: 23 of 28 conversions took a `reduce` replica, and reduce task-queue P99 rose from 5.005 to 6.080 s while shuffle queue P99 fell from 1.193 to 0.421 s. Workflow P99 consequently rose by 10.24%. In seed 1900, reduce queue P99 stayed essentially flat (4.413→4.412 s) while shuffle fell by 2.645 s, and workflow P99 improved by 31.10%. This is descriptive evidence that local join pressure can expose useful headroom, but a work-per-replica score can move the bottleneck to the downstream reduce stage. It does not establish that the predictor caused each per-seed change or that a transformer would resolve the trade-off.

Raw results, per-opportunity scores and the frozen implementation are in the ignored local directory `results/host-network/f7-node-join-capacity-v1/`.

## What stays open

- Whether the same frozen rule reproduces its large gains on new traces; no independent replication is registered.
- Whether a registered downstream-work guard can protect reduce capacity without erasing the join gains. These consumed traces must not be used to tune that guard.
- Whether a separate, preregistered study finds a repeatable, observable decision gap large enough to justify Graph–Set training.
