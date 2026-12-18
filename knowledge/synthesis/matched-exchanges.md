---
title: "Matched placement exchanges"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Matched placement exchanges

## Protocol

Follow [[placement-exchange-ranking]] with six consumed MapReduce development states, the first two saved seeds per demand level. The frozen registration in `results/host-network/outcome-window-study/matched-exchanges-v1/registration.json` specifies layouts and hashes before replay. Generate two disjoint feasible swaps from F7 and select three layouts spanning donor exposure, with equal absolute change from the running layout. Preserve function counts, node capacity and coverage. Match arrivals, keyed service draws and complete request IDs. Verify the F7 event hash and P99 against the archived control. Compare full-run P99 with F7 and within-state feature ordering, counting ties as half. No transformer training.

## Evidence base

[[placement-exchange-ranking]] documents the prior shortage of matched pairs.

## What stays open

These are reused development states with limited historical provenance. The generated exchanges are matched to each other on change size. Their size can differ from F7.

## Results and decision

All six states and 24 replays completed. Each F7 control reproduced its archived event hash and P99, and all four branches matched on arrival, service-draw and completed-request hashes. The 18 alternatives used two disjoint swaps and matched on absolute change from the running layout within each state. Five states had eight units of change versus zero for F7, and row 12 had 92 for both. Units count additions and removals separately. The collection used 1,105.5 CPU seconds.

No alternative improved P99 by 2% or more. The best improvement was 0.53% on row 12. One alternative on row 14 worsened P99 by 5.69%. The largest regression was below the 20% catastrophe threshold. Consequently there were zero strict win/catastrophe pairs and the requested discrimination remains unmeasured.

As a secondary descriptive check, three pairs across two rows differed by at least 2 percentage points of F7 P99. The aggregate score ordered all three correctly, the per-function score none, the node/function score averaged 50% by row, and Ridge none. The pairs include two comparisons against the same candidate on row 14. They provide no independent evidence of a winning scorer. The previous pairwise models were fitted on prior training rows only. The new outcomes were not used for fitting.

Hold Graph–Set training. The small swaps sampled here yielded little material upside. Larger or different feasible exchanges could behave differently. The result applies to this generator and these six consumed rows. The frozen layouts and outputs are in `results/host-network/outcome-window-study/matched-exchanges-v1/`. The collection and analysis scripts are in `testbed/diag/matched_exchange_study.py` and `testbed/diag/analyze_matched_exchanges.py`.
