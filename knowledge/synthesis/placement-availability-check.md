---
title: "Decision-time placement availability instrumentation"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Decision-time placement availability instrumentation

## Evidence base

Follow-up to [[route-exchange-scorer]] using four previously consumed native F7 training states. The frozen protocol and recorder checksums are in `output/data-analysis/placement-availability/`. `testbed/diag/placement_availability_recorder.py` records per-function and node queues, idle, busy, cold and leaving replica counts, elapsed busy time, deterministic cold warmup remaining and pending additions. It enumerates distinct tasks whose already-issued state transfers or relocations are still in flight, their currently assigned destination, and separate in-flight input-piece counts. Multiple pieces for a join are counted as one distinct task. Currently assigned destinations may change under late binding or re-layout. Pending upstream work that has not sent an input is outside this count.

The recorder reads the event heap solely to identify already-scheduled state and enqueue transfers and their current destinations. It does not expose scheduled event times, sampled service completions or future arrivals. A synthetic test checks join-piece deduplication and verifies that changing future event timestamps or busy completion timestamps leaves the snapshot unchanged. Busy elapsed time uses observed execution starts. Cold remaining time is the simulator's deterministic known startup time. See `tests/test_placement_availability_recorder.py`.

Instrumented native branches on MapReduce 12123, Video 12114, ML 12131 and ExCamera 12108 reproduced the saved event hashes, P99, completed counts, moves and cold starts, and matched arrival, completed-request and keyed service-draw hashes. A wrapper counted all actual execution starts by function and node for 60 seconds after the decision. Queue snapshots at the next callback were taken before its scheduled adjustment. No instrumented alternative branch was evaluated in this check. Results are descriptive, with one state per workload and previously inspected source rows.

The existing route-proxy scorer was frozen and evaluated without using the new instrumentation. It estimates service starts using a fluid approximation that includes existing busy replicas. Those busy counts were approximately subtracted at each node and function, clipped at zero, to compare with newly recorded starts. There were no leaving or pending replicas at the four decisions. The error metric is the sum of absolute node/function errors divided by the total actual starts or queued tasks. Queue percentages are unstable when the actual total is small.

| Workload / seed | Distinct already-sent tasks | Actual / predicted starts | Start WAPE | Actual / predicted queue at 60 s | Queue L1 error |
|---|---:|---:|---:|---:|---:|
| MapReduce 12123 | 0 | 19,780 / 13,826 | 35.66% | 1 / 0 | 1.0 |
| Video 12114 | 0 | 995 / 921 | 22.91% | 50 / 471 | 421.0 |
| ML 12131 | 2 | 23,135 / 23,008 | 0.55% | 5,222 / 5,103 | 365.1 |
| ExCamera 12108 | 1 | 590 / 532 | 29.48% | 11 / 114 | 110.5 |

For Video node 2 function 1, the actual queue was 20 and predicted 72.4. For ExCamera node 7 function 0, the actual queue was zero and predicted 18.3. On MapReduce node 1 function 1, the actual starts were 1,531 and predicted 850.5. Complete node/function comparisons appear in `function-node-errors.csv`. The ML queue total is close, but its node/function L1 error is 365.1 tasks, so matching the aggregate does not establish correct placement of the backlog.

## What stays open

This instrumentation establishes a parity-checked way to capture the requested decision-time observations. It does not validate an always-on integration, identify all future downstream arrivals, or make the assigned in-flight destinations final. The frozen scorer has not been updated to consume these new inputs. One state per workload cannot determine whether using them improves a forecast. The next development step is to integrate the observable information with a comparable simple predictor, separately measure demand, routing, service and queue changes, and evaluate on disjoint source rows. Preserve the counterfactual data restrictions and require matched outcomes before a transformer comparison. No transformer was trained.
