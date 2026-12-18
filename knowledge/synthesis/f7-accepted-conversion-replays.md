---
title: "Accepted F7 Conversion Replays"
type: synthesis
created: 2026-12-02
updated: 2026-12-03
status: review
author: llm
---

# Accepted F7 conversion replays

## Evidence base

The registered replication in [[f7-conversion-replication-replays]] captured 99 conversions accepted by the bottleneck gate on 12 MapReduce training traces, but its stratified replay sample contained no accepted conversion. The full-run queue and move differences are associations, not an attribution to a particular conversion. This follow-up reuses those **consumed training traces**. Its results are descriptive mechanism evidence, not fresh validation or a revision of the failed advancement gate. Reserved validation traces and held-out seeds stay closed.

## Follow-up protocol frozen before targeted outcomes

**Question.** Does an accepted idle-donor-to-shuffle conversion help because of its node, its timing relative to demand and re-layout, or its persistence after re-layout?

**Cohort and actions.** Enumerate **every** accepted conversion from the 12 gated runs, with no outcome-based selection (99 in the existing capture). Reconstruct the native gated run once per seed and require exact event-hash, scenario, arrivals, initial layout, keyed service draws, completion set and metrics parity with the stored run. At each accepted decision, replay from the identical deterministic prefix with exactly one intervention: return **keep** instead of the accepted conversion. Thereafter the original gated policy, router, mover, lifecycle and scheduled re-layout continue unmodified. Do not force later actions or a layout. Require matching prefix/state hashes, service draws and completed request IDs, a feasible accepted donor, exactly one forced keep and simulator invariants. A failed, incomplete or timed-out branch is reported, not substituted. Per-cell limit: 45 minutes.

**Storage.** Keep original full capture immutable. Save compact paired summaries, accepted-decision metadata, integrity checks and per-request deltas; retain raw forced branches only if an audit failure requires them. Use the other laptops' isolated workspaces to avoid filling the hub's nearly full disk. Record machine and code hash in local result metadata; no machine addresses in tracked files.

**Outcomes.** Pair all completed measured-window workflows by request ID. Report arrival-to-completion P99 and mean (absolute seconds), changed-workflow count, wins/ties/losses, summed seconds saved and lost, largest individual loss, and frozen threshold-excess seconds. Give the same paired accounting for the queued join request, donor-function task requests, shuffle-task requests and the rest, allowing overlapping groups. Separately report task queue-wait and completion differences by function; moves, cold starts and cross-physical-host MB per completed workflow. At minimum retain the complete per-request makespan deltas so any tail claim is auditable.

**Timing and persistence.** Record conversion time/node/donor, target and donor counts there, time to the next scheduled re-layout, and the same-node target/donor counts in both branches after that re-layout. A *near re-layout* conversion occurs within 10 seconds before it. Define a descriptive 30-second burst as a post-decision 30-second arrival count at least 1.5 times the immediately preceding 30-second count (requiring at least 10 post-decision arrivals). Also retain the continuous before/after counts; do not use the burst label as a decision-time input. Partition paired request effects by arrivals before the next re-layout versus at/after it, and by function. Report whether target capacity advantage survives the next re-layout; a changed later layout is an outcome of the intervention, not an externally held control.

**Interpretation.** Show all 99 outcomes by seed, node, burst status, time to re-layout and persistence. Pool at the trace level, reporting within-trace distributions and medians; multiple conversions from one trace are not independent replicates. A node/timing/persistence association alone does not establish a causal rule. If persistence appears decisive, a separate registered retention intervention is required before claiming that *how long* to keep capacity caused the benefit. Do not train or tune a transformer from this descriptive follow-up.

### Mechanism check added before its outcome

The first completed trace (2211) showed almost no individual leave-one-out P99 effect across its 13 accepted conversions, despite a large gated-versus-F7 difference. Before interpreting the full sweep, run an **all-keep** control on 2211 and the contrasting 2202: suppress every gated conversion but preserve the capture controller's router, mover, lifecycle and re-layout. Compare the complete event hash, arrival/initial-layout/service-draw hashes and absolute workflow metrics with the stored F7 run. Exact parity supports a collective or redundant conversion explanation; mismatch is an implementation or policy difference to diagnose before further attribution. This amendment uses consumed training traces, does not alter the 99 single-conversion replays, and was recorded before all-keep outcomes were run.

### Grouped mechanism check added before its outcome

Both all-keep controls reproduced F7 exactly. The 2211 leave-one-out outcomes were almost all neutral, indicating interactions or redundant capacity. Before inspecting grouped outcomes, fix five deterministic interventions on the same two consumed traces: allow conversions only in simulated times [60,300), [300,600), or [600,960) seconds, and separately allow only logical nodes {1,7} or only the other eight nodes. Suppress every other conversion opportunity, then allow the original gated controller, mover and scheduled re-layout to continue. The node partition is post-hoc, motivated by the previously observed 2211 slow-cohort locations; it is descriptive, not an unbiased test of those nodes. Match arrival, initial-layout, service-draw and completed-request hashes across arms. Report full-run P99 and mean, shuffle queue-wait P99, moves, conversion count and cross-host MB. These arms test whether a *group* of conversions is sufficient, not the marginal effect of one conversion. They do not test a forced retention policy; persistence remains an observational diagnostic from the 99 paired replays.

The first grouped result on 2211 showed that conversions during [60,300) seconds alone nearly reproduced the full gated P99 reduction. Before running any finer node split, fix two additional descriptive arms on that same consumed trace: permit conversions only in [60,300) and only on node 1, or only in [60,300) and only on node 7. These separate the two locations where the earlier slow cohort queued. They do not change the replica count rule, routing, mover, or re-layout, and they use the same matching checks and metrics. The split is exploratory because both nodes were chosen after inspecting training outcomes; it cannot establish a general node-selection policy.

Also fix two **timing splits** within that successful early interval before their outcomes are inspected: allow only [60,180) or only [180,300) second conversions on seed 2211. The 180-second cut separates conversion decisions well before the previously observed 198–243 s queue burst from conversions around its start. These are exploratory mechanism checks on a consumed trace, not a new performance claim; the complete early arm remains the reference.

### Replacement-timing check added before its outcome

After 97 individual branches, 96 kept the same total conversion count as the native gated run, implying a later replacement conversion. For the two previously selected pilot decisions only (seed 2211 at 197.04 s, seed 2202 at 305.51 s), repeat the forced-keep reconstruction and save the subsequent conversion time, node, donor and recipient sequence, including the first same-node/same-donor replacement and the first conversion of any kind. Compare the sequence to the native gated run and the next scheduled re-layout. These repeats test whether the policy compensates quickly for a skipped conversion; they do not add independent samples or alter the frozen 99-branch analysis.

## Results

### Individual accepted decisions

All 99 accepted conversions across the 12 consumed training traces were reconstructed and replayed once as **convert** (the stored gated run) and once as **keep**. All 99 forced-keep branches matched the state prefix, scenario, arrivals, initial layout, keyed service draws and completed request IDs; the forced keep was applied exactly once and simulator invariants passed. The two all-keep controls below also reproduced F7's complete event hash and metrics exactly. Results are descriptive and not independent across conversions within a trace.

Across the 99 single-decision comparisons, conversion lowered full-run workflow P99 in 10, raised it in 7, and left it unchanged to numerical tolerance in 82. The median P99 change was zero. Of 25 conversions within 10 seconds of a re-layout, 4 helped, 4 harmed and 17 tied. Of 19 before the preregistered burst definition, 3 helped, 5 harmed and 11 tied. Merely being close to a burst or re-layout did not identify a good conversion.

In every one of the 99 paired runs, the extra target replica was absent from the same-node layout snapshot immediately after the next scheduled re-layout. In 98/99 forced-keep runs, the gate later accepted the same total number of conversions as in the stored run; one accepted one more. Two replacement-timing reconstructions explain why: after suppressing the conversion at 197.036 s in seed 2211, the gate made the **same node-7 donor-to-shuffle conversion 0.070 s later**. At 305.505 s in seed 2202, it repeated the same node-1 conversion **0.094 s later**. Thus a single keep usually delays an action briefly and the gate substitutes for it; it does not remove that capacity decision from the run. The next re-layout then resets the local replica-count difference. Queue and workflow effects can still outlast the physical replica change.

### Fixed group controls

These extra controls use only seeds 2211 and 2202, selected earlier to represent a strong improvement and a slight regression. They are descriptive mechanism checks, not new independent replications. Values below are absolute seconds; shuffle is function 2's queue-wait P99.

| Seed | Conversion subset | Accepted | Workflow P99 | Mean | Shuffle queue P99 | Moves |
|---|---:|---:|---:|---:|---:|---:|
| 2211 | F7, no conversion | 0 | 2.159 | 1.070 | 0.994 | 582 |
| 2211 | Gated full run | 13 | 1.405 | 1.007 | 0.313 | 246 |
| 2211 | Early, 60–300 s | 6 | 1.399 | 1.011 | 0.313 | 280 |
| 2211 | Middle, 300–600 s | 3 | 2.159 | 1.067 | 0.994 | 564 |
| 2211 | Late, 600–960 s | 4 | 2.159 | 1.068 | 0.994 | 569 |
| 2211 | Nodes 1 and 7, all times | 13 | 1.405 | 1.007 | 0.313 | 246 |
| 2211 | Other nodes, all times | 0 | 2.159 | 1.070 | 0.994 | 582 |
| 2211 | Early, node 1 only | 2 | 1.773 | 1.037 | 0.634 | 446 |
| 2211 | Early, node 7 only | 2 | 1.657 | 1.031 | 0.587 | 438 |
| 2211 | Early, 60–180 s | 4 | 1.752 | 1.031 | 0.633 | 430 |
| 2211 | Early, 180–300 s | 3 | 1.764 | 1.037 | 0.625 | 439 |
| 2202 | F7, no conversion | 0 | 2.610 | 1.110 | 0.849 | 397 |
| 2202 | Gated full run | 8 | 2.633 | 1.104 | 0.807 | 367 |
| 2202 | Early, 60–300 s | 0 | 2.610 | 1.110 | 0.849 | 397 |
| 2202 | Middle, 300–600 s | 3 | 2.633 | 1.106 | 0.807 | 374 |
| 2202 | Late, 600–960 s | 4 | 2.610 | 1.108 | 0.849 | 394 |
| 2202 | Nodes 1 and 7, all times | 8 | 2.633 | 1.104 | 0.807 | 367 |
| 2202 | Other nodes, all times | 0 | 2.610 | 1.110 | 0.849 | 397 |

In seed 2211, the early group and the node-1-and-7 group each reproduce nearly all of the P99 and shuffle-queue relief of the full gate. Either early node by itself leaves a substantially higher P99; conversions only before 180 s or only from 180–300 s also leave P99 near 1.75 s. This indicates a joint **where-and-when** effect across nodes and intervals, not a single magic swap. It is consistent with the earlier finding that the slow cohort's shuffle work was concentrated on nodes 1 and 7, but the node split was selected after seeing those outcomes.

Seed 2202 gives the counterexample: conversions on nodes 1 and 7 in the middle interval reproduce the full gate's slight P99 regression. They reduce shuffle queue P99 (0.849 to 0.807 s) and total moves (397 to 367), yet workflow P99 rises by 0.022 s. That shows the shuffle queue is not the whole objective; the gain to those tasks can be offset by other workflow paths. The early and late groups make no conversions on nodes 1 or 7 and reproduce F7's P99. Location alone is therefore insufficient; demand state and timing matter.

### Interpretation

The evidence points most strongly to **where and when together**. Useful conversions relieve a node-local shuffle queue early enough for upcoming work, and the two relevant nodes can complement one another. The same node group can also worsen P99 on another trace when applied during a different demand interval. Before re-layout, conversion counts alter queues and moves; at re-layout, the extra local replica count disappears. A single conversion is usually replaced within about a tenth of a simulated second when it is kept, so the registered one-at-a-time replay estimates a small timing shift, not the value of removing that conversion for the rest of the run.

These data do **not** show that longer retention would help. The periodic re-layout erases the converted replica-count advantage in every paired branch, but this study did not force the next layout to preserve it. Any retention claim requires a separate matched intervention. For a transformer, the concrete candidate is to predict *which node will face shuffle demand and when* from the visible unfinished workflows and recent arrival history; a set scorer can compare feasible donor conversions. It should be tested against the fixed gate on fresh training traces, because the two group examples are not enough to establish a generalizable rule.

### Completeness and files

The local result audit found 99 accepted decisions, 99 unique replay summaries and 99 per-request delta files; all 14 fixed time/node group arms, both all-keep parity controls and both replacement-timing checks completed. Raw captures and compact outcomes are under the ignored local directory `results/host-network/f7-accepted-conversions-v1/`; the implementation is in `testbed/diag/f7_accepted_conversion_replay.py`, `testbed/diag/f7_accepted_conversion_groups.py` and the adjacent report/check scripts. The workspace did not pass through a commit or push.

## What stays open

- Whether the joint node-and-timing pattern replicates on fresh training traces.
- Whether a retention rule that carries a useful local allocation through re-layout improves P99 without harming donor workflows.
- Whether the same learned signals generalize beyond this MapReduce trace set.
