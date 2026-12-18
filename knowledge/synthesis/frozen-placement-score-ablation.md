---
title: "Frozen placement scores across four SeBS workflows"
type: synthesis
created: 2026-12-11
updated: 2026-12-12
status: review
author: llm
---

# Frozen placement score comparison

## Registration before outcomes

MapReduce is primary. Video is the planned replication. ML and ExCamera each receive the identical evaluation. Each workload runs separately. The independent unit within a workload is an Azure development trace. The same four source windows are used across workloads. Four traces × four workflows × six arms gives 96 simulator cells.

Reserve the first four unused seeds starting at 11000 with four distinct Azure F1 development rows and 18-minute source windows. Keep at least 60 minutes from previously used or reserved starts on the same row. Use trace identifiers, reservation manifests and historical metadata only. Exclude seeds 1–10. Require the previous 1.5–2.5 peak/mean selection range over the full 18 minutes and the first 16. Use the existing medium-demand arrival generator, HOST-1, CAP-W2, 10 logical nodes, nominal load 0.5 and 300 tasks/s peak cap. Use 180 s warmup for ExCamera and 60 s otherwise, then 900 s of measured arrivals. Preflight freezes input hashes, both checkpoints, code, windows, and protocol before the first outcome.

Compare the frozen complete-layout Graph–Set allocator with its raw function/node scores on and with every raw score set to zero. Retain the same deterministic tie order, reconciliation, two-move/500-state repair, locality, retention, leftover fill and safety fallback in both arms. Every use of model scores, including repair ranking, receives the same ablation. Online sizing, router, mover and lifecycle are active in both arms. Record realized counts to expose any trajectory-dependent divergence. F7 uses its native frozen7 configuration. Heu, CLU (κ=1.5, ready-time replanning) and RL use their native on-demand lifecycle and existing checkpoint where applicable. Independent baselines start empty. All six receive the same cluster, arrivals, and keyed task-duration function. The three provisioned arms start with the same layout.

Primary endpoint is P99 in seconds from workflow arrival. A workload meets the 5% development tolerance if the geometric mean of the four paired on/F7 P99 ratios is ≤1.05. Also report each individual ratio and exceedance. Across-workload success requires all four workload gates to pass. Report an incremental learned-score benefit for a workload only if on/off geometric mean ≤0.99 and on has lower P99 on at least 3/4 traces. The 1% minimum and recurrence rule are study design choices. Apply separately from the F7 tolerance. Show F7, Heu, CLU and RL in absolute seconds with all per-seed values available. Report mean/P50, completed and unfinished counts, moves, cross-physical-host MB per completion, cold starts, allocation wall time, count reductions and fallback use. Simulator makespan excludes implementation wall time. These descriptive gates do not establish population non-inferiority or generalization to unseen DAG families.

Freeze all policies. Stop a cell at 45 minutes. Keep errors and unfinished cohorts visible without substitution. Withhold a workload gate when a required comparison lacks a complete valid quartet. Do not rank incomplete outcomes. Check hashes, measured arrivals and completion counts. A launch or capture failure may be retried on identical inputs with a documented cause. No training or tuning. Stage B is outside this comparison.

## Evidence base

[[learned-placement-engine]] documents the frozen head, reconciled allocator, two-seed sensitivity results and earlier baseline comparison. This study tests the contribution of the scores with the rest of the allocator shared.

## What stays open

Performance outside the four named workflows, single nominal load and ten-node HOST-1 simulator requires separate evidence.

Reserved seeds 11001, 11002, 11003 and 11005. The respective (Azure row, start minute) pairs are (128, 2007), (77, 4667), (131, 4426) and (58, 3886). The archive scan covered 19,768 metadata files and excluded 572 seed identifiers. Score-off executes the same forward pass and zeros the entire output matrix before the allocator reads it, including during packing repair. Timing therefore measures both arms with inference enabled.

## Results (12 December 2026)

All 96 registered cells completed. Every cell passed its frozen-input hash and completion checks; all six arms completed the same request cohort for each workload/seed pair, with zero unfinished requests. The on/off arms matched initial-layout, arrival-stream and keyed service-draw hashes. Their scheduled decision times also matched. No cell was substituted or dropped.

| Workload | Learned on P99 (s) | Learned off P99 (s) | F7 P99 (s) | Heu P99 (s) | CLU P99 (s) | RL P99 (s) | On/F7 geometric change | On/off geometric change | Registered result |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| MapReduce | 1.1837 | 1.8239 | 1.2123 | 2.6679 | 2.0093 | 2.8133 | −2.39% | −30.27% | F7 tolerance passes; score-benefit gate passes |
| Video | 31.3050 | 31.3830 | 30.4537 | 42.0079 | 41.7262 | 39.1717 | +2.35% | −0.17% | F7 tolerance passes; score-benefit gate fails |
| ML | 0.7791 | 0.7785 | 0.7739 | 2.6086 | 1.1116 | 3.3588 | +0.67% | +0.07% | F7 tolerance passes; score-benefit gate fails |
| ExCamera | 93.3885 | 93.3982 | 89.3117 | 125.8498 | 108.6443 | 99.2151 | +4.65% | −0.01% | F7 tolerance passes; score-benefit gate fails |

P99 values in this table are arithmetic means of the four trace P99s. The registered F7 comparison is the geometric mean of paired per-trace ratios. All four workload-level F7 gates pass. Individual traces still matter: learned-on exceeds F7 by more than 5% on one of four Video traces and two of four ExCamera traces; the registered gate tolerates these because their workload-level geometric means remain within 5%. The complete per-trace results, makespan metrics, completion counts, moves, cold starts, cross-host MB/completion and allocator diagnostics are in [the generated report](../../output/data-analysis/frozen-placement-scores.md).

The learned score adds a repeatable P99 improvement only for MapReduce under the registered rule: its geometric-mean on/off change is −30.27%, with lower P99 on three of four traces. The gains are concentrated in seeds 11003 and 11005 (−40.57% and −59.32%); seed 11001 is effectively tied (+0.01%), and seed 11002 improves by 2.22%. This is promising for MapReduce, but the gains are uneven across traces. For Video, ML and ExCamera, the learned scores do not improve on the same allocator with scores zeroed. Thus, the experiment does not show a general learned-score contribution across workflows, even though the complete learned allocator remains within the registered 5% F7 tolerance for all four workloads.

The score-on allocator's mean P99 is lower than Heu, CLU and RL in all four workloads, but it does not beat F7 in every workload. F7 has lower mean P99 for Video, ML and ExCamera; the learned allocator is lower for MapReduce. Cross-host MB/completion is also higher for learned-on than F7 in all four workloads (MapReduce 0.0148 vs 0.0032; Video 14.4885 vs 4.0946; ML 0.6118 vs 0.3391; ExCamera 9.4919 vs 5.8658). It therefore provides no locality benefit in this P99-focused comparison.

The on/off layouts differed at all 16 scheduled decisions in every MapReduce trace, while their per-function replica counts matched at every decision. This isolates the observed MapReduce score effect to the learned placement scores' node choices rather than a count change. Mean allocator time was 10.53–11.49 ms per scheduled decision on MapReduce; across all workloads it ranged from 9.83 to 41.59 ms. No model or decision rule was tuned after these outcomes. These are development results on four reserved traces per workflow, one load and one cluster size, not formal evaluation or evidence of generalization to unseen workflows.

### Component-attribution clarification

The Graph–Set branch was inserted at F7's scheduled re-layout hook, but the comparison with F7 is not a pure one-module replacement for every workload. Both start from the same F7 initial layout and retain F7's re-layout clock, base forecast/sizing formula, churn limit, queue-aware routing, request mover and lifecycle. F7 alone uses its native affinity placement and shortfall-first fill. Graph–Set instead scores function/node placements, then uses its own feasibility count reconciliation, locality retention, bounded repair and leftover fill before the common churn limit. The realized per-function counts match F7 at all 16 decisions in MapReduce, but differ at all 16 decisions in Video and ML and all 18 in ExCamera. Therefore, the Graph–Set-versus-F7 P99 differences in those three workloads may include count-handling effects as well as node placement.

The score-on/off comparison is the stronger attribution test: both use the same Graph–Set allocator, and score-off only zeros its output scores. Full layouts differ at all 16 decisions in MapReduce and Video, at 3–5 of 16 decisions in ML, and at 0–13 of 18 in ExCamera. Per-function counts match between on/off in every trace except ExCamera seed 11005, where they differ at 9 of 18 decisions after the closed-loop trajectories diverge. Thus, the MapReduce on/off result cleanly reflects different node choices at equal counts; the other workload on/off results show that changing placements did not produce a material P99 gain under this test.

### Saved-data diagnosis for the outcome-supervised follow-up

The 30.27% MapReduce geometric-mean score-on/off gain is concentrated in seeds 11003 and 11005: their geometric-mean reduction is 50.83%. Seeds 11001 and 11002 together show only 1.11%; seed 11001 is effectively tied and seed 11002 improves by 2.22%. Counts match across score-on/off at every MapReduce re-layout and match the F7 target schedule; node layouts differ at all 16 decisions in each trace. Thus the large changes are attributable to placement choices in those two saved traces, but four traces do not establish that the gain recurs generally.

The archived imitation training record contains aggregate loss for 36 training and 12 validation examples, not trace-level teacher disagreement or model-score accuracy on seeds 11001–11005. The frozen per-run decision logs do not save the model's per-candidate score vectors. Therefore whether the two large-gain traces were also the traces where the imitation checkpoint was weakest is **not answerable from saved data**. The result is not evidence that the score-off branch changed replica counts, nor is the on/off effect itself an outcome-supervised learning result. The preregistered [[outcome-supervised-layout-selector]] directly tests candidates using paired P99 outcomes and has fixed per-decision F7 counts.
