---
title: "Results: Cluster-Bottleneck Gate for Node-Join Conversion"
type: synthesis
created: 2026-12-02
updated: 2026-12-02
status: review
author: llm
---

# Results: cluster-bottleneck gate for node-join conversion

## Evidence base

Protocol and frozen thresholds: [[f7-node-join-bottleneck-gate]]. The result files are in the local, ignored directory `results/host-network/f7-node-join-bottleneck-v1/`; the formal-evaluation manifest was not opened.

All 36 registered cells finished on the 12 reserved traces. Every triplet matched its reserved Azure row/offset, arrival hash, initial-layout hash, and keyed service-draw hash. All 359,887 workflows completed; there were no unfinished workflows or failed cells.

## Primary result

The gated node-join policy reduced the mean paired per-trace relative workflow-P99 by **10.44%** versus F7 (paired trace-bootstrap 95% CI **4.71% to 16.71%**). It improved P99 by at least 1% on **9/12** traces and made **100** conversions on all 12 traces. The registered advance rule therefore **passed**.

The unchanged node-join policy reduced mean paired per-trace P99 by **11.52%** (95% CI **1.63% to 21.35%**) and improved by at least 1% on **8/12** traces. The gated policy did **not** show an incremental advantage over it: gated-versus-ungated mean paired relative reduction was **−4.05%** (95% CI **−14.18% to 5.76%**, includes zero). Thus this test supports the simple gate as a viable development rule versus F7, but does not establish that gating is better than the existing node-join rule.

The gate checked **193,469** opportunities and passed **9,810 (5.1%)**. It made 100 conversions versus 300 for unguarded node-join. Mean gate computation was **0.216 ms** per check.

## Absolute per-trace P99

Values are arrival-to-completion workflow P99 in seconds. All listed workflows completed.

| Seed | Completed/arrived | F7 | Node-join | Gated node-join | Gated reduction vs F7 |
|---:|---:|---:|---:|---:|---:|
| 2100 | 21,417/21,417 | 2.115 | 1.500 | 1.500 | +29.07% |
| 2101 | 29,602/29,602 | 1.681 | 1.583 | 1.664 | +1.02% |
| 2102 | 34,805/34,805 | 2.076 | 1.349 | 1.525 | +26.54% |
| 2103 | 31,304/31,304 | 2.241 | 1.626 | 2.089 | +6.77% |
| 2104 | 34,149/34,149 | 9.599 | 8.794 | 8.638 | +10.01% |
| 2105 | 27,094/27,094 | 1.595 | 1.670 | 1.595 | +0.02% |
| 2106 | 25,215/25,215 | 14.283 | 14.492 | 14.283 | +0.00% |
| 2107 | 26,394/26,394 | 1.744 | 1.305 | 1.317 | +24.50% |
| 2108 | 34,953/34,953 | 2.412 | 3.014 | 1.980 | +17.88% |
| 2109 | 32,686/32,686 | 1.592 | 1.533 | 1.549 | +2.73% |
| 2110 | 28,590/28,590 | 1.365 | 1.354 | 1.363 | +0.14% |
| 2111 | 33,678/33,678 | 2.076 | 1.372 | 1.939 | +6.58% |

Across traces, the arithmetic mean of per-trace P99 values was **3.565 s** for F7, **3.299 s** for node-join, and **3.287 s** for gated node-join. These are averages of 12 trace-level P99s, not a pooled request-level P99.

Diagnostic mean makespan was 1.406 s (F7), 1.343 s (node-join), and 1.343 s (gated); mean P50 was 1.030 s, 1.008 s, and 1.014 s, respectively. Mean cross-host traffic was 0.01160, 0.01211, and 0.01192 MB per completed workflow, respectively; neither conversion policy reduced this diagnostic against F7.

## Consistency and limits

There were no gated P99 regressions versus F7; unguarded node-join had three traces with any regression, including one greater than 5%. The preregistered guard-protection comparison is nevertheless **inconclusive** because unguarded node-join had fewer than two severe regressions, as specified in advance. The gate also did not improve the preregistered paired relative P99 metric over unguarded node-join.

This is a positive development result for MapReduce at the registered Azure/HOST-1 load, not a general or confirmatory claim. The gate is a simple heuristic; this study does not show that a Graph–Set model adds value. Keep the gate frozen. Before training, the next useful step is a one-time replication on a new, disjoint development trace set with the same rule and thresholds; only then compare a learned ranker against this fixed gate if repeatable selection headroom remains. Keep formal-evaluation traces closed.

## What stays open

- Whether the gated policy's 9/12 consistency and zero observed regressions replicate on a new development split.
- Whether any learned policy can improve on the fixed gate without sacrificing its tail protection.
- Whether the result transfers to other workloads, loads, or live emulation.
