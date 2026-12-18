---
title: "F7 cumulative replica-release fresh development replication"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# F7 cumulative replica-release fresh development replication

## Evidence base

The saved-data development comparison in [[f7-cumulative-release-policy]] met its joint capacity/P99 gate on all three ML and all three MapReduce seeds, but not consistently on Video or ExCamera. This registration tests whether the ML and MapReduce result repeats on fresh Azure source windows. It uses the same fixed cumulative-release policy, lifecycle, metrics, and thresholds. It is a new development replication, not formal evaluation; held-out seeds 7–10 remain closed.

## Preregistration

**Registered 9 Dec 2026, after metadata-only reservation and before generating or opening any outcome for these cells.**

### Reserved traces and frozen inputs

Three matched ML/MapReduce trace pairs were reserved: seeds **5000, 5001, 5002**. The metadata-only scan read 19,077 result/metadata files and 62 reservation manifests across the repository results and local testbed-results roots. It excluded every seed found in filenames or metadata, every trace window found in metadata/manifests, same-row windows starting within 60 minutes of a used/reserved window, and held-out seeds 7–10. No performance fields or outcome values were used. The Azure source windows are 16 minutes long. Each seed is one independent trace unit per workload; the ML and MapReduce cells sharing a seed are paired on source-window metadata, not counted as independent replications of each other.

| Seed | Azure row | Offset (min) | Peak-to-mean |
|---:|---:|---:|---:|
| 5000 | 154 | 7,463 | 1.524 |
| 5001 | 107 | 1,533 | 1.932 |
| 5002 | 116 | 3,689 | 1.546 |

The reservation manifest is `results/host-network/f7-cumulative-release-v1/trace-reservation.json`. Freeze SHA-256 hashes for the manifest, policy implementation, scenario and network profiles, and runner before starting outcome cells. If a frozen input differs, stop before launch and register an amendment; do not silently substitute seeds.

### Policy (unchanged)

Use the frozen policy in `dfps/cumulative_release.py`: no more than 12 concurrent held releases, at most four new releases at each F7 scheduled re-layout, a 180-second retention term, and the same queue/past-rate safety exits, count-slack/weight/node/function ranking, feasibility checks, F7 router, request mover, lifecycle and re-layout timing. Do not tune, add features, change the thresholds, or change retention after observing any replication outcome. The 12-cell prior development batch is not pooled with the replication when deciding whether it replicates.

### Cells and matched protocol

Run all 12 cells: two workloads × three reserved seeds × {native F7, frozen cumulative-release policy}. Settings: HOST-1 profile (2 GB/s same host, 120 MB/s cross host), CAP-W2, 10 logical nodes, Azure arrivals, nominal ρ=0.5 with 300 tasks/s peak cap, 60-second warm-up, 900-second measured window, same seed-derived initial layout and keyed task-duration draws across arms. Verify the reserved Azure row/offset from scenario metadata, arrival hash, initial-layout hash, completion IDs and simulator invariants. Require native F7 to reproduce its paired result within the parity tolerances declared in the policy registration; require both arms to have identical measured arrival IDs and completed request-ID sets and no unfinished measured workflows. Invalid cells are reported and not replaced.

### Outcomes and decision rule

Primary outcome remains provisioned CAP-W2 capacity-seconds per completed measured workflow, with absolute numerator and completion count reported. The policy passes a trace only if savings are at least **5%** and its arrival-to-completion workflow P99 is **≤1.05× matched F7 P99**. A workload replicates only if at least **two of its three fresh independent traces** pass both conditions. Apply that exact rule separately to ML and MapReduce. Also report absolute mean, P50, P99 and P99 change; capacity-seconds; same-host and cross-host MB per completion; request moves; cold starts; requested and realized releases; holds, expiries, safety exits, and decision overhead. Do not use pooled workload averages to mask a workload-level failure.

Stop a cell at two hours wall time and report it as incomplete without replacement. Stop the study for a matching, event-hash, completion-ID, capacity-accounting or invariant failure. These thresholds and exclusions cannot be changed based on the fresh outcomes. No model training or formal evaluation is part of this replication.

## Results

All six matched cells completed. Each pair had identical measured arrival counts and request-ID hashes, with zero unfinished workflows; every policy cell passed both the 5% capacity-savings threshold and the 1.05 P99 guard. The replication therefore passes the preregistered two-of-three rule for **both ML and MapReduce (3/3 each)**.

| Workload | Seed | Completed | Capacity saved | F7 P99 (s) | Policy P99 (s) | P99 change | F7 → policy cold starts | F7 → policy moves | Realized releases |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ML | 5000 | 47,857 | 5.97% | 0.765 | 0.765 | 0.00% | 1 → 54 | 1 → 0 | 64 |
| ML | 5001 | 46,500 | 6.19% | 0.766 | 0.766 | ~0.00% | 0 → 52 | 1 → 3 | 64 |
| ML | 5002 | 48,924 | 5.81% | 0.766 | 0.766 | +0.01% | 0 → 56 | 2 → 0 | 64 |
| MapReduce | 5000 | 13,999 | 5.59% | 1.211 | 1.211 | ~0.00% | 5 → 58 | 77 → 76 | 64 |
| MapReduce | 5001 | 15,705 | 5.77% | 1.205 | 1.200 | −0.42% | 4 → 57 | 43 → 34 | 64 |
| MapReduce | 5002 | 13,696 | 5.53% | 1.206 | 1.213 | +0.61% | 6 → 55 | 51 → 58 | 64 |

Per-seed full-precision values and absolute provisioned capacity-seconds, mean/P50, and cross-host MB per completion are in `results/host-network/f7-cumulative-release-v1/readings.csv`; complete run records are in `cells/`. The policy incurs many more cold starts because released slots are recreated after a hold expires or its safety condition fires. This is a modeled resource-efficiency trade-off, not evidence of lower monetary or energy cost. Cross-host MB and request moves remain diagnostics; neither is an optimization target in this study.

### Decision

**Advance the capacity-efficiency result for ML and MapReduce to another fresh development study, but do not claim broad generalization.** The 3/3 repeats on each workload support the fixed rule at nominal load 0.5 only. This study does not show benefit on Video or ExCamera, at other loads, or on physical hardware. Keep the release policy frozen for any further replication; transformer training is not part of this study.

## What stays open

Whether this rule generalizes beyond these ML and MapReduce development windows, and whether it is useful for Video or ExCamera, remain unanswered. A transformer study is not justified by this replication alone; first inspect recurrence and any remaining selection gap against the frozen simple release rule.
