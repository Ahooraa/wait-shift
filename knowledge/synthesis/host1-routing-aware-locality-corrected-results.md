---
title: "Corrected HOST-1 routing-aware comparison results"
type: synthesis
created: 2026-12-08
updated: 2026-12-08
status: review
author: llm
---

# Corrected HOST-1 routing-aware comparison

All 24 registered states completed with matched prefix, arrivals, applied layout, request IDs and keyed service-draw hashes. The first re-layout was at 12 seconds. Seeds 466 and 467 had no candidates because no routed handoffs or positive edge-rate estimates were available at the first decision. These states remain in the denominator. The lowest-traffic qualifying layout is selected with hindsight; this is headroom rather than an online-policy result.

| Workload | Demand | Qualifying states | Feasible alternatives |
|---|---|---:|---:|
| 650.vid | medium | 1/6 | 8 |
| 650.vid | high | 1/6 | 8 |
| 660.map-reduce | medium | 1/6 | 6 |
| 660.map-reduce | high | 1/6 | 8 |

| Workload | Seed | Demand | F7 P99 (s) | F7 cross-host MB/completion | Alternatives | Best under +5%: traffic saving | ΔP99 (s) | Qualifies? |
|---|---:|---|---:|---:|---:|---:|---:|---|
| 650.vid | 462 | medium | 30.800 | 7.406743 | 2 | +20.22% | -0.255 | yes |
| 650.vid | 462 | high | 100.244 | 11.797659 | 2 | +6.78% | +0.333 | no |
| 650.vid | 463 | medium | 27.784 | 1.834494 | 2 | +4.72% | -0.024 | no |
| 650.vid | 463 | high | 40.073 | 6.478236 | 2 | +6.73% | -2.255 | no |
| 650.vid | 464 | medium | 27.154 | 1.737311 | 2 | -3.87% | +0.068 | no |
| 650.vid | 464 | high | 47.339 | 9.423886 | 2 | +4.74% | -0.833 | no |
| 650.vid | 465 | medium | 30.870 | 2.911829 | 2 | +0.32% | +0.000 | no |
| 650.vid | 465 | high | 56.506 | 11.229515 | 2 | +13.10% | -0.164 | yes |
| 650.vid | 466 | medium | 46.851 | 8.812418 | 0 | — | — | no |
| 650.vid | 466 | high | 152.167 | 13.238406 | 0 | — | — | no |
| 650.vid | 467 | medium | 27.241 | 6.797309 | 0 | — | — | no |
| 650.vid | 467 | high | 43.897 | 12.037224 | 0 | — | — | no |
| 660.map-reduce | 462 | medium | 1.229 | 0.005239 | 2 | +48.05% | +0.000 | yes |
| 660.map-reduce | 462 | high | 1.345 | 0.007570 | 3 | +24.98% | -0.002 | yes |
| 660.map-reduce | 463 | medium | 1.254 | 0.005414 | 1 | -1.04% | -0.010 | no |
| 660.map-reduce | 463 | high | 1.501 | 0.011164 | 1 | +4.05% | +0.021 | no |
| 660.map-reduce | 464 | medium | 1.224 | 0.002072 | 1 | -21.03% | -0.002 | no |
| 660.map-reduce | 464 | high | 1.328 | 0.006917 | 2 | +0.95% | -0.000 | no |
| 660.map-reduce | 465 | medium | 1.211 | 0.000927 | 2 | -13.57% | +0.000 | no |
| 660.map-reduce | 465 | high | 1.311 | 0.003180 | 2 | +5.54% | +0.000 | no |
| 660.map-reduce | 466 | medium | 1.212 | 0.002747 | 0 | — | — | no |
| 660.map-reduce | 466 | high | 1.409 | 0.007752 | 0 | — | — | no |
| 660.map-reduce | 467 | medium | 1.259 | 0.006673 | 0 | — | — | no |
| 660.map-reduce | 467 | high | 2.434 | 0.013612 | 0 | — | — | no |

**Registered decision: close the tested candidate family.** No Video seed qualified at both demand levels, below the required four. This conclusion concerns this fixed first-decision bank and cannot rule out other generators or decision times. The actual history-directed consumer-move slots were empty; the comparison does not measure a successful direct consumer move.

## Evidence base

[[host1-routing-aware-locality-corrected]]; saved banks and outcomes under `results/host-network/host1-routing-aware-locality-v2/`, with checksums and `analysis-summary.json`. The source trace row is repeated for seeds 462 and 467 but their offsets are 5,945 and 11,034 minutes respectively; the pairs are independent generated streams on disjoint source windows, not wholly separate source functions.

## What stays open

This candidate family did not establish recurrent headroom. It remains unknown whether a different, preregistered decision time or feasible multi-replica exchange would yield useful headroom; any further fresh evaluation needs disjoint seeds.
