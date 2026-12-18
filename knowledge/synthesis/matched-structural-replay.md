---
title: "Structural scores on broad matched exchanges"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Structural scores on broad matched exchanges

## Protocol

The user authorized replaying the corrected generator on the six states in [[matched-exchange-audit]]. The frozen registration in `results/host-network/outcome-window-study/matched-structural-replay-v1/registration.json` records the inputs, three alternatives per state and code hashes. Each group matches change from the live layout and distance from F7. The F7 choice is included in each selection. Full-run P99 is measured with the same arrival, service-draw and completed-request hashes. A win is at least 2% lower than F7, a harm at least 5% higher and a catastrophe at least 20% higher.

The fixed scores use function queues and nominal work, DAG edge volumes, and node and physical-host replica shares. Lower scores are preferred, with ties going to F7. Queue pressure sums local work per replica. Downstream pressure weights local child work per replica by the parent function's node share and edge volume. Node and host mismatch measure differences between producer and consumer replica shares. Host uncovered measures producer share on hosts with no consumer capacity. Capacity concentration sums squared node shares. These are proxies for routing and future congestion. They exclude future observations.

## Evidence base

All 24 replays finished with matching controls, arrivals, service draws and complete cohorts. Six F7 controls reproduced the saved event hash and P99. The 18 alternatives yielded six wins on four states, six harms and four catastrophes. The results are exploratory and cover MapReduce only. Source provenance remains limited.

| Source row | F7 P99 (s) | Alternative 1 ΔP99 | Alternative 2 ΔP99 | Alternative 3 ΔP99 |
|---|---:|---:|---:|---:|
| 2 | 1.1692 | −0.03% | +1.10% | +19.74% |
| 7 | 1.2277 | +0.23% | −1.00% | +3.27% |
| 8 | 1.2995 | +36.77% | −4.04% | +273.59% |
| 12 | 1.1965 | +8.54% | −1.85% | −2.35% |
| 14 | 1.2123 | −2.79% | +103.45% | −3.27% |
| 15 | 1.2663 | +26.40% | −4.20% | −4.05% |

| Score | Win/catastrophe pair accuracy | Full-bank choices |
|---|---:|---|
| Function queue pressure | 50.0% | F7 on 6/6 |
| Downstream pressure | 58.3% | 1 win, 1 catastrophe, F7 on 4/6 |
| Node mismatch | 66.7% | F7 on 6/6 |
| Physical-host mismatch | 33.3% | F7 on 6/6 |
| Host uncovered | 0.0% | F7 on 6/6 |
| Capacity concentration | 66.7% | F7 on 6/6 |

Pair accuracy averages within each row and gives rows equal weight. Only three rows contain win/catastrophe pairs. The many pairs share layouts and do not provide independent observations. The downstream scorer's one win was −4.20% and its one catastrophe +36.77%. The row-weighted geometric mean P99 rose 4.61%. A hindsight choice among the three alternatives and F7 lowered geometric mean P99 by 2.49%.

Function and edge measurements are in `function-detail.csv` and `edge-detail.csv` alongside the outcome and selection tables. For example, on row 14 alternatives 2 and 3 both move 77 replicas relative to F7 and both concentrate shuffle on one host. Their P99 changes are +103.45% and −3.27%. The host mismatch score favors the harmful alternative of those two. The measurements do not identify a causal mechanism for that difference. Four states have no queued tasks at the callback, limiting the queue-based scores.

## What stays open

The broad generator exposes useful alternatives and serious losses. These fixed structural scores do not reliably select them. Later routing, moves and re-layouts remain active. Their individual effects are unmeasured. Keep Graph–Set training on hold. The six reused states cannot establish generalization across workloads or fresh source rows.

Run `python -m testbed.diag.matched_structural_replay summary` and `python -m testbed.diag.matched_structural_detail` to reproduce the saved tables. The frozen registration and replay outputs remain in the results directory above.
