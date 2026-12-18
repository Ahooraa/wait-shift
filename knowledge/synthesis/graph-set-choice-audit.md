---
title: "How often did the original outcome-trained Graph–Set selector choose F7?"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# How often did Graph–Set choose F7?

## Evidence base

This descriptive audit covers the original 32 Graph–Set runs in [[outcome-supervised-window-study]], reused in [[seven-controller-comparison]]. The eight development windows are shared across workloads. The audit excludes the later cross-validation experiment [[graph-set-relative-regret]]. The script `output/data-analysis/graph_set_choice_audit.py` checks the Graph–Set and F7 files against the seven-controller freeze, matches requests and verifies every logged choice against the score minimum and the corresponding applied record. The per-callback results are in `output/data-analysis/graph-set-choice-audit.json`.

F7 proposes a complete layout in the selector's own current state. Its proposal is always first. The mixed-integer solver looks for alternative assignments by minimizing a DAG transfer proxy relative to F7's proposed distribution, prioritizing locations with queued and busy work, and combining the normalized objectives. All alternatives must preserve per-function counts, respect weighted capacity and match F7's number of additions and removals from the running layout. The runner removes duplicates and checks counts after the common change limits. The graph and container-set encoders feed a scorer for each whole layout. The policy chooses the lowest predicted relative P99 change. Exact ties favor the first candidate. No tied minimum occurred with multiple candidates.

## Scheduled decisions

| Workload | Calls | Only F7 | Selected F7 with alternatives | Selected alternative | Changed running layout | Identical F7 event history |
|---|---:|---:|---:|---:|---:|---:|
| MapReduce | 128 | 41 | 50 | 37 | 88 | 0/8 |
| Video | 128 | 100 | 7 | 21 | 33 | 1/8 |
| ML | 128 | 118 | 7 | 3 | 10 | 5/8 |
| ExCamera | 144 | 125 | 1 | 18 | 30 | 1/8 |
| Total | 528 | 384 | 65 | 79 | 161 | 7/32 |

Of the 384 calls offering only F7, 367 left the running layout unchanged. The other 17 changed it. All 144 calls with multiple candidates changed the running layout. In 79/144 (54.9%) Graph–Set chose an alternative. The seven runs that never chose an alternative had identical event hashes and P99 to native F7. Among the 25 runs choosing an alternative at least once, Graph–Set had lower P99 in 13, equal P99 in one and higher P99 in 11. These are descriptive cases. Later F7 proposals depend on the state reached by the Graph–Set controller.

## Which alternatives?

All first callbacks at 12 seconds offered the four distinct candidates, so their identities are recoverable from the archived order.

| Workload | F7 | Locality | Pressure | Combined |
|---|---:|---:|---:|---:|
| MapReduce | 5 | 0 | 2 | 1 |
| Video | 1 | 3 | 1 | 3 |
| ML | 6 | 0 | 0 | 2 |
| ExCamera | 1 | 2 | 2 | 3 |
| Total | 13 | 5 | 5 | 9 |

## What stays open

Across all times, 39 calls had four candidates. The 25 alternative selections there comprised eight locality, seven pressure and ten combined. The remaining 54 alternative selections were in smaller lists. Logs retain compacted indices and scores without the layout matrices or source mappings. The exact generator objective of those 54 choices cannot be recovered reliably from the indices. One MapReduce cell had the documented solver repair. The selector and decision logs are the basis for this audit. No simulator rerun was used. The result cannot attribute the P99 difference to individual choices or establish that a learned selector outperforms a simple rule.
