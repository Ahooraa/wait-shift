# Congestion-aware placement headroom

Development study on consumed training rows, registered before new replays.
For each workload select the first three distinct source rows with a positive
total queued-task count at a later archived callback, ordered by seed then
callback. Select two distinct zero-queue controls in the same order, excluding
those rows. A positive queue defines congestion for this experiment.
Use callbacks 4, 8 and 12 where available. Select without inspecting outcomes.

At the selected callback preserve F7's realized per-function counts. Generate
an anchor and feasible single relocations and pair exchanges without F7 node
assignments. Compare native F7, anchor, simple queue pressure plus cross-host
edge volume / 120, and three distinct alternatives ranked by locality,
pressure and normalized combination. Exclude previously selected layouts
from the three additional views, using stable bank order for ties.

Replay each choice with identical arrivals and keyed service draws. F7 runs
before and after the selected callback. Check prefix hashes, exact applied
layout, counts, capacity, complete workflow cohorts and native archived parity.
Report full-run P99, moves and cross-host MB per completion.

Advance to designing training only if an additional choice beats both native
F7 and the simple rule by at least 2% on two distinct congested rows within
one workload. Report controls and harms separately. A pass establishes
hindsight opportunity for that workload only. No training is included.
Historical source provenance is limited. The selected rows are exploratory.
