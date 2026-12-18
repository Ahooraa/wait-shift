---
title: "Why the exchange scorer misses winning layouts"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Why the exchange scorer misses winning layouts

## Evidence base

Exploratory decomposition of [[exchange-scorer-comparison]], based on the same 29 previously examined states and 348 shortlisted candidate records. The deterministic script `testbed/diag/exchange_score_diagnosis.py` reconstructs queue, incoming, busy-work, downstream, startup and busy-donor terms and asserts their sum matches the frozen scorer. The saved per-candidate components and sensitivity analyses are in `output/data-analysis/exchange-scorer/component-diagnosis.json`. Scores are heuristic work-based units, not P99 seconds. Components and label differences are paired within the same state. Twelve candidates per state are dependent and do not constitute independent traces.

Among ten states containing a ≥2% P99 gain against F7, the incoming term assigned a larger cost to the best candidate than to the chosen candidate in 10/10. The downstream term did so in 9/10. Queue cost penalized the winner in 2/10, favored it in 4/10, and was identical in 4/10. The startup term penalized it in 9/10, while busy-donor cost penalized it in 4/10, favored it in 2/10, and was equal in 4/10. These are descriptive associations with the chosen candidates, not causal proof. Incoming work is allocated proportional to the current layout. The downstream term is a weighted copy of the same queue, incoming, and busy load costs, so the two terms are related and cannot be treated as independent measurements of downstream effects.

| State | Selected P99 | Best P99 | Best candidate score rank among 12 | Score difference best minus selected | Incoming term difference | Downstream term difference |
|---|---:|---:|---:|---:|---:|---:|
| MR 12108 | 1.2666 s | 1.2195 s | 7 | +7.32 | +4.85 | +1.76 |
| MR 12127 | 2.6710 s | 2.3964 s | 12 | +33.01 | +15.74 | +17.60 |
| ML 12131 | 46.6323 s | 43.2899 s | 12 | +25.75 | +14.81 | +8.49 |
| ExCamera 12108 | 96.8059 s | 92.7530 s | 8 | +28.79 | +13.46 | +14.16 |

For MR 12127, the observed queued-work term favored the better layout by 0.058 score units, but the incoming and downstream penalties together added 33.34 units. Startup cost was nearly equal and the busy-donor term favored the better candidate by 0.26 units. The sum remains sensitive to nominal rates and chosen constants, so no units-to-P99 conversion is justified. The allocator did avoid some bad choices. In MR 12123, its chosen near-F7 layout scored 769.60 compared with 792.37 for the harmful coverage layout, whose P99 was 1.5539 versus 1.3561 seconds. Thus a change that makes the rule more willing to move can also expose harms.

Dropping one score component at a time without refitting changed 0/29 choices for queue, 6/29 for incoming, 0/29 for busy work, 3/29 for downstream, 5/29 for startup and 5/29 for busy-donor. None of the six ablations selected a ≥2% win in any workload. Dropping incoming selected one ≥2% harm in MapReduce. These are retrospective sensitivity checks, not candidate rules suitable for prospective use. They do not prove that incoming demand should be ignored. The same-host 0.5 credit is also a fixed approximation and was not ablated here.

## What stays open

The score weights 60 seconds of forecast work and then adds a second downstream-weighted version of it. It lacks task-level route destinations, movable incoming work, execution readiness, and time-dependent replica availability. Changing a term or coefficient on these consumed cases risks fitting noise. An improved decision-time baseline should estimate demand at nodes using route-aware observations and recent queue/move history, count only credible same-host alternatives, model which busy donor replicas remain available during startup, and compare estimated queue and capacity changes through a fixed short horizon. Preserve the independent keep/anchor action and feasibility checks. Measure calibration against task starts and queue trajectories first, then test choices against matched full-run P99 and donor harm across four workloads. Use source-row-separated, newly documented development states when available. Compare the richer features with a simple baseline before training graph and set transformers. The current record does not establish that the proposed features will improve the scorer or that the transformer will outperform simpler models.
