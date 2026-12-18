---
title: "Outcome-supervised Graph–Set seven-controller comparison"
type: synthesis
created: 2026-12-15
updated: 2026-12-15
status: review
author: llm
---

# Seven-controller comparison

## Evidence base

Extend [[outcome-supervised-window-study]] with native Heu, CLU (κ=1.5 with replanning), RL (existing checkpoint), and corrected DFPS B* (4 s replacement). Reuse the frozen Graph–Set, Ridge and F7 results. No retraining or tuning. All four workloads and the same eight development windows, HOST-1, CAP-W2, 10 nodes, medium demand. Match external arrivals, infrastructure, keyed service sampler, measurement window and completed request IDs. Baselines retain their own lifecycle and scheduling. The 128 additional cells are paired with the 96 existing cells. Historical source provenance is limited and source windows are shared across workloads. Results remain development evidence.

Primary metric is arrival-to-completion workflow P99 in seconds. Report paired per-trace changes, geometric mean ratios and arithmetic mean seconds separately per workload. Report completion counts, moves and cross-host MB per completion. Report every regression and failures without substitution. No success claim across workloads from pooled traces. Freeze code, checkpoint and input hashes before launching. Reused evaluation outcomes are already consumed.

## What stays open

Native baseline mechanisms differ from F7 and Graph–Set, so system-level differences cannot isolate transformer effects. Ridge and the prior score ablation provide complementary comparisons.

## Results

All 128 new baseline cells completed. Together with 96 saved cells, all 32 workload/window cases matched arrival and completed-request hashes. The per-trace table is in `results/host-network/seven-controller-v1/per-trace.csv`.

| Workload | Graph–Set P99 s | F7 | Ridge | Heu | CLU | RL | B* |
|---|---:|---:|---:|---:|---:|---:|---:|
| MapReduce | 1.2417 | 1.2575 | 1.3178 | 2.4812 | 2.8505 | 2.7940 | 6.5047 |
| Video | 30.2093 | 29.8740 | 30.2231 | 36.1302 | 43.0836 | 39.8640 | 66.4170 |
| ML | 0.7760 | 0.7765 | 0.7731 | 2.4061 | 1.2886 | 3.3848 | 8.1001 |
| ExCamera | 85.5693 | 85.7210 | 85.4471 | 128.3641 | 117.0429 | 98.1490 | 131.4288 |

Values are arithmetic means of per-window P99. Graph–Set beats F7 on 5/8 MapReduce, 2/8 Video, 2/8 ML and 4/8 ExCamera windows by strict sign. Paired geometric P99 reductions versus F7 are 1.14%, −0.81%, 0.07% and 0.31% respectively. It beats B* on all 32 cases, and Heu, CLU and RL on every case except four ExCamera cases against Heu. The prior 6/8 Graph–Set-versus-Ridge recurrence criterion remains unmet on MapReduce.

The initial batch attempt exposed a missing resource tracking flag; no result from it was accepted. The corrected runner was frozen before restarting. These reused development windows have incomplete historical provenance.
