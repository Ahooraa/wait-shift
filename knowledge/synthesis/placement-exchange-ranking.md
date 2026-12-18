---
title: "Function-specific exchange ranking"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Function-specific exchange ranking

## Exploratory protocol

Use saved MapReduce banks from [[placement-risk-diagnosis]]. The hypotheses and row 33 examples came from consumed outcomes. No fresh confirmation is possible here. Compare alternatives within the same captured state, with a win at least 2% below F7 and a catastrophe at least 20% above F7. Match exactly on absolute change from the running layout in the primary analysis. A sensitivity analysis allows a difference of at most two replicas changed, counting one removal plus one addition as two units. Keep the two analyses separate.

Compare aggregate exposure with function-specific donor and recipient features. Use observable queues, instance states, nominal service times, past mover destinations and static DAG edges. Estimate removals from the running layout using idle-first removal. Exclude future events and observed candidate outcomes from features. Fit a fixed regularized pairwise logistic model on original MapReduce training rows only. Use leave-one-source-row-out training diagnostics and report original validation, early development, and later generator banks separately. Use equal weight per state when fitting and report state-averaged pair accuracy, pair and row counts. Where either class is absent, mark the comparison unavailable. The same later rows across generators provide paired checks. Report exact matching coverage, ties, and limitations. No simulations or transformer training.

## Evidence base

[[placement-risk-diagnosis]] documents the aggregate warning failure and the same-state example.

## What stays open

These reused banks cannot establish performance on independent future states.

## Results

No later bank supplied a same-state win/catastrophe pair within either size tolerance. The mover, balanced and coordinated banks each contain the same 15 states. This leaves the requested later-state ranking test unresolved.

| Bank | States with matched pairs | Pairs |
|---|---:|---:|
| Original training | 6 of 96 | 12 |
| Original validation | 0 of 8 | 0 |
| Early development | 1 of 12 | 2 |
| Later mover | 0 of 15 | 0 |
| Later balanced | 0 of 15 | 0 |
| Later coordinated | 0 of 15 | 0 |

All results are unchanged when allowing a two-unit size difference. The six training states each belong to a separate source row. Leave-one-row-out pair accuracy, with equal weight per row, was 50.0% for aggregate features, 58.3% for per-function features and 41.7% for per-node/per-function features. The original frozen Ridge scored 41.7% on those training pairs, and its own training included those rows. This last number is an in-sample diagnostic. The newly fitted models use the same fixed regularization and symmetric pair differences. The per-node model retains node indices and has limited support for generalization to other layouts.

The early development row 159 supplied two pairs. The per-node model ranked both correctly, aggregate features tied and per-function features ranked both incorrectly. One source row cannot establish a repeatable advantage.

### Closest later examples

The closest mover pair at row 33 had a ten-unit size gap. Candidate 4 reduced P99 by 7.87% and candidate 5 raised it by 91.11%. The fitted per-node score and the original Ridge both preferred candidate 4. This pair falls outside the primary and sensitivity matches. The coordinated bank's closest pair at the same row had a twenty-unit gap and its per-node score preferred the catastrophic choice. These examples provide no matched-size validation.

### Decision

Hold transformer training. Function-specific detail can represent differences lost by aggregation, but these saved banks provide no adequate later matched-size test. The next useful evidence would be paired feasible exchanges of equal change size at the same state, with different donor and recipient assignments and complete matched outcomes. No new simulations were run here. The script and tables are in `output/data-analysis/placement-exchange-ranking.py` and `output/data-analysis/placement-exchange-ranking/`.
