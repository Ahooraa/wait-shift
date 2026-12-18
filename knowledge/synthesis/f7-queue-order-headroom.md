---
title: "F7 Queue-Order Headroom Study"
type: synthesis
created: 2026-11-30
updated: 2026-11-30
status: draft
author: llm
---

# F7 queue-order headroom study

## Evidence base

This study tests a narrow opportunity in F7's existing dispatch rule. When a replica becomes idle, `QueuePriority("full", aging=2.0)` chooses a waiting task using workflow urgency, join readiness and aging. Earlier registered simulations report lower P99 under this scheduler in four workflow scenarios. The open question is whether a different one-task choice at an F7 dispatch point can improve the completion time of workflows as a whole after accounting for every other workflow delayed by that choice.

This is a training-only MapReduce study. It does not train a model or open evaluation traces. The only intervention is one dispatch choice. F7's route selection, replica counts, sizing, scheduled re-layout, container lifecycle, request mover, service draws and all later dispatches remain active and unchanged.

## Preregistration — F7 queue-order headroom v1

**Date and status.** Registered 30 Nov 2026, before reservation, simulation outcomes or replays. Seeds are selected by a metadata-only reservation procedure after this protocol is written. The target is four fresh development seeds for `660.map-reduce`. Held-out seeds 7–10 and every existing evaluation reservation are excluded.

**Scenario.** Use Azure 2019 trace-driven arrivals, the recorded 16-minute trace segment for each seed, nominal load 0.5 uncapped, 10 logical nodes, rounded CAP-W2, HOST-1, 60 s warm-up, a 900 s measured arrival window and a maximum 600 s drain. Use F7 (`frozen7`) with its normal initialization, 10 s first re-layout, 60 s scheduled re-layout cadence, native request mover and `QueuePriority("full", aging=2.0)`. Preserve the common-random-number service draw for each request/task. The same deterministic scenario, initial layout, arrivals and service draws are used for the reference and each replay.

**Unit and opportunity count.** A dispatch opportunity is one call to select a queued run for an idle, non-swapping replica during simulated time `[60, 960)`. A real cross-workflow choice exists when the queue contains runs from at least two distinct request instances. Count all such opportunities, total free-replica dispatches, and opportunities with two or more, three or more, and five or more competing request instances. The denominator is dispatch opportunities, not requests or tasks.

**Observable sibling progress.** For a queued task `t`, its parallel-stage peers are the other task indices in that request's workflow with exactly the same parent-task set as `t`. At the dispatch state, sibling progress is the fraction of those peers whose tasks have completed. A task with no parallel-stage peers has progress zero and is separately marked. For each queue opportunity, report the range of task progress across distinct request instances, the fraction with any progress difference, and the corresponding counts inside and outside burst trace bins.

**Burst definition.** A decision is in a burst bin when its current 60 s Azure trace bin has an expected arrival rate in the top quartile of the 16 recorded bins for that seed. This is a descriptive, exogenous workload label, not a policy input. The whole measurement window is also divided into two equal time halves for sampling.

**Comparator.** The sole alternative is a sibling-progress comparator. It selects the queued task with the largest completed-sibling fraction. Exact ties use F7's native queue-priority key, then existing queue order. Thus it changes the choice only when sibling progress distinguishes candidates and points away from F7's pick. No other feature, parameter or policy is tuned.

**Outcome-blind replay sample.** From the captured native run, select at most one state per seed in each of four strata: first half/burst, first half/non-burst, second half/burst, second half/non-burst. A state qualifies when at least two request instances compete, sibling progress differs between competing requests, and the sibling-progress comparator chooses a different request from F7. Selection uses only decision-time state and the frozen stratum definition. If a stratum has no qualifying state, record that fact. This yields at most 16 one-dispatch alternative replays.

**Matched-state and validity gates.** First compare stock F7 with the instrumented native run. Require equal arrival and initial-layout hashes, event hash, makespan summary, completion/unfinished counts and move count. For every replay, require the saved event-prefix hash, exact queue order, F7 choice and sibling-progress values to match at the intervention; the alternative must be in the saved queue. Require exactly one forced dispatch, successful simulator invariants and identical completed request-ID sets. A failed gate invalidates that cell and it is not interpreted.

**Workflow accounting.** Record all workflow completion times from the run, including workflows arriving before the measured window that may be delayed by the intervention. Pair by request ID. For each replay report the promoted request's gain, the sum of losses and sum of gains among all other requests, net request-seconds saved/lost across all requests and separately inside the measured window, the largest individual workflow loss, and the paired full-window mean and P99 makespan changes. Report every affected request's paired delta in the raw output. Also report target-task start and finish changes as secondary measures.

**Primary reading and repeatability gate.** A replay is a material net win only when (a) the promoted request improves by at least `max(0.05 s, 5% of its native makespan)`, (b) the sum of paired makespan changes over all measured-window requests is negative, and (c) no other individual request loses more than 0.25 s. A seed passes if at least half of its sampled replay branches are material net wins and the mean paired full-window makespan change across its branches is negative. Advance to designing a learned task-priority scorer only if at least three of four seeds pass. Otherwise stop this direction at the diagnostic result. The four seeds are the replication units; branches and requests are not treated as independent replicates. All win/loss/tie counts, per-seed results and P99 changes are descriptive.

**Decision.** If the gate passes, the next development study compares the frozen sibling-progress rule with F7 and tests a learned task-priority scorer against that simple comparator. The hierarchical graph transformer may encode how delaying a task affects its remaining workflow dependencies; the set transformer may compare the competing tasks. If changing order mostly transfers delay among requests, or the gate fails, do not train these models for this decision.

**Stop rule and data boundary.** A cell stops after 1,800 s wall time or at the registered simulator drain limit. Incomplete cells and failed gates are reported as missing, with no outcome-driven seed replacement. Only the new training reservation and outputs under `results/host-network/f7-queue-order-headroom-v1/` may be read. No model is trained, no evaluation reservation is created or opened, and held-out results remain closed.

## Reservation and implementation status

The metadata-only reservation completed before outcome runs. It scanned 1,372 archived result prefixes and 25 reservation/manifest files, reading only app, seed and trace-window metadata. The four fresh MapReduce development seeds are 1500–1503:

| Seed | Azure trace row | Offset (min) | Segment peak/mean |
|---:|---:|---:|---:|
| 1500 | 63 | 5165 | 2.037 |
| 1501 | 134 | 2804 | 1.802 |
| 1502 | 108 | 957 | 2.024 |
| 1503 | 183 | 11032 | 2.284 |

The training reservation is `results/host-network/f7-queue-order-headroom-v1/training-seed-reservation.json`. It records that no evaluation manifest was created or opened. The runner is `testbed/diag/f7_queue_order_headroom.py`; capture and replay outputs go beneath the same ignored study directory.

### Results (30 Nov 2026)

All four stock-versus-instrumented F7 captures passed exact event-hash and metric parity. They completed 1,298,763 dispatch opportunities, with no unfinished requests. A real cross-workflow choice, defined as at least two distinct request instances waiting for an idle replica, occurred in 226,219 decisions (17.42%). Completed sibling progress differed in 7,081 of those decisions (3.13%, or 0.55% of all dispatches).

| Trace condition | Dispatch opportunities | At least two waiting workflows | Choice rate | Sibling progress differs | Difference among choices |
|---|---:|---:|---:|---:|---:|
| Overall | 1,298,763 | 226,219 | 17.42% | 7,081 | 3.13% |
| Burst bins | 533,703 | 164,780 | 30.87% | 5,249 | 3.19% |
| Other bins | 765,060 | 61,439 | 8.03% | 1,832 | 2.98% |

The registered sampling rule selected eight states, from all four seeds. Each branch reproduced the saved event prefix and queue signature, forced exactly one task, passed invariants, completed every request and matched the native request-ID set. The table reports the promoted request's saving, aggregate losses and gains among all other request instances, net request-seconds saved across all requests, and paired mean/P99 change over the measured window. Positive net saving and negative metric changes are improvements.

| Seed | Stratum | Promoted workflow saved (s) | Other workflow losses / gains (s) | Net all-request seconds saved | Mean change (s) | P99 change (s) | Largest other-workflow loss (s) | Affected requests |
|---:|---|---:|---:|---:|---:|---:|---:|---:|
| 1500 | First half, burst | 0.1633 | 628.45 / 550.82 | -77.47 | +0.002535 | -0.003517 | 0.837 | 19,226 |
| 1500 | Second half, burst | 0.0606 | 357.93 / 291.95 | -65.92 | +0.002157 | -0.005053 | 0.831 | 11,975 |
| 1500 | Second half, other | 0.0000 | 319.81 / 255.07 | -64.74 | +0.002118 | -0.002215 | 0.831 | 10,056 |
| 1501 | First half, burst | 0.0066 | 1.32 / 1.47 | +0.16 | -0.000005 | 0.000000 | 0.140 | 153 |
| 1501 | Second half, burst | 0.0235 | 1.27 / 1.34 | +0.09 | -0.000003 | 0.000000 | 0.094 | 114 |
| 1502 | First half, burst | 0.0000 | 54.82 / 46.05 | -8.77 | +0.000369 | +0.019536 | 0.318 | 1,915 |
| 1503 | First half, burst | 0.0000 | 212.34 / 297.88 | +85.54 | -0.002472 | -0.061024 | 0.668 | 6,961 |
| 1503 | First half, other | 0.0075 | 50.59 / 56.20 | +5.61 | -0.000162 | -0.005870 | 0.566 | 2,575 |

The sibling-progress rule did not produce a material net win in any branch under the preregistered definition. Seed 1503's first-half burst replay is a useful exception to inspect: the run-wide mean improved by 0.0025 s and P99 by 0.061 s, even though the promoted workflow did not finish sooner. That single result did not repeat across seeds. In seed 1500, the promoted request improved in two burst replays, while aggregate mean makespan worsened by 0.0022–0.0025 s and the largest peer loss was about 0.83 s. Thus an individual workflow's gain could be outweighed by the workflows it delayed.

**Registered decision: stop before learned-priority training.** No seed passed the three-of-four-seeds gate. Mean makespan improved on only seeds 1501 and 1503, and the gains in 1501 were only a few microseconds. Sibling progress differs in only about 3% of real cross-workflow choices, at similar rates in burst and non-burst bins. These results do not establish repeatable headroom for this signal or justify training the graph/set transformers to reorder tasks. The next research direction should target a different measured bottleneck.

**Implementation note.** The first replay attempts exposed a runner bug that used a list as a task-identity dictionary key. Those attempts were stopped before outcomes were saved or interpreted. The key was corrected, and the eight counted branches above were rerun successfully. Raw captures, paired request deltas, replay records and `report.json` are in the ignored study directory named above.

## What stays open

- Whether queue-order choices differ in completed sibling progress often enough to matter.
- Whether a sibling-progress choice improves the promoted workflow after accounting for delays to every other request.
- Whether any repeatable net gain is large enough to justify a learned priority scorer.
