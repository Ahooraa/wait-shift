---
title: "F7 Workflow-Aware Donor Selection for P99"
type: synthesis
created: 2026-12-01
updated: 2026-12-01
status: review
author: llm
---

# F7 workflow-aware donor selection for P99

## Evidence base

The P99-only ExCamera layout scorer found little opportunity in its tested candidate bank: an outcome-informed best-in-bank choice reduced pooled P99 by only 0.54%, and a ≥1% candidate occurred on 5/12 validation traces. The separate MapReduce donor-swap diagnostic found a more promising but inconsistent signal. A fixed rule made 150 conversions; P99 improved by 12.24% on seed 1702 and 1.39% on 1703, but regressed by 1.19% on 1700 and 34.48% on 1701. Across four seeds its equal-seed P99 worsened 5.51%. Seed 1701 also accumulated substantial reduce/shuffle queue wait and more moves. This suggests testing whether the donor choice should account for work already exposed by active workflow DAGs, rather than treating an idle donor with an empty current queue as safe. These consumed traces motivate the question only; they are not reused to select the rule or fit a model.

## Preregistration — workflow-exposure donor gate v1

**Registered:** 1 Dec 2026, before fresh seed reservation and before outcome runs. **Scope:** MapReduce, HOST-1 simulator, development traces only. **Optimization target:** arrival-to-completion workflow P99 in absolute seconds. Cross-host MB is diagnostic only. No transformer is trained and no held-out/formal evaluation trace is opened in this study.

### Question

Can F7 reduce P99 by converting an idle donor replica to a queued target function only when the target/donor workload balance, estimated from currently active workflows and past arrivals, predicts a lower worst per-replica workload?

This is a policy-level opportunity test. It does not assume that the previous fixed donor-swap result generalizes. If its simple signal cannot produce repeatable P99 improvement, stop this direction before Graph–Set training.

### Matched arms

For each of six fresh MapReduce traces, run three arms with common arrivals, initial layout and task service draws:

1. **F7:** stock `frozen7`.
2. **F7-donor:** the already-tested fixed donor conversion rule, reproduced unchanged.
3. **F7-exposure:** identical F7 plus the frozen projected-work donor rule below.

All arms retain F7's sizing, scheduled re-layouts, router, request mover, lifecycle, queue rule, node capacities and HOST-1 transfer model. CAP-W2 rounded weights, nominal load 0.5 uncapped, 10 logical nodes, 60-second warm-up, 900-second arrival window and maximum 600-second drain are fixed. Every arm must complete all arrivals and match the pair's arrival, initial-layout and keyed service-draw hashes.

### Frozen decision rule

At the same event used by F7-donor, act only if F7's ordinary dispatch leaves the target queue nonempty, no usable idle target replica exists anywhere, no target replica is cold/pending, and the previous target conversion is at least 60 simulated seconds old. Candidate donors use the same constraints as F7-donor: idle and non-pending on the target node, no donor queue anywhere, at least two donor replicas cluster-wide, at least one remains after conversion, and the replacement fits rounded node capacity.

Estimate observable work for each function `f` over a fixed 60-second horizon:

`W_f = unstarted nominal task work for f in already-arrived active workflows + expected remaining work of currently running f tasks + 60 × trailing-30-second task arrival rate of f × nominal mean execution time of f`.

The active-workflow term uses only the arrived request DAGs, task start/completion status and nominal function durations. The busy-task term uses elapsed runtime and nominal duration, never the simulator's hidden future service draw or scheduled completion time. The arrival-rate term uses F7's existing past-only 30-second estimate. No future arrival or duration is read.

Let `n_f` and `n_g` be current cluster-wide replica counts for target `f` and donor `g`. For each feasible conversion `g → f`, compute:

`gain(g→f) = max(W_f/n_f, W_g/n_g) − max(W_f/(n_f+1), W_g/(n_g−1))`.

Convert the feasible donor with the largest strictly positive gain; ties go to lower donor function ID. If no feasible conversion has positive gain, do nothing. Keep the existing per-target 60-second cooldown and pending-conversion guard. This rule is frozen before outcomes; no threshold or formula may be adjusted after runs begin.

The candidate action set is therefore **no conversion** plus every eligible donor conversion. This action is a natural later Graph–Set test: the hierarchical graph transformer can encode the active workflows and their downstream function demand; the set transformer can rank feasible donor actions. This diagnostic tests only whether a simple observable signal has useful P99 headroom.

### Outcomes and analysis

Primary: per-seed F7, F7-donor and F7-exposure P99 workflow makespan in absolute seconds, measured from request arrival, with arrivals/completions/unfinished beside every P99. The across-trace primary is the equal-weight mean of the six per-trace P99s, with paired trace-level differences and a paired bootstrap over the six traces. The seed/trace is the experimental unit; individual conversion events and workflows are not independent replicates.

Diagnostics: mean/P50 makespan, same-host/cross-host/relocated state MB per completed workflow, request moves, cold starts, number and type of conversions, per-function queue-wait distribution, observed active-DAG work by function at each trigger, predicted versus realized next-60-second donor work, and decision overhead. These cannot compensate for worse P99.

### Frozen stop rule

Continue to a separately registered Graph–Set study only if all are true:

1. F7-exposure reduces the equal-weight mean of per-trace P99 by at least 1% versus F7 and the paired 95% trace-bootstrap interval for mean P99 reduction excludes zero.
2. F7-exposure improves P99 by at least 1% on at least 4/6 traces.
3. It improves equal-weight mean per-trace P99 over the reproduced F7-donor rule, showing the workload signal matters beyond simply swapping more capacity.
4. Every pair passes hash/parity and completion checks.

Otherwise stop donor selection before training and report which gate failed. A pass establishes only that this simple rule has development-trace promise; a fresh training/validation registration and new traces are required before training or formal evaluation.

### Seed reservation and execution

After this registration, reserve six globally unused development seeds and non-overlapping 18-minute Azure F1 development segments by metadata only. Read only bounded result-file prefixes and reservation/manifest metadata; do not inspect metrics or outcome fields to choose seeds. Exclude prior donor seeds 1700–1703, seeds used by other studies, held-out seeds 7–10, and any formal evaluation reservation. Freeze the manifest and implementation hashes before the first full outcome run. Stop a cell at 45 minutes; report failures without replacement or changing the frozen rule.

**Metadata-only reservation (1 Dec 2026):** the selector scanned 15,502 bounded result prefixes and 30 reservation/manifest files. It read only seed/trace-window metadata, selected no previously used seed, and created no evaluation manifest.

| Seed | Trace row | Offset (min) | Span (min) | Peak/mean |
|---:|---:|---:|---:|---:|
| 1800 | 76 | 10201 | 18 | 1.796 |
| 1801 | 198 | 3550 | 18 | 1.956 |
| 1802 | 85 | 6619 | 18 | 1.588 |
| 1803 | 62 | 9282 | 18 | 1.965 |
| 1804 | 62 | 11348 | 18 | 2.213 |
| 1805 | 65 | 10437 | 18 | 2.007 |

The exact local reservation is `results/host-network/f7-workflow-donor-v1/training-seed-reservation.json`. The implementation freeze manifest was written there before the first full outcome run.

## Results

**Completed:** 18/18 matched simulator runs across six traces and three arms. Every arm completed all arrived workflows (no unfinished requests); paired arrival, initial-layout and keyed service-draw hashes matched. No held-out or formal-evaluation trace was opened.

| Seed | Completed/arrived | Unfinished | F7 P99 (s) | Fixed donor P99 (s) | Exposure-gate P99 (s) | Exposure reduction vs F7 | Exposure conversions | Cross-host MB/workflow, F7 → exposure |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1800 | 28,628/28,628 | 0 | 1.513 | 1.501 | 1.512 | +0.04% | 31 | 0.008 → 0.010 |
| 1801 | 23,246/23,246 | 0 | 4.083 | 3.994 | 3.902 | +4.42% | 32 | 0.019 → 0.021 |
| 1802 | 26,090/26,090 | 0 | 1.560 | 1.867 | 1.856 | −18.95% | 24 | 0.011 → 0.013 |
| 1803 | 25,587/25,587 | 0 | 3.460 | 2.731 | 2.524 | +27.05% | 28 | 0.012 → 0.015 |
| 1804 | 29,279/29,279 | 0 | 9.442 | 9.677 | 9.880 | −4.64% | 25 | 0.011 → 0.013 |
| 1805 | 40,195/40,195 | 0 | 2.829 | 2.828 | 2.671 | +5.59% | 19 | 0.007 → 0.007 |

The equal-weight per-trace mean P99 was **3.814 s for F7**, **3.766 s for fixed donor conversion**, and **3.724 s for the exposure gate**. The exposure gate's registered reduction versus F7 is **2.37%**, with a paired trace-bootstrap 95% interval of **−5.72% to +15.12%**. It improved P99 by at least 1% on **3/6 traces**. It performed better than fixed donor conversion by **1.12%** in equal-weight mean P99 and made **159 conversions**, versus 231 for the fixed rule.

The preregistered advance rule **fails**: the bootstrap interval includes zero and the exposure gate reaches a ≥1% win on only 3/6 traces, below the required 4/6. The mean-P99 threshold, comparison against fixed donor, and matched-completion gate pass. The mixed per-trace outcomes include an 18.95% regression (seed 1802) and a 4.64% regression (seed 1804), despite substantial gains on seed 1803. Cross-host MB per workflow rose slightly on five traces; it remains a diagnostic and does not change the P99 decision.

Equal-weight per-trace diagnostic averages (not optimization targets): mean makespan was 1.273 s for F7, 1.248 s for fixed donor and 1.257 s for exposure; P50 was 1.023 s, 1.019 s and 1.019 s, respectively. Total task moves were 3,830, 3,570 and 4,415. Mean per-trace p95 planning time was 1.080 ms, 1.083 ms and 1.068 ms, respectively. Mean cross-host transfer was 0.01125 MB/workflow for F7 and 0.01304 for exposure. These diagnostics reinforce that the small P99 mean gain is not a broad latency improvement. Full machine-readable results are in the ignored local `results/host-network/f7-workflow-donor-v1/registered-report.json`.

**Reporting correction (1 Dec 2026):** the run script's preliminary summary averaged six per-trace percentage reductions, which differs from the preregistered ratio of equal-weight mean P99 values. This report uses the registered estimand and a paired trace bootstrap that resamples traces before recomputing that ratio. Raw run outputs, frozen implementation, and decision rule were unchanged. The corrected report is in the ignored results directory as `registered-report.md` and `report-correction.json`.

**Decision: stop before transformer training.** This donor-action signal is not consistent enough to justify Graph–Set training. The next study should target a different decision with stronger repeatable measured P99 headroom; do not tune this rule or reuse these six traces to search for a variant.

### Post-hoc diagnosis of the mixed seeds

After the registered decision, trace-enabled replays were run descriptively on the three most informative consumed traces: 1802 (regression), 1803 (largest gain) and 1804 (largest baseline tail). All six replay event hashes and all three replay-computed P99 values per arm matched the stored runs. This analysis does not alter the registered gates or authorize fitting/tuning on these traces. Per-task “queue” below means time from first queue enqueue to execution start, less modeled relocation-transfer time; it excludes dependency-transfer time before first enqueue.

- **Seed 1803: the gain came from relieving shuffle-stage queueing.** Its P99 fell from 3.460 to 2.524 s. In request 10388, the F7 shuffle task waited 2.873 s after enqueue; under exposure it started immediately. That earlier shuffle completion shortened the downstream reduce wave; the last reduce task's queue wait rose only 0.275 s, far less than the 2.873 s removed upstream. In the top-1% union, average per-request shuffle queue wait fell 0.754→0.157 s and reduce wait 4.024→1.409 s. Exposure conversions had added shuffle capacity at node 2 before this burst; a conversion at node 2 at 312 s left two shuffle replicas there at the 372 s layout snapshot. This is consistent with the gain being strongest when extra capacity aligns with the node where the workflow's join-bound shuffle work is queued.
- **Seed 1802: capacity was added away from the slow request's bound shuffle node.** Its P99 rose 1.560→1.856 s. Request 26454's shuffle waited 1.679 s at node 3 under exposure, versus zero under F7; all three map tasks had the same execution durations in both replays, and no task in that request was moved. Near that time, the exposure policy converted a reduce replica to shuffle at node 1 (925.025 s), while the request's shuffle remained bound to node 3. Shuffle is a multi-parent join, and F7 late-binds only single-parent tasks, so that request could not use the new replica elsewhere. Across the top-1% union, mean shuffle wait rose 0.358→0.703 s; task moves in that request set rose 11→48.
- **Seed 1804: the rule did not relieve the dominant overloaded stages.** Mean/effective ρ was 0.5 and peak ρ≈1.10. P99 rose 9.442→9.880 s, with 234/293 top-1% requests shared between arms. In their top-1% union, mean post-enqueue map wait rose 9.396→10.813 s and reduce wait 1.218→5.799 s, while split wait improved 4.699→3.778 s. The pattern is consistent with a global per-function workload balance missing node-specific placement and downstream join pressure; it is not proof that any one conversion caused the regression.

**Interpretation:** the opportunity is real but conditional. The same function-level capacity change helps when it relieves the node-local shuffle bottleneck that the workflow's joins are already bound to; it fails when capacity lands elsewhere or when map/reduce queues dominate under overload. The current score divides aggregate function work by cluster-wide replica counts and does not price the location of already-bound join tasks or downstream completion impact. This identifies a more concrete Graph–Set role—score feasible, node-specific layouts using active DAG convergence at join stages—but these consumed seeds are diagnostic only. Any follow-up must be preregistered on fresh development traces before training.

The paired request/task traces are retained locally under the ignored `results/host-network/f7-workflow-donor-v1/tail-trace-replay/`; the compact summary is `tail-trace-summary.json`.

## What stays open

- Whether another F7 decision has a larger, repeatable P99 opportunity under fresh development traces.
- Whether a future Graph–Set decision has enough opportunity and an observable learnable signal to justify training.
