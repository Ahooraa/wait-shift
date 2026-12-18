---
title: "Frozen Graph–Set router and request mover interaction"
type: synthesis
created: 2026-11-29
updated: 2026-11-29
status: draft
author: llm
methodology: quantitative
---

## Development registration

The Stage 3 Graph–Set router produced substantially more request relocations and longer makespans than the deterministic completion-time router. The hypothesis is that early destination choices concentrate work, and periodic moves amplify the resulting queue and transfer costs.

Use two already allocated training traces, ML seed 1307 and MapReduce seed 1308. Run both frozen routers with the periodic mover enabled and disabled, for eight full runs. Use the registered HOST-1 scenario, initial layout, service draws, arrival schedule, warm-up and drain. Disable the periodic rebalance call only. Scheduled re-layout stays active and orphaned tasks can still reroute. Compare realised layout changes separately from adjustment ticks that only move requests.

Record exact initial route choices and match the first disagreement by task, simulation time, candidate nodes and event prefix. Record every relocation with request/task identity, time and cause. In four-second bins, record route counts by function/node, queued task peaks by function/node, periodic moves, orphan reroutes and actual layout changes. Compare the first bin with at least ten excess queued tasks at any function/node against the first bin with at least ten excess periodic moves, using completion-time with the mover as the reference. Inspect adjustment-time queues around the first surge to resolve ordering within a bin when possible. Report how many tasks moved multiple times and how many returned to a previous node. Compare mean and P99 makespan, completion, cross-host traffic and the learned-minus-deterministic gap with and without periodic moves. The difference between the two gaps measures the effect of allowing the mover on the routing comparison, including its interaction with re-layout.

Require identical paired arrival and initial-layout hashes, completion of all requests, zero infeasible routing decisions, and exact event-hash reproduction against any same-checkpoint reference available for the mover-enabled arms on the selected cells. Stop each process after 30 minutes. Flag partial or failed runs and keep the conclusion specific to these two development traces. Inspect the experimental setup and then check trace reconciliation, completion, and pair integrity before interpreting results.

## Next design

The frozen scorer sees projected completion as one input and can override it with an unrestricted learned rank. Its workflow attention uses dependency direction and presence, while its candidate features omit explicit host membership and time until the next mover and re-layout ticks. All 32 training states came from completion-time trajectories, with one route changed per label and the completion-time router handling all later choices. The deployed model changes many routes in succession. It can therefore create queues and mover states that its training never covered.

Use projected finish offset in seconds plus a bounded learned correction, with the correction head initialized to zero. A hierarchical graph transformer encodes workflow dependencies and producer/consumer locality at logical-node and physical-host levels. A set transformer compares all feasible destinations. Its inputs include host membership, transfer category, queue and inbound work, current replica state, and time to the next scheduled controller actions. Choose the eligible node with the lowest corrected cost in one pass. This lets a node with a worse immediate estimate win when the model predicts a better downstream outcome. Inference uses information available at the decision and requires no simulator replay.

Generate labels by forcing different feasible destinations from a shared state, using common arrival and service draws and the same frozen continuation policy. Compare the affected request's outcome and the same cohort of nearby arrivals across branches, spanning multiple mover ticks and the next scheduled re-layout. Compare a learned correction with the deterministic score and a small feature-only correction on identical states. Calibrate the correction bound on training data and freeze it before a fresh evaluation.

## Bounded-correction training amendment (29 Nov 2026)

**Scope and data boundary.** Use only the already registered completion-time training traces and their training-only counterfactual data: seeds 1307–1310, ML and MapReduce, 32 frozen decision states and 68 labeled actions. Do not read the separate evaluation reservation, evaluation outputs, or any evaluation-seed results. The existing Stage 2 selection, action panels, and outcomes remain fixed; this amendment adds no outcome-driven state selection to that dataset.

**Parity gate before trace collection or fitting.** Use one shared runtime/offline function for candidate feature construction, bounded correction, corrected-finish scoring, and deterministic tie-breaking. Pass the complete feasible destination set to set attention; mask only the supervised loss to actions with labels. Before collecting the new interval traces or fitting, run a parity audit on every registered training state and require (a) runtime and training paths to produce the same per-node corrected scores and selected node, (b) candidate permutation to preserve per-node scores and the choice within 1e-6, and (c) every labeled action to be present in the complete feasible set. Any failure stops the work before training.

**Training-state instrumentation.** After the gate passes, replay the eight registered completion-time-router training cells (two apps × four seeds) with read-only interval and route-state logging. Keep F7 sizing, layout/re-layout, mover, lifecycle, queues and execution draws active. Log at 60-second boundaries: queue and replica state, in-flight work, route counts, mover/reroute activity, actual layout changes, and same-node/same-host/cross-host/relocated traffic. Enrich the 32 previously selected states with the decision-time candidate and physical-host features needed by the new scorer. Require exact arrival, initial-layout and event hashes plus completion and headline-metric parity against the registered training references. Stop on any mismatch; do not open evaluation data.

**Model and target.** The hierarchical graph/set scorer uses a graph transformer over workflow dependencies, a host-level attention/pooling stage over logical-node candidates grouped by physical host, and set attention over every feasible destination. Candidate inputs contain projected-finish and queue/in-flight estimates, transfer and input-ready delay, replica/idle/busy/cold counts, free weighted capacity and storage, same-node/same-host/cross-host relation to the producer, host-level queue/in-flight summaries, and time to the next F7 move/re-layout tick. No raw node or host ID is a learned numeric feature; IDs are used only for grouping and final deterministic ties.

For registered label *i* in state *j*, let *F*<sub>ij</sub> be its past-only projected finish, *F*<sub>ref,j</sub> the projected finish of the registered completion-time action, and *u*<sub>ij</sub> = 0.5 × (log mean-makespan ratio + log P99-makespan ratio) against that state's registered completion-time branch. The supervised correction target, in seconds, is *c*<sub>ij</sub> = *F*<sub>ref,j</sub> exp(*u*<sub>ij</sub>) − *F*<sub>ij</sub>. The runtime score is *F*<sub>ij</sub> + *B* tanh(*z*<sub>ij</sub>); choose the feasible destination with the lowest score, ties by uncorrected projected finish, transfer, then node ID. *B* is the linear-interpolation 95th percentile of absolute correction targets from training labels only, floored at 0.001 s. Fit with Huber regression on the bounded correction targets plus a pairwise ranking loss on corrected-finish targets. Use a fixed width-16 model, Adam at 0.001, weight decay 0.0001, seed 1307, 400 epochs, final-epoch checkpoint; no validation selection or early stopping. No F7 route fallback is permitted.

**On-policy training data.** Initialize the correction head to zero, fit the bootstrap scorer on the registered 32 states/68 actions, then run the frozen bootstrap scorer across the same eight training cells with the mover and re-layout active. These are training rollouts, not evaluation. Capture interval traces and a seeded reservoir of the new router's own root and late-binding states. Within the measured interval [60 s, 960 s), and before reading any branch outcomes, select up to one root and one late-binding state per app/seed by the largest projected-finish spread among states with at least three feasible destinations, with deterministic time/request/task ties. At each selected state, label the bootstrap choice, the minimum projected-finish choice, and the minimum-transfer choice, deduplicated; if fewer than two distinct alternatives exist, record the smaller panel. Replay each non-bootstrap choice from the same starting state and common random stream, force that single route, and let the frozen bootstrap router handle all later choices while F7's mover/re-layout/lifecycle remain active. The forced branch must match the state time, event-prefix digest, full feasible candidate set, and unforced projected-finish choice exactly. Require identical arrivals and initial layout, and complete all requests. A cell timeout is 30 minutes; incomplete or mismatched branches are reported missing and are not replaced. Retrain one final training-only checkpoint on the registered data plus these on-policy branch labels. Candidate and graph normalization is recomputed from this combined training set. Use Huber delta 0.01 s on clipped correction targets and add 0.5 times pairwise softplus ranking loss; divide pairwise score differences by *B*. Keep the same width-16 model, Adam at 0.001, weight decay 0.0001, seed 1307, 400 epochs, and final-epoch checkpoint. Do not evaluate or open evaluation seeds in this work.

**Interpretation boundary.** Training-set fit, interval traces, and same-seed branches are development diagnostics only. They do not establish generalization or superiority. Any later evaluation requires the final checkpoint and route rule to be frozen first; its separate reservation remains outside this amendment.

## Opening replay

The training traces were replayed through their first 12 simulated seconds during the full-run comparison. The first root was routed differently on both traces, with identical event prefixes and candidate scores. These first disagreements were within 0.2 ms in projected finish, so the individual first choice does not explain the run-level slowdown. MapReduce showed a queue difference in the first four-second interval. Immediately before the first mover tick at 4 s, the busiest queue had 19 tasks with Graph–Set and zero with completion-time. The tick moved 57 tasks and reduced the busiest queue to five. At 8 s, Graph–Set reached 265 queued tasks at its busiest node/function before the mover and 28 after it. The first 12 seconds of ML did not show a ten-task excess queue or ten-move surge.

The mover-enabled ML trace showed the first queue difference above the registered threshold in the 60–64 s bin. The first excess move surge arrived at 68 s, when the mover sent 143 tasks to other nodes and reduced the busiest queue from 119 to six. Actual layout-change counts matched for the two routers with the mover on (one on ML and eleven on MapReduce). This does not establish that the realised layouts themselves were identical.

## Full-run results

All eight registered arms finished. Each ML arm completed all 92,768 requests and each MapReduce arm completed all 34,844. Arrival and initial-layout hashes matched within each cell. Both mover-on completion-time arms reproduced their archived event hashes exactly. The first Graph–Set override matched the control state in all four pairs. Each mover-off arm registered zero periodic moves.

| Workload and seed | Router | Periodic mover | Mean makespan (s) | P99 (s) | Cross-host MB | Periodic moves |
|---|---|---|---:|---:|---:|---:|
| ML 1307 | Completion-time | On | 1.29 | 6.19 | 63,421 | 144 |
| ML 1307 | Completion-time | Off | 1.29 | 6.20 | 63,191 | 0 |
| ML 1307 | Graph–Set | On | 4.68 | 11.15 | 261,045 | 62,792 |
| ML 1307 | Graph–Set | Off | 25.09 | 68.49 | 206,228 | 0 |
| MapReduce 1308 | Completion-time | On | 1.19 | 3.40 | 189 | 967 |
| MapReduce 1308 | Completion-time | Off | 2.04 | 18.56 | 186 | 0 |
| MapReduce 1308 | Graph–Set | On | 3.11 | 11.86 | 1,355 | 33,636 |
| MapReduce 1308 | Graph–Set | Off | 12.56 | 38.90 | 1,322 | 0 |

With the mover enabled, the Graph–Set minus completion-time gap shrank by 20.41 s in mean and 57.35 s in P99 on ML, and by 8.60 s in mean and 11.87 s in P99 on MapReduce. Cross-host traffic under Graph–Set remained elevated with the mover disabled. No individual task moved more than once in any run. With Graph–Set and the mover enabled, 14,388 ML requests and 9,143 MapReduce requests had several different tasks relocated.

Both development traces support the routing bottleneck. Graph–Set produced excess queues ahead of the surge in moves. The mover reduced the largest queues and mitigated the resulting makespan gap. The experiment motivates improving destination scoring first and collecting training states from the queue distributions that the new policy creates. The source of the scoring error remains open between limited training coverage, missing features, and the unrestricted ranking rule. The result is specific to two development traces with scheduled re-layout active.

## Evidence base

- [[completion-time-router]] records the Stage 3 comparison, model freeze, and training seed reservation.
- The diagnostic runner is `testbed/diag/router_mover_factorial.py`. The analyzer reconciles relocation events with the simulator counters and writes the report to `results/host-network/completion-time-router-v1/mover-interaction/comparison.json`.

## What stays open

- Which scoring change prevents the queue concentration during closed-loop training replays.
- Whether a cost correction transfers to fresh traces and preserves latency through later controller actions.
