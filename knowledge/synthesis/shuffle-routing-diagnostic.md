---
title: "Shuffle routing under unequal replica counts"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

## Evidence base

Exploratory paired diagnostic on already inspected MapReduce training rows in [[congestion-branch-trace]]. [[route-shuffle-capacity]] missed 18 of 19 wins. Outcomes motivated the choice of these cases. No generalization claim.

## Frozen protocol before replay

At 192 s use the archived F7, winning and harmful layouts respectively on rows 8 (0,2,3), 14 (0,3,2), 15 (0,2,1). Reproduce nine unchanged branches before nine paired corrections. Require matching placement prefix, observation, arrivals, keyed service draws, complete request IDs and initial setup. Require exact native event hashes and P99. Stop on mismatch. Keep sizing, placement intervention, later F7 adjustments, movement, queue policy and service unchanged. No model fitting.

Hypothesis. Transfer-first admission planning sends more shuffle tasks to a single replica than its service share. Single-parent late binding revises map destinations without reconsidering the join. Moves may shift some of that queue elsewhere. Trace all plans, map rebindings and actual starts, shuffle redirects, first enqueues, moves, starts, queue waits and queue maxima. Describe 60 s periods aligned to the decision, including the previously observed high-wait periods starting at 492, 672 and 432 s respectively. Compare demand share to target replica share and check queue growth and idle capacity on other nodes. Use event times for flows and arrival cohorts for workflow outcomes.

Correction. Only after the matched placement callback, revise only shuffle in each new successful admission plan before storage reservation. Among nodes with positive shuffle count and storage for the entire plan, minimize summed input transfer from planned map destinations plus nominal shuffle seconds times (assigned but not started + non-idle replicas + 1) divided by replica count. Ties prefer original destination then node index. Track each join once from planning to start, transferring its outstanding assignment on relocation. Include earlier active reservations. No future inputs. The count is a pressure proxy rather than an exact wait forecast.

Primary metric is full-run workflow P99 from arrival. Report change vs identical placement with native routing and vs native F7. Advance only to independent validation if ≥2/3 previously harmful branches improve by ≥5%, none of the nine regress by >5% vs their matched control, and ≥2/3 previously winning layouts still beat native F7 by ≥2%. Otherwise hold. Report moves, waits, severe losses, completion parity and native F7 layout effects separately. No tuning on these outcomes.

## What stays open

These are selected examples. The correction tests a bundled change to shuffle destination scoring. It cannot isolate the individual contributions of incoming assignments and queue pressure.

## Routing diagnosis

F7 starts with a transfer-first plan for all tasks (see `dfps/dispatchers.py`, `transfer_only`). Its estimated service time breaks exact transfer ties. The queue correction in `dfps/root_routing.py` revises roots only. When the split completes, `Sim._late_bind` can redirect each map. It skips the three-parent shuffle join and the separate join-binding option is off. All traced first shuffle enqueues matched their admission destination. The mover can only rescue tasks once they wait.

In the previously identified minutes, all three maps were initially planned together for every request sent to the affected node. All three nodes had one of four shuffle replicas. The following table describes native routing on the harmful layout. A map redirect means at least one of the three changed at late binding among plans for that node. Queue present counts plans, not enqueues. Other idle counts first enqueues on that node with no local idle shuffle replica and an idle shuffle replica elsewhere. Outgoing moves are event counts within that minute, including requests from earlier arrivals.

| Row | Seconds | Node | Assigned / total | Queue present | Map redirect | Other idle | Mover out |
|---|---|---|---:|---:|---:|---:|---:|
| 8 | 492–552 | 7 | 2,582 / 2,582 | 2,582 | 2,557 | 1,363 | 1,561 |
| 14 | 672–732 | 6 | 1,306 / 1,599 | 1,236 | 855 | 1,085 | 336 |
| 15 | 432–492 | 8 | 322 / 1,637 | 107 | 271 | 288 | 37 |

* Rows 8 and 14. For every assignment to the affected node the planned transfer was strictly shorter. The mean advantage was only 48.5 and 53.3 microseconds respectively for all three inputs combined. The queue estimate could never override that ordering. For row 8 the advantage disappeared on average when recalculated with actual map execution locations. Row 14 retained a mean advantage of 40.1 microseconds. The overload is possible even with accurate transfer estimates. In the preceding minute the single replica already received 1,984 and 936 plans respectively.
* Row 15. The average share was only 19.7%. All planned maps were on node 7, equidistant from nodes 2 and 8. In 11 one-second bins every plan went to node 8, including 72 requests over seconds 486–488. Nominal capacity was about 17.3 starts per second per warm replica. The assignment pattern matched the cached service-time tie-break for all 1,637 plans. The cache refreshes each second during this stable layout. It misses new assignments while their inputs are pending. A post-hoc reconstruction in the report uses the actual rate history calculation in `Sim._ev_lam_tick`, which rolls five buckets, zeros one and divides the four retained seconds by five. That detail was left unchanged and its separate effect is untested.

## Matched full-run results

**Advance to independent validation only.** All three harmful branches recovered at least 5%, all three winners retained at least 2% improvement over native F7, and zero of nine branches regressed. The three selected source rows are the units of evidence. Each contributes three paired layout comparisons. The new scoring rule was enabled only after the 192 s decision. No production change or training.

All nine native replays reproduced saved event hashes, P99 and moves. All 18 branches matched their archived prefix, input observations, arrival streams, keyed service draws and completed IDs. Each pair also had identical logged shuffle placement targets and callback times, though later F7 decisions were free to respond. Completed cohorts were 25,990, 12,226 and 23,214 on rows 8, 14 and 15 respectively, with zero unfinished.

P99 is arrival to completion in seconds. Percentage change is corrected routing relative to native routing on the same initial placement. Moves include all functions. Individual request differences above one nanosecond are counted, so these counts include very small transfer changes.

| Row | Layout (ID) | Native P99 | Corrected P99 | Change | Moves before → after | Faster / slower requests | Largest loss (s) |
|---|---|---:|---:|---:|---:|---:|---:|
| 8 | F7 (0) | 1.2995 | 1.2376 | −4.76% | 219 → 150 | 8,475 / 9,549 | 0.369 |
| 8 | Winner (2) | 1.2470 | 1.2150 | −2.57% | 131 → 116 | 5,090 / 3,547 | 0.255 |
| 8 | Harm (3) | 4.8549 | 1.2134 | −75.01% | 2,777 → 105 | 10,069 / 3,033 | 0.304 |
| 14 | F7 (0) | 1.2123 | 1.1853 | −2.23% | 34 → 24 | 2,630 / 4,895 | 0.235 |
| 14 | Winner (3) | 1.1727 | 1.1707 | −0.17% | 24 → 23 | 1,284 / 1,163 | 0.182 |
| 14 | Harm (2) | 2.4665 | 1.1723 | −52.47% | 442 → 23 | 3,200 / 1,242 | 0.115 |
| 15 | F7 (0) | 1.2663 | 1.2274 | −3.08% | 241 → 197 | 5,932 / 7,925 | 0.289 |
| 15 | Winner (2) | 1.2132 | 1.2085 | −0.39% | 188 → 178 | 5,881 / 2,473 | 0.210 |
| 15 | Harm (1) | 1.6006 | 1.2117 | −24.29% | 295 → 184 | 4,750 / 1,768 | 0.225 |

### Did the queues actually change?

On each previously harmful branch, the peak is the maximum queue depth observed immediately before enqueue at the affected node during the listed minute. Mean wait is first enqueue to execution, including moves, across the shuffle tasks of all workflows arriving during the minute. Moves here count the same arrival cohort. This explains the difference from the event counts above.

| Row | Planned to single replica | Peak depth | Mean wait (ms) | Shuffle moves |
|---|---:|---:|---:|---:|
| 8 | 2,582 → 631 | 153 → 3 | 2,526 → 14 | 1,541 → 2 |
| 14 | 1,306 → 387 | 46 → 2 | 704 → 7 | 316 → 2 |
| 15 | 322 → 381 | 29 → 1 | 75 → 4 | 37 → 1 |

On row 15 more work reached the single replica, but the busiest second fell from 39 assignments to nine. The result supports spreading arrivals in time as well as respecting capacity.

### Interpretation and limits

Under F7's own placements the geometric mean P99 reduction was 3.36%. Cross-physical-host MB per completion rose on each F7 layout, from 0.006252 to 0.007247, 0.002656 to 0.003745 and 0.002998 to 0.003990. Mean workflow latency fell on all three. In a post-hoc check, 825 requests lost over 100 ms and 2,923 gained over 100 ms across these three F7 cohorts. The earlier large placement penalties largely vanished once the shuffle destination rule changed. These contrasts support an interaction with routing. They cannot establish a learned placement advantage. Compare any future placement selector against F7 with the same corrected routing.

Reproduce with `python -m testbed.diag.shuffle_routing_diagnostic` and stages `freeze`, `native`, `corrected` in order in a clean output directory. With saved runs, `python -m testbed.diag.shuffle_routing_report` rebuilds the summary. Freeze hash `7f4551960db47cbcc5df3e47c8f56b98256c0d4f693d01a46f3532b0f517b74c`. Summary and per-request logs live under `results/host-network/outcome-window-study/shuffle-routing-diagnostic-v1/`.
