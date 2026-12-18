---
title: "When did outcome-trained Graph–Set beat both Ridge and F7?"
type: synthesis
created: 2026-12-15
updated: 2026-12-15
status: review
author: llm
---

# Graph–Set against both placement comparators

## Evidence base

This retrospective analysis uses the existing [[outcome-supervised-window-study]] and [[seven-controller-comparison]]. There are eight shared development windows per workload. Historical provenance is incomplete. The joint counts and leave-one-out diagnostic are descriptive and do not replace the registered test against Ridge. No new outcomes were collected. Run `output/data-analysis/graph_set_joint_wins.py` to reproduce the checks.

| Workload | Lower P99 than F7 | Lower than Ridge | Lower than both on same window | At least 2% lower than both |
|---|---:|---:|---:|---:|
| MapReduce | 5/8 | 3/8 | 2/8 | 1/8 |
| Video | 2/8 | 6/8 | 2/8 | 1/8 |
| ML | 2/8 | 4/8 | 2/8 | 0/8 |
| ExCamera | 4/8 | 3/8 | 3/8 | 0/8 |

MapReduce had a paired geometric-mean gain of 3.53% over Ridge. On seed 12196 Graph–Set reached 1.3160 s and Ridge reached 2.2080 s. Omitting that one seed changes the gain to a 3.34% loss. The full estimate retains all eight. The 1.14% advantage over F7 stayed positive under every single omission, with a minimum of 0.16%.

## Where a placement choice mattered

Each saved replay changes one layout and continues with F7. The earlier training collection sampled times 12, 192, 432 and 672 s. An opportunity means a tested alternative lowered full-run P99 by at least 2% versus F7 from the same state.

| Split and callback | Multiple candidates | Opportunities |
|---|---:|---:|
| Training, first | 88/96 | 29/96 |
| Training, later sampled | 44/288 | 6/288 |
| Validation, first | 32/32 | 8/32 |
| Validation, later sampled | 14/96 | 0/96 |

At the first callback in eight validation windows per workload, paired geometric-mean P99 reductions from F7 were as follows. The last column uses the best available candidate in hindsight. The validation data helped select Graph–Set's checkpoint. These are exploratory one-decision results, distinct from full-policy outcomes.

| Workload | Graph–Set | Ridge | Best available |
|---|---:|---:|---:|
| MapReduce | 0.67% | 3.94% | 4.32% |
| Video | 0.13% | 0.26% | 0.58% |
| ML | 0.01% | −0.23% | 0.08% |
| ExCamera | 0.85% | −0.10% | 1.38% |

The model trained on relative P99 changes. Checkpoint selection minimized mean seconds lost against the best candidate. Recomputing the frozen checkpoint's validation regret reproduced 0.045585 s. ExCamera accounted for 71.22% of total regret, Video 19.14%, MapReduce 9.56% and ML 0.085%. This describes the selected checkpoint. It does not show which checkpoint a relative criterion would select or establish that a different criterion would improve performance.

## What stays open

An inexpensive next check could compare the existing recipe with selection by mean relative regret, weighted equally by workload, using grouped training folds and the same candidate sets. Include Ridge and F7 on the same held-out folds. Measure first and later callbacks separately. The observed concentration of opportunities partly reflects fewer feasible alternatives later. The small gap between Ridge and hindsight on first-decision MapReduce validation states limits the case for promising a large gain there. A claim of general improvement requires independent matched runs.
