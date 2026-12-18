---
title: "Congestion in winning and catastrophic placement replays"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Congestion in winning and catastrophic placement replays

## Evidence base

[[matched-structural-replay]] supplied the three reused MapReduce states. Nine instrumented branches include F7, a winning layout and a catastrophic layout in each state. All reproduced saved event hashes, P99 and arrival, draw and cohort hashes. A first attempt failed pre-decision parity because the wrapper omitted mover history. The amended wrapper restores the original observer. The original and amended registrations are retained.

The trace samples queues and busy replicas every five seconds for 60 seconds after placement. It logs starts, redirects, moves and later layout targets. Full-run request paths were also reconstructed by following the latest finishing parent backward from the final task. This path can differ from the true transfer-aware critical path. Queue wait here is start minus first enqueue and can include relocation transit. The path's before-start time includes transfer and waiting.

| State | Winning P99 (s) | Catastrophic P99 (s) | Mean shuffle pre-start time on own tail path, win / harm (s) | New tail requests |
|---|---:|---:|---:|---:|
| 8 | 1.2470 | 4.8549 | 0.249 / 4.163 | 5,775 |
| 14 | 1.1727 | 2.4665 | 0.018 / 1.701 | 1,611 |
| 15 | 1.2132 | 1.6006 | 0.182 / 0.886 | 848 |

New tail requests exceed the winning branch's P99 cutoff in the harmful branch and lie at or below it in the winning branch. Counts use matched request IDs. Tail path averages use each branch's own top 1% and describe different cohorts.

### What the traces show

Shuffle waiting accounts for most of the excess time on harmful tail paths. Both alternatives concentrate shuffle on one physical host. The host and the distribution of map and reduce replicas differ. On row 14 the winning shuffle host has 27 map replicas and the harmful host has 11. On row 8 the corresponding counts are 14 and 11. On row 15 they are 33 and 18.

During the first 60 seconds, sampled queue peaks were identical within each winning/harmful pair, and sampled busy fractions were nearly identical. Most harmful tail arrivals occurred later. Immediate queue measurements therefore miss the later congestion. Redirect counts and subsequent layouts also differ. The traces establish an association with shuffle waiting and placement structure. They do not isolate host selection, routing, moves or subsequent re-layout as individual causes.

## What stays open

The three cases were selected using known outcomes. The host with more map capacity is a possible signal in these examples. It has not been validated as a predictor. A useful next test would compare decision-time estimates of map output arriving at shuffle hosts, shuffle service capacity and downstream reduce capacity across all candidates, including F7, on separate source rows. Preserve the actual routing and re-layout behavior and measure missed wins and severe losses. Training remains on hold.

Reproduce the traces with the modules `testbed.diag.congestion_branch_trace` and `testbed.diag.congestion_critical_trace`. Run `python -m testbed.diag.congestion_trace_report` for the saved summaries. Outputs are under `results/host-network/outcome-window-study/congestion-branch-trace-v1/`.
