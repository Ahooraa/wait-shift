---
title: "Decision-time placement risk features"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Decision-time placement risk features

## Method

Compare the prior logistic risk classifier with one adding static DAG reachability weighted by queued work, candidate replica removals and additions, host coverage loss and change size. All inputs precede the decision. These are proxies for donor exposure and future movement. Actual future placement persistence and routing cannot be observed at the decision. The saved mover-history study has prior events on a separate bank, without candidate-specific future events.

Use the same original MapReduce training, validation and later development banks as [[placement-harm-feasibility]]. Fit standardized logistic regression with C=0.1, equal bank weights and leave-one-source-row-out training diagnostics. Evaluate fixed 0.5 vetoes of the original Ridge selection.

## Results

| Split | Harm AUROC before / after | Severe AUROC before / after |
|---|---:|---:|
| Training, row-held-out | 0.615 / 0.618 | 0.582 / 0.556 |
| Original validation | 0.253 / 0.663 | 0.478 / 0.391 |
| Later development | 0.526 / 0.811 | 0.489 / 0.748 |

On the later development bank the augmented 5% classifier rejected three harmful alternatives and no ≥2% useful alternatives at 0.5. Guarded Ridge improved from −0.35% to +2.48% geometric P99 reduction versus F7. The severe classifier at 0.5 also rejected three harmful alternatives and no useful ones. The original validation 5% classifier rejected one harm. Training out-of-fold separation barely changed.

## Decision

The added features show a promising but unstable exploratory signal. The later bank contains 11 source rows with alternatives, including four with ≥5% harms and three with ≥20% harms. Candidate outcomes within rows are dependent. Feature design used previously inspected results and source provenance is limited. Validate a frozen rule on separate rows before training a transformer risk head. No future-event features or new simulations were used.

## Evidence base

[[placement-harm-feasibility]] supplies the baseline. [[placement-exchange-mechanisms]] motivates downstream exposure. Outputs are under `output/data-analysis/placement-risk-features/`.
