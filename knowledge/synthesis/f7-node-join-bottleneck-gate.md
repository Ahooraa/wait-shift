---
title: "A Bottleneck Gate for Node-Local Join-Demand Conversion"
type: synthesis
created: 2026-12-02
updated: 2026-12-02
status: review
author: llm
---

# A bottleneck gate for node-local join-demand conversion

## Evidence base

The completed node-local join rule reduced shuffle task-queue P99 on all 12 corrected guard-study traces, but workflow P99 improved by at least 1% on only 7/12. The fixed 60-second donor-capacity guard rejected candidates but selected the same conversions as the unguarded rule on all 12 traces. These consumed development outcomes are descriptive motivation only; they will not be used to select new traces or tune the registered gate. Full prior results are in [[f7-node-join-capacity]] and [[f7-node-join-guard]].

The descriptive queue summaries suggest a bottleneck-alignment issue: on weak or flat traces, another MapReduce function often had the larger queue tail than the target `shuffle` function. On seed 2013, for example, shuffle queue P99 fell from 0.860 to 0.573 s while reduce queue P99 rose from 0.861 to 1.214 s and workflow P99 regressed 4.89%. This is not a causal per-request decomposition; it motivates a simple, observable gate rather than a transformer.

## Preregistration — cluster-bottleneck gate v1

**Registered:** 2 Dec 2026, before fresh trace reservation and outcome runs. **Scope:** MapReduce, HOST-1 simulator, development traces only. **Primary outcome:** arrival-to-completion workflow P99 in absolute seconds. Cross-host MB is diagnostic only. Held-out seeds 7–10 and all formal-evaluation data remain closed.

### Question and hypothesis

Does the existing node-local join-pressure conversion improve workflow P99 more consistently when it acts only at a node where the target join function has the largest observable projected work per replica in the cluster?

The hypothesis is that conversions made while some other MapReduce stage has greater projected pressure relieve a local shuffle queue without addressing the workflow tail, and may transfer pressure to that stage.

### Arms and fixed conditions

Run three matched arms on 12 fresh Azure F1 MapReduce development trace windows:

1. **F7:** stock frozen F7.
2. **Node-join:** the unchanged, frozen node-local join-pressure predictor.
3. **Bottleneck-gated node-join:** the same node-join rule and score, but candidate conversion is considered only when the target function's projected pressure on the waiting node is at least the maximum projected pressure in every other function/node cell across the cluster.

Use the same reserved arrivals, initial layout, keyed task-service draws, CAP-W2 rounded weights, 10 logical nodes, HOST-1, nominal rho 0.5 uncapped, 60 s warm-up, 900 s measurement, and 600 s maximum drain for all arms. Keep F7 sizing, scheduled re-layout, router, request mover, lifecycle, queue priority, network and all other settings fixed. A valid triplet must match reserved trace row/offset, arrival hash, initial-layout hash, and keyed service-draw hash; all workflows must complete. Stop and report a cell that exceeds 45 minutes; do not replace it.

### Frozen gate definition

At an eligible node-local join decision for target function `f` on node `k`, compute current projected work for each function `x` and node `j` using only state available then:

`W(x,j) = qcnt(x,j) × mean_service(x) + remaining_nominal_work_of_busy(x,j) + 60 × trailing_rate(x,j) × mean_service(x)`.

`P(x,j) = W(x,j) / max(1, replica_count(x,j))`.

`remaining_nominal_work_of_busy` sums `max(0, mean_service(x) − elapsed_execution)` over busy replicas. `trailing_rate` is the simulator's existing observable per-function/node arrival-rate estimate. Queued work uses the simulator's queue count, including moved tasks at their current node; in F7's `Sim`, this is the length of the node/function queue. Do not use future arrivals, hidden service draws, scheduled completion events, or the end-of-run queue metrics.

Allow the existing node-join candidate scorer to run only when:

`P(f,k) ≥ max_{(x,j) ≠ (f,k)} P(x,j)`.

The comparison includes other nodes running the same target function; it excludes only the decision cell itself. Ties pass. A failed gate means no node-join conversion at this dispatch. If it passes, the original feasible-candidate set, gain score, tie-break and 60 s cooldown apply unchanged. This gate is the only intervention; it does not change replica counts, candidate scores or F7 mechanisms.

### Outcomes and analysis

The primary estimand is the mean paired per-trace relative reduction in workflow P99 for gated node-join versus F7, with a paired trace-bootstrap 95% interval (10,000 resamples; RNG seed 20261203). Also report the paired gated-versus-ungated node-join effect. For every trace, report absolute P99 in seconds with completed/arrived/unfinished counts, plus mean and P50 as diagnostics. Report successful conversions, gate-pass opportunities, function-level queue P99, cross-host MB/workflow, moves, cold starts, and gate/scorer decision time. The trace is the experimental unit; individual workflows and conversions are not independent samples.

### Frozen decision rule

The gate passes this development test only if all of the following hold:

1. Gated node-join reduces mean paired per-trace P99 versus F7 by at least 1%, and the paired trace-bootstrap 95% interval excludes zero.
2. At least 8/12 traces improve P99 versus F7 by at least 1%.
3. It produces at least 12 successful conversions across at least 4 traces; otherwise a result that simply suppresses almost all actions does not establish a useful policy.
4. All 12 triplets pass trace/service/layout matching and completion checks.

Report the count of >5% P99 regressions for both node-join arms. If the unguarded rule has fewer than two such regressions, treat a protection comparison as inconclusive. Failure of any gate means stop this variant; do not tune on its traces and do not train Graph–Set from this study. A pass is development evidence only.

### Fresh reservation and freeze sequence

After this registration, reserve 12 unused seeds/windows by metadata only. Select the same exact 16 one-minute bins used by the 960 s simulator scenario, exclude seeds 7–10 and all previously used/reserved seeds or windows, and enforce at least a 60-minute same-row start gap. Read only seed/window identifiers during selection. Confirm the selected row/offset against the simulator's exact trace selector before implementation freeze. Freeze the reservation and all policy/scenario source hashes before any outcome run. The formal-evaluation manifest remains unopened.

## Fresh reservation and implementation preflight (2 Dec 2026)

The registered metadata-only reservation scanned 15,717 bounded result prefixes and 34 reservation/manifest files. Only seed/window identifiers were read from archived result prefixes; no outcomes or metrics were read. The exact Azure F1 windows are:

| Seed | Trace row | Start minute | Peak/mean |
|---:|---:|---:|---:|
| 2100 | 88 | 7690 | 1.768 |
| 2101 | 67 | 7758 | 1.750 |
| 2102 | 160 | 2765 | 1.753 |
| 2103 | 144 | 4136 | 1.876 |
| 2104 | 62 | 2169 | 2.250 |
| 2105 | 62 | 1505 | 1.708 |
| 2106 | 182 | 3425 | 2.323 |
| 2107 | 153 | 5141 | 1.766 |
| 2108 | 62 | 8119 | 1.908 |
| 2109 | 93 | 7334 | 1.520 |
| 2110 | 108 | 1399 | 1.512 |
| 2111 | 53 | 6789 | 1.715 |

Before freezing, all 12 seed-to-window mappings were checked against the simulator's exact 16-bin selector. A live-state setup smoke check found that F7's `Sim` stores queued work in per-node/function deques rather than a `qcnt` matrix; the implementation now reads that same queue count with `len(queue[node][function])`. Hand-computed queue, busy-work, and rate checks then passed. The preflight also caught and fixed an incorrect module reference for the simulator's busy-state constant. The prior node-join implementation freeze verified successfully, and the fresh study directory contained zero outcome cells. The formal-evaluation manifest remains unopened.

## What stays open

- Whether a simple current-pressure gate aligns join conversions with workflow P99 on fresh traces.
- Whether any remaining selection error is stable and learnable enough to justify Graph–Set training.
- Whether a development-trace effect transfers to independent or formal-evaluation traces.
