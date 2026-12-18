---
title: "Count-matched independent placement headroom"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Count-matched independent placement headroom

## Evidence base

[[independent-placement-check]] records the earlier independent layout
engineering check and three-row replay pilot. The follow-up protocol was
frozen at `output/data-analysis/independent-placement-headroom/protocol.md`
before its new branches ran. Its complete state-level results are in
`output/data-analysis/independent-placement-headroom/report.json` and the
readable summary is in `results.md` beside it. Six consumed training source
rows per workload were used, with two at each demand level. Each state kept
F7's replica counts, independently generated node layouts and changed only
the first re-layout before F7 continued.

All 144 replays completed. Native F7 parity and matching arrival, workflow
cohort and keyed service-draw checks passed on all 24 states. Applied
layouts and replica counts matched their frozen choices. Across MapReduce,
Video, ML and ExCamera, the best additional independent choice improved
full-run P99 by at least 2% over both F7 and the fixed simple rule in
0/6, 1/6, 0/6 and 1/6 source rows respectively. The registered requirement
was at least two rows within one workload and two demand levels. The
candidate family therefore **stopped before transformer training**.

The simple allocator found material F7 gains on three MapReduce rows and
one ML row. The additional ExCamera win on seed 12108 reduced P99 from
96.806 s under F7 and 89.987 s under the simple rule to 87.032 s, while
also lowering cross-host MB per completion relative to both controls.
The additional Video win on seed 12112 reduced P99 from 31.709 s and
31.313 s to 30.566 s, but raised moves and cross-host MB substantially.
Both extra wins occurred at medium demand on single source rows.

The earlier pilot's wording needs a precise qualification. Its protocol
described a candidate-family opportunity gate, while its report code
evaluated whether one selector obtained two wins. On its three MapReduce
rows, different selectors found two material gains, but no one selector
found both. That discrepancy does not change the recorded pilot result.
This follow-up used a distinct, explicit gate requiring an additional
choice to beat both F7 and a simple allocator.

## What stays open

The new replays test at most five independent layouts from a neighborhood
containing 19–290 feasible layouts per state. The null gate concerns this
fixed selection family and six previously consumed source rows per workload.
It does not establish that no better layout exists elsewhere. The best
additional choice was selected with hindsight, so its gains cannot be
claimed by an online controller. Every replay changed only one scheduled
decision, then continued under F7. A full-policy result and a transformer
benefit would require a separately registered test with recurring headroom,
training and new evaluation rows.
