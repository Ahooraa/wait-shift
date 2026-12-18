---
title: "Readiness ranking of independent saved layouts"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Readiness ranking of independent saved layouts

## Evidence base

This exploratory comparison reuses the four consumed callbacks in
[[placement-progress-instrumentation]] and the independent Stage 4 bank in
[[coverage-aware-placement]]. The selection includes F7's proposal and every
distinct saved shortlist layout within two replica relocations of that
proposal. All preserve F7's per-function counts and weighted node capacity.
At these callbacks F7's proposal equals the running layout. The bank includes
alternatives even when F7 makes zero changes.

The simple forecast uses the existing progress propagator with past arrivals
and past readiness delays reconstructed from the matching native continuation.
The arrival hash is checked. Hindsight uses the next 60 seconds of native-F7
readiness at each node and function. Both add the current queue and use the same
queue-work and startup cost to rank the same layouts. The cost is the nonlinear
queue-work proxy plus cold-start cost, with ties preferring F7. It is not a
workflow P99 prediction. The reference trajectory can change after intervention.

The rankings were written before joining the saved outcome cells. The first
reconstruction used nominal delay fallbacks and was superseded by the version
with reconstructed past-only delays. The analysis is exploratory and the
callbacks were previously inspected. Each selected outcome is a full-run
arrival-to-completion P99 with one changed callback and F7 thereafter.
Matched arrival, initial layout, keyed draw and completed-cohort hashes and
native event parity were checked. No new simulations or training were run.

| Workload | Seed / callback | Layouts | F7 P99 (s) | Simple P99 (s) | Hindsight P99 (s) | Best saved P99 (s) |
|---|---|---:|---:|---:|---:|---:|
| MapReduce | 12123 / 12 | 5 | 1.355927 | 1.355927 | 1.355927 | 1.355927 |
| Video | 12114 / 4 | 9 | 47.584723 | 47.584723 | 47.521326 | 47.521326 |
| ML | 12131 / 12 | 8 | 46.643241 | 46.594779 | 46.594779 | 43.289904 |
| ExCamera | 12108 / 12 | 11 | 96.805940 | 92.837784 | 96.805940 | 92.752952 |

Video's hindsight choice improves P99 by 0.13%. Both rankings miss the
7.19% best saved ML improvement. The simple predictor improves ExCamera by
4.10%, while hindsight keeps F7. MapReduce has no improvement in this bank.
These four states cannot establish repeatability or the performance of a
policy applied at every re-layout. A forecast of native readiness can rank
layouts poorly under subsequent routing and re-layout decisions.

The decision is to hold transformer training. A small matched policy test
across additional consumed development rows could establish whether the
simple and hindsight rankings yield repeatable gains, while keeping the
two-exchange constraint and all other controller settings fixed. The
best-observed bank outcomes provide a selection ceiling for these saved
choices alone. They do not bound the full placement space.

The script `testbed/diag/rank_saved_readiness_layouts.py` has separate
`rank` and `evaluate` commands. Final outputs are in
`output/data-analysis/saved-readiness-layout-ranking-final/`.

## Post-hoc diagnosis of the ML and ExCamera winners

The cases were selected because the measured winners ranked poorly.
The diagnostic asks whether the score penalizes immediate donor pressure
while missing a subsequent change in capacity or the timing of the final
parallel input. Decompose each archived cost relative to F7 into queued
work, forecast work and startup. Check against the original scores, then
compare the two matched branches using execution locations, the next
scheduled allocation and paired workflow completion times. Stop at these
two saved banks. No rule fitting, additional branches or new traces.
Timing associations cannot establish the effect of freezing later counts.

### Why the scores miss

Both scorers sum (queued + ready) × mean service time / (replicas + 1)
over node-function pairs and add startup costs for new replicas. They
collapse six bins into one 60-second total and reuse a single demand map
across candidates. Hindsight knows where tasks became ready under F7.
It cannot see how a new placement changes subsequent routing. Neither
score includes the next scheduled packing decision or the completion
time of the last branch at a join.

Each entry below is a change from F7 in **score units**. Lower scores
win. These numbers cannot be interpreted as changes in P99 seconds.

| Workload and candidate | Current queues | Startup | Simple readiness | Simple total | Hindsight readiness | Hindsight total |
|---|---:|---:|---:|---:|---:|---:|
| ML best observed | +0.732 | +0.687 | +7.596 | +9.014 | +7.885 | +9.303 |
| ML both selectors | −1.102 | +0.687 | −6.340 | −6.756 | −6.303 | −6.718 |
| ExCamera best observed | 0 | +0.462 | +8.061 | +8.523 | +10.221 | +10.684 |
| ExCamera simple selection | 0 | +0.462 | −2.041 | −1.578 | +4.209 | +4.672 |

#### ML 12131 — the exchange enables a later change in replica counts

Both scores put the best layout last of eight. At 672 s it exchanges
one train replica on node 7 with one generate replica on node 8.
The simple readiness term charges 11.10 for losing generate on node 8
and 7.06 for losing train on node 7. It credits 10.56 for train on
node 8 and **zero** for the first generate replica on node 7. Both maps
assign zero generate demand there. The saved branches show 174 generate
starts there under the exchange against zero under F7 over [672, 732).
Starts include work routed or moved after the decision. They illustrate
redistribution and have a different definition from readiness labels.

At 732 s, before the next adjustment, the train queues were still almost
identical (4,460 F7 and 4,456 alternative). Reconstructing the allocator
at this tick reproduces both complete layouts at 736 s. Both request
45 generate and 68 train replicas. In F7, removing generate on node 3
leaves 0.10 + 0.92 = 1.02 capacity units, short of the 1.05 needed for
train. No other node has room. F7 restores generate. In the winning
branch the allocator removes generate from node 7 instead, leaving
0.73 + 0.92 = 1.65 units and fitting train. The realized counts diverge
to 46/64 versus 45/65. Counts were matched at the intervention only.

By 912 s train queues were 8,276 versus 6,514 and generate queues were
1,576 versus 2,110. All 725 requests above F7's P99 arrived after
888 s. On those same IDs, mean arrival to generate completion increased
from 12.89 to 16.99 s, while mean time from there to workflow completion
fell from 33.94 to 26.32 s. The net saving averaged 3.52 s for this
cohort. Isolating how much comes from the extra train replica would
require holding later realized counts fixed.

A post-hoc check applied F7's packing logic once to every candidate
using **only the demand and origin history known at 672 s**. It did
not advance the simulator. The preview identified all three improvements
above 5% in this bank. The threshold is descriptive. These are eight
alternatives to one decision, with no independent validation.

| Previewed generate / train | Layouts | Saved full-run P99 (s) |
|---|---:|---:|
| 46 / 64 | 5 | 46.595–46.646 |
| 47 / 64 | 2 | 44.217–44.219 |
| 45 / 65 | 1 | 43.290 |

#### ExCamera 12108 — the timing of the final input matters

All 11 packing previews give the same replica totals. The best
exchange trades a rebase replica on node 0 for reencode on node 3.
All four affected queues were empty. Hindsight charges 10.72 and
9.66 for those removals and credits 6.41 and 3.75 for the additions.
It gives F7 first place and the winner sixth. Rebase starts on node 0
actually drop from 19 to 12 and reencode starts on node 3 from 46 to 38
during the interval. The fixed demand map misses that redistribution.

The simple selector ranks the winner seventh but picks another exchange
only 0.085 s behind it. Every alternative improves on F7 by 3.22–4.19%.
Even reversing the winning exchange on the same nodes gives 92.803 s.
This case offers weak evidence for any specific exchange direction.

With 361 requests, the two order statistics interpolated for P99 change
from requests 252 and 238 to 149 and 244. Request 149 finished before
the decision. Request 252 worsens from 96.68 to 97.91 s. The histories
in [[placement-exchange-mechanisms]] show why task totals can mislead.
Times from enqueue to start include transfers after moves.

- Request 238's last reencode input (task 8) executes on node 2 after
  one move in F7 and on node 6 without a move in the alternative. The
  enqueue-to-start delay falls from 5.95 to 1.96 s. The first rebase
  enters the queue 3.93 s earlier despite slower parallel tasks 6 and 7.
  The final rebase also avoids 2.59 s of waiting. Makespan falls from
  96.99 to 90.09 s.
- Request 244 spends an extra 6.44 s waiting for task 9, which still
  finishes before task 8. The first rebase enqueues at about 734.39 s
  in both branches, beyond the forecast horizon. Task 14's delay falls
  from 2.84 to 0.42 s. Summed task delays grow from 45.51 to 48.89 s
  while workflow makespan falls from 97.81 to 94.78 s.

### Reproduction and limits

Run `python -m testbed.diag.diagnose_readiness_ranking`. The script
checks all 38 score differences, branch hashes, native and winning P99
from completed requests, and the two ML allocations after the next tick.
The ranking output directory contains `diagnosis.json` and
`packing-preview.json`. Detailed paired task histories apply to F7 and
the winner only. Previews for other candidates are calculations from the
current state, not observations of their next layout. The packing check
was added after finding the ML count change. It is an exploratory
explanation, with no training or new simulations.

## What stays open

Whether a better forecast can improve the placement score across independent
rows remains unresolved. Hindsight readiness on the native trajectory is
privileged information and is not an upper bound on achievable P99. The
saved comparison isolates one callback and cannot establish the value of
repeated placement decisions or of a graph or set transformer.
