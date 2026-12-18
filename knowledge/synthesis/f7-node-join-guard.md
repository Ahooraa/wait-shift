---
title: "A Donor-Capacity Guard for Join-Demand Conversion"
type: synthesis
created: 2026-12-01
updated: 2026-12-02
status: review
author: llm
---

# A donor-capacity guard for join-demand conversion

## Evidence base

The preceding node-local join-capacity study found lower shuffle queue P99 on all six MapReduce traces, but one trace had a 10.24% worse workflow P99 while 23 of 28 conversions took reduce replicas. That is descriptive motivation only. Seeds 1900–1905 and their trace windows are excluded from this study's selection, implementation choices, and analysis. The new study asks whether a fixed forecast-capacity guard can retain useful join conversions while protecting the donor function.

## Preregistration — donor-capacity guard v1

**Registered:** 1 Dec 2026, before metadata-only trace reservation and before any new outcome run. **Scope:** MapReduce, HOST-1 simulator, fresh development traces only. **Primary outcome:** workflow P99 makespan in absolute seconds from request arrival. Cross-host state MB is diagnostic only. This study evaluates a simple deterministic guard; it does not train a transformer and does not open formal-evaluation traces.

### Question and hypotheses

Does blocking a join-demand conversion when it would leave the donor function with insufficient predicted 60-second service capacity reduce whole-workflow P99 regressions, while retaining P99 improvement over F7?

The guard-specific hypothesis is that some conversions that lower the local shuffle queue overload the donor's remaining capacity and move delay to workflows that need that donor. A deterministic capacity-sufficiency check can reject those actions using information available at decision time.

### Frozen study arms and conditions

Run the following three matched arms on each of **12 fresh MapReduce development traces**:

1. **F7:** stock frozen F7 controller.
2. **Node-join:** the exact node-local join-pressure rule from `f7-node-join-capacity-v1`, without a donor guard.
3. **Node-join-guard:** the same rule and score, with only the donor-capacity check below added.

All arms use the same Azure F1 trace window, keyed service draws, initial layout, CAP-W2 rounded weights, 10 logical nodes, HOST-1, nominal rho 0.5 uncapped, 60 s warm-up, 900 s measurement window, and 600 s maximum drain. F7 sizing, scheduled re-layout, router, request mover, lifecycle, queue priority, network, and all other settings remain fixed. A valid paired trace must have matching arrival, initial-layout, and keyed service-draw hashes, with all arrived workflows completed in every arm. A cell exceeding 45 minutes is stopped and reported; it is not replaced.

### Fixed donor-capacity guard

First apply the existing node-join policy's eligibility rules and compute its existing conversion gain score. For each otherwise eligible conversion of one idle donor replica of function `g` into a join-function replica `f` on node `k`, compute donor work from the same observable-state estimator used by the frozen node-join rule:

`W(g,k) = nominal work of already-arrived tasks assigned to (g,k) but not yet started + remaining nominal work of busy (g,k) tasks + 60 × trailing-30-second enqueue rate(g,k) × nominal mean service time(g)`.

Queued or moved tasks use their current assigned node; not-yet-enqueued tasks use F7's current plan. The estimator may use elapsed execution, nominal service times, arrived-task state, and historical enqueue counts. It must not read future arrivals, hidden service draws, or scheduled completion events.

After conversion, the donor has `n(g,k) − 1` replicas. **Allow the conversion only if** `n(g,k) − 1 ≥ 1` and:

`W(g,k) ≤ 60 seconds × (n(g,k) − 1)`.

This is a fixed capacity-sufficiency bound: the donor's estimated service work must fit within the remaining replicas' service capacity over the policy horizon. No utilization margin, threshold fitting, or seed-specific exception is allowed. If the donor fails the check, exclude that candidate and log the rejected candidate and its demand/capacity values. Among candidates that pass, retain the original node-join score, positive-gain requirement, tie-break, and cooldown unchanged. If none pass, make no conversion. Thus the sole intervention is whether a donor candidate passes the guard.

### Outcomes and analysis

The primary comparison is **Node-join-guard versus F7**. The primary estimand is the mean of the 12 paired per-trace relative P99 reductions `(P99_F7 − P99_guard)/P99_F7`, with a paired bootstrap 95% interval resampling traces (10,000 replicates, RNG seed 20261202). Report absolute P99 in seconds with arrived/completed/unfinished counts for every trace.

The guard's incremental effect is **Node-join-guard versus Node-join** on the same per-trace P99 outcome. Report paired absolute and relative differences, plus the number of traces with a P99 regression greater than 5% versus F7 in each arm. Do not treat tasks or individual conversion events as independent samples.

Diagnostics: join and donor queue P99 by trace; eligible candidates, accepted conversions, and guard rejections; donor function and node; predicted donor work and remaining capacity; mean and P50 workflow makespan; cross-host MB per completed workflow; request moves; cold starts; and decision overhead. These are explanatory diagnostics and cannot replace the registered P99 criterion.

### Frozen decision rule

The simple guard is considered promising enough to justify a separately preregistered Graph–Set study only if:

1. Node-join-guard improves mean paired per-trace P99 over F7 by at least 1%, and the paired trace-bootstrap 95% interval excludes zero.
2. At least 8 of 12 traces improve P99 over F7 by at least 1%.
3. The guard produces at least 50% fewer traces with a greater-than-5% P99 regression versus F7 than the unguarded Node-join arm. If the unguarded arm has fewer than two such regressions, this guard-specific protection test is inconclusive and does not qualify as evidence for training.
4. All 12 matched trace triplets pass the integrity and completion checks.

If any condition fails, report which one failed and stop; do not tune the guard on these traces. Even a pass is development evidence, not formal evaluation.

### Fresh trace reservation and execution

After this registration, reserve 12 previously unused MapReduce development seeds and 18-minute Azure F1 windows from metadata only. Read only the first 8 KiB of result JSON files for seed/window identifiers and reservation/manifest files for seed/window identifiers. Exclude held-out seeds 7–10, all previously used or reserved seeds/windows, and all prior donor-study windows. Require at least 60 minutes between starts on the same trace row. Trace metadata may be used for eligibility; no simulator metrics, labels, or outcomes may be inspected during selection. Freeze the reservation and implementation hashes before any outcome run. The evaluation manifest remains unopened.

**Metadata-only reservation (1 Dec 2026):** the selector scanned 15,567 bounded result prefixes and 32 reservation/manifest files. It read only seed and trace-window identifiers for archived results, plus seed/window identifiers from reservation manifests. No outcome metrics, labels, or result summaries were read.

| Seed | Trace row | Offset (min) | Span (min) | Peak/mean |
|---:|---:|---:|---:|---:|
| 2000 | 144 | 2346 | 18 | 2.461 |
| 2001 | 66 | 11083 | 18 | 1.845 |
| 2002 | 153 | 5034 | 18 | 2.092 |
| 2003 | 17 | 10706 | 18 | 2.191 |
| 2004 | 65 | 10284 | 18 | 1.873 |
| 2005 | 153 | 10105 | 18 | 1.780 |
| 2006 | 29 | 408 | 18 | 1.601 |
| 2007 | 118 | 5935 | 18 | 1.542 |
| 2008 | 136 | 4096 | 18 | 2.250 |
| 2009 | 67 | 2011 | 18 | 1.639 |
| 2010 | 197 | 1453 | 18 | 1.528 |
| 2011 | 185 | 10230 | 18 | 2.407 |

The immutable local reservation is `results/host-network/f7-node-join-guard-v1/training-seed-reservation.json`. Held-out seeds 7–10 remain excluded; all selected seeds and trace windows were unused in the scanned result prefixes and manifests, with the registered 60-minute same-row gap. The source/implementation freeze must be recorded before any outcome run. No simulator result has been opened and no run has started.

### Execution-integrity deviation and correction

**Invalid execution attempt (1 Dec 2026):** all 36 cells completed, but the post-run audit found that 30/36 result files did not use the row/offset listed in the reservation; only two complete trace triplets matched their reserved window. The cause was a length mismatch: the selector reserved 18 one-minute bins, while the registered 60 s warm-up plus 900 s measurement makes `duration_s=960`, and `sebs_scenario.build` selects 16 bins. Because the segment selector's rejection loop depends on bin count, `azure_series(seed,18)` and the actual `azure_series(seed,16)` often return different rows and offsets. **None of the 36 v1 outcome results, including the two matching triplets, will be used in the registered comparison.** They remain archived locally under `results/host-network/f7-node-join-guard-v1/` for audit.

**Correction amendment (before corrected outcome runs):** preserve the same policy, arms, objective, thresholds, loads, and analysis; reserve 12 new seeds and exactly 16-bin Azure segments so metadata selection matches the scenario's 960 s duration. The new metadata scan excludes all v1 seeds and actual windows, including the invalid attempt. The corrected runner will assert row and offset against the reservation **before starting each simulation**. The correction is a trace-integrity fix only; no policy tuning or outcome-based seed selection is allowed. Corrected outcomes will be stored separately under `results/host-network/f7-node-join-guard-v2/`. The v1 freeze and results remain unchanged.

**Corrected metadata-only reservation (1 Dec 2026):** after excluding the invalid attempt, the selector scanned 15,642 bounded result prefixes and 33 reservation/manifest files. It read only seed/window identifiers and selected the exact 16 one-minute bins used by the 960 s scenario. A pre-outcome check confirmed `azure_series(seed, 16)` returns every reserved row/offset exactly. No outcomes, metrics, or labels were read.

| Seed | Trace row | Offset (min) | Used span (min) | Peak/mean |
|---:|---:|---:|---:|---:|
| 2012 | 154 | 52 | 16 | 2.240 |
| 2013 | 197 | 7488 | 16 | 2.121 |
| 2014 | 53 | 10011 | 16 | 1.790 |
| 2015 | 129 | 789 | 16 | 1.788 |
| 2016 | 150 | 6441 | 16 | 1.986 |
| 2017 | 194 | 6744 | 16 | 1.713 |
| 2018 | 53 | 8356 | 16 | 1.845 |
| 2019 | 17 | 2000 | 16 | 1.684 |
| 2020 | 153 | 3133 | 16 | 2.405 |
| 2021 | 161 | 425 | 16 | 2.097 |
| 2022 | 144 | 8732 | 16 | 1.784 |
| 2023 | 65 | 2221 | 16 | 2.317 |

The immutable corrected reservation is `results/host-network/f7-node-join-guard-v2/training-seed-reservation.json`. The original v1 reservation remains unchanged. The v2 implementation was frozen before outcomes in `results/host-network/f7-node-join-guard-v2/implementation-frozen.json` (20 source/input files); the runner checked each reserved trace row and offset before simulation.

## Corrected v2 results (analysis 2 Dec 2026)

All 36 cells completed across seeds 2012–2023. Every arm completed all workflows: 360,161/360,161 in total, with zero unfinished. All 12 triplets passed the registered arrival, initial-layout, service-draw, and reserved trace-window integrity checks. The invalid v1 outcomes remain excluded.

The guarded arm reduced per-trace P99 relative to F7 by a mean **7.57%** (paired trace-bootstrap 95% CI **2.57% to 13.21%**), but only **7/12** traces improved by at least 1%, below the registered 8/12 requirement. There were no >5% P99 regressions in either node-join arm, so the guard-specific protection comparison is inconclusive. The preregistered advance rule **failed**.

The guard rejected **14,413 of 141,238** feasible donor candidates (10.2%), but selected the exact same conversion sequence as unguarded node-join on all 12 traces: event hashes and successful-conversion lists matched, and guarded P99 was identical to unguarded P99 on every trace. The guard therefore did not alter the realized policy decisions in this study. The unguarded node-join rule—not the guard—accounts for the observed P99 improvement over F7.

| Seed | Completed/arrived | F7 P99 (s) | Node-join P99 (s) | Guard P99 (s) | Guard reduction vs F7 | Guard vetoes |
|---:|---:|---:|---:|---:|---:|---:|
| 2012 | 28,708/28,708 | 9.358 | 9.351 | 9.351 | +0.08% | 123 |
| 2013 | 30,094/30,094 | 5.985 | 6.278 | 6.278 | -4.89% | 669 |
| 2014 | 36,142/36,142 | 2.647 | 1.917 | 1.917 | +27.58% | 3,481 |
| 2015 | 28,698/28,698 | 1.688 | 1.513 | 1.513 | +10.36% | 316 |
| 2016 | 32,286/32,286 | 3.880 | 3.654 | 3.654 | +5.84% | 1,105 |
| 2017 | 31,978/31,978 | 1.775 | 1.547 | 1.547 | +12.85% | 1,535 |
| 2018 | 29,753/29,753 | 2.104 | 1.902 | 1.902 | +9.60% | 625 |
| 2019 | 28,875/28,875 | 1.409 | 1.317 | 1.317 | +6.59% | 1,771 |
| 2020 | 28,321/28,321 | 14.744 | 14.734 | 14.734 | +0.07% | 1,369 |
| 2021 | 27,621/27,621 | 4.836 | 4.844 | 4.844 | -0.15% | 551 |
| 2022 | 24,650/24,650 | 1.942 | 1.508 | 1.508 | +22.32% | 1,559 |
| 2023 | 33,035/33,035 | 11.922 | 11.844 | 11.844 | +0.65% | 1,309 |

Mean makespan, P50, cross-host MB/workflow, moves, and decision time remain diagnostics; the registered objective is P99. The local machine-readable report and full diagnostics are at `results/host-network/f7-node-join-guard-v2/registered-report.json` and `.md` (ignored local outputs).

**Decision:** stop this fixed guard and do not proceed to Graph–Set training from this evidence. The guard filtered candidates but never changed a selected action; its incremental latency benefit was zero. The node-join rule showed a promising but inconsistent development-trace P99 signal, which requires a separate, freshly preregistered study before any further model work.

## What stays open

- Whether a different, preregistered donor signal can alter selected conversions and reduce P99 regressions on fresh development traces.
- Whether the unguarded node-join P99 improvement replicates under a separate preregistered study.
- Whether either development-trace effect transfers to independent or formal-evaluation traces; formal evaluation remains closed.
