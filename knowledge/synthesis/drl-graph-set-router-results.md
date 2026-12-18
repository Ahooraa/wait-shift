---
title: "Bounded Graph–Set DRL router development results"
type: synthesis
created: 2026-12-07
updated: 2026-12-07
status: review
author: llm
---

# Bounded Graph–Set DRL router development results

## Result

The registered zero-initialized parity gate passed. The frozen PPO Graph–Set router then **failed the registered P99-improvement gate** on the three MapReduce development-check traces. It stayed within 5% of F7 and within the move limits, but its geometric-mean P99 improvement over completion-time routing was only 0.38%, below the required 3%.

This is a stop decision for this frozen router and training recipe. The three development traces are now consumed; they must not be used to tune another checkpoint or decision rule.

## Registered setup and integrity

- Application: SeBS-Flow MapReduce (`660.map-reduce`), Azure arrivals, registered CAP-W2 and HOST-1 simulator settings.
- Training seeds: 4000–4002. Separate development-check seeds: 4003–4005. Held-out seeds 7–10 remained closed.
- The model replaced only F7's route choice at the existing root and late-binding points. F7 sizing, initial layout, re-layout, lifecycle, request moves and queue handling remained active. There was no F7 routing fallback.
- The learned correction head was initialized to zero. On the prior parity trace, the model reproduced every route choice, all metrics, and the full-run event hash on ML and MapReduce.
- Training completed and wrote its checkpoint and freeze manifest before a final-status print raised a `TypeError` (`flush=True` was supplied to JSON serialization). The checkpoint hash, source hashes and reservation hash were subsequently verified by the evaluation gate; the reporting error did not affect training or evaluation results.
- The frozen evaluation verified matching arrivals and initial layouts across F7, completion-time and DRL for every seed, and equal completed request IDs/counts within each triplet.

### Zero-initialized parity

| Workload | Route decisions matched | Completed / arrived | Event hash |
|---|---:|---:|---|
| ML, seed 1307 | 281,946 / 281,946 | 92,768 / 92,768 | exact match |
| MapReduce, seed 1307 | 313,857 / 313,857 | 34,409 / 34,409 | exact match |

The zero-head scorer took 0.745 ms mean / 1.090 ms P95 per decision on ML, and 0.733 ms mean / 1.070 ms P95 on MapReduce.

## Frozen development results

Metrics are absolute seconds from workflow arrival. Each triplet used the same arrivals and initial layout; every arrived workflow completed.

| Seed | System | Mean | P50 | P99 | Completed | Request moves |
|---:|---|---:|---:|---:|---:|---:|
| 4003 | F7 | 1.0451 | 1.0094 | 1.8231 | 25,723 | 305 |
| 4003 | Completion-time | 1.0481 | 1.0108 | 1.7930 | 25,723 | 355 |
| 4003 | Frozen DRL | 1.0511 | 1.0120 | 1.7902 | 25,723 | 383 |
| 4004 | F7 | 1.0334 | 1.0106 | 1.6513 | 24,060 | 271 |
| 4004 | Completion-time | 1.0394 | 1.0116 | 1.7292 | 24,060 | 343 |
| 4004 | Frozen DRL | 1.0409 | 1.0127 | 1.6986 | 24,060 | 359 |
| 4005 | F7 | 1.0275 | 1.0104 | 1.4649 | 28,380 | 341 |
| 4005 | Completion-time | 1.0305 | 1.0115 | 1.4892 | 28,380 | 378 |
| 4005 | Frozen DRL | 1.0312 | 1.0121 | 1.5010 | 28,380 | 379 |

| Registered aggregate gate | Result | Pass? |
|---|---:|---|
| Geometric-mean DRL P99 / completion-time P99 | 0.9962 (0.38% lower) | **No**; required ≤0.97 and lower on ≥2/3 seeds |
| Geometric-mean DRL P99 / F7 P99 | 1.0115 (1.15% higher) | Yes; required ≤1.05 |
| Total moves, DRL / completion-time | 1,121 / 1,076 = 1.0423 | Yes; required ≤1.10 |
| Worst per-seed move ratio | 1.0789 | Yes; required ≤1.25 |

DRL P99 was lower than completion-time on seeds 4003 and 4004, but higher on 4005. The gains were small and did not reach the registered threshold. DRL was about 1.2% worse than F7 by geometric-mean P99, while remaining inside the registered 5% band.

## Decision

**STOP this frozen development recipe.** The model passed implementation parity and remained near F7, but it did not show a material P99 gain over completion-time routing. Do not tune against seeds 4003–4005. A new attempt needs a new preregistration and fresh, disjoint training and development traces.

These results concern one MapReduce development study; they do not establish that Graph–Set routing cannot help other workloads or with a different registered learning objective.

## Evidence base

Protocol and frozen gates: [[drl-graph-set-router]]. Raw reservation, parity, training, freeze and development records are under the ignored directory `results/host-network/drl-graph-set-router-v1/`.

## What stays open

Whether a separately designed Graph–Set decision can produce a material improvement over a strong deterministic route score without increasing request moves. The present consumed development results cannot answer that next question.
