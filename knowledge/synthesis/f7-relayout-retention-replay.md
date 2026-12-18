---
title: "F7 Re-layout Retention Replay"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: review
author: llm
---

# F7 re-layout retention replay

## Evidence base

This is a registered, descriptive follow-up using the 12 already-consumed MapReduce training traces from [[f7-accepted-conversion-replays]]. It does not open reserved validation traces. The question is whether preserving one converted shuffle replica for one extra 60-second re-layout interval improves full-workflow P99 when the scheduled F7 layout would remove that capacity.

## Frozen protocol

Use the same trace, arrival sequence, initial layout, and keyed service draws as the accepted-conversion study. Observe each scheduled F7 re-layout. A candidate event requires all of the following at that decision: (1) at least one accepted donor-to-shuffle conversion on that node since the preceding scheduled re-layout, (2) F7's proposed layout reduces the node's shuffle replica count relative to its current count, and (3) the node has at least one queued shuffle task. This operationalizes elevated local demand using the queue visible at the re-layout.

Count every qualifying event in each trace. For the first qualifying event per trace, choose the node with the largest local shuffle queue, breaking ties by lower node index. Pair two deterministic reruns from that exact pre-layout state. The release arm applies F7's proposed layout. The retain arm keeps one existing shuffle replica on that node for one additional 60-second interval by exchanging it for a feasible donor replica on the same node. Select a donor from the functions F7's proposal adds at that node, requiring an empty local donor queue, at least one remaining cluster-wide donor replica, and a resulting weighted row load within node capacity. Choose the greatest-weight feasible donor, then the lowest function index. If none qualifies, record the event as non-actionable and do not substitute another donor.

The retain arm protects that one shuffle replica from later donor conversion until the next scheduled re-layout. At that next re-layout, F7 resumes normally. Both arms keep F7 routing, request moves, lifecycle, all other conversions, and scheduled re-layout decisions active. Verify identical event-prefix hashes at intervention, trace metadata, arrivals, initial layout, keyed service draws, complete request-ID sets, and simulator invariants. Report failed or incomplete pairs without replacement.

Primary outcome is arrival-to-completion workflow P99 in absolute seconds for the complete measured request cohort. Also report per-seed mean and P50, all paired per-request latency changes, shuffle and donor queue-wait distributions by function, number of workflows helped/harmed, moves, cross-host MB per completed workflow, and the number of qualifying and actionable re-layout decisions. Show outcomes for every affected workflow so a faster shuffle task cannot hide a slower downstream workflow.

The study is descriptive because it reuses consumed development traces. Do not train or tune a transformer from these results. A retention opportunity is supported only if qualifying events recur across traces and the paired retain arm improves full-workflow P99 without concentrating substantial losses in other workflows.

## Harness check and initial outcomes (3 December 2026)

The release instrumentation reproduced the archived event hash, arrival and initial-layout hashes, service draws, and request outcomes on seeds 2200, 2207, 2209 and 2211. All 12 registered release traces completed. Five node decisions qualified across four traces; the first qualifying decision was actionable on three traces. Seed 2202 had no eligible donor at its first qualifying decision. Seeds 2207, 2209 and 2211 have matched retain branches: their event-prefix and observed pre-layout state match; the actual applied layouts implement the specified exchange and fit the weighted capacities; service-draw hashes and complete request cohorts match. The paired cohorts contain 25,920, 30,798 and 34,816 workflows respectively. The focused harness tests passed.

| Seed | Release P99 s | Retain P99 s | Release mean s | Retain mean s | Release moves | Retain moves | Release cross-host MB | Retain cross-host MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2207 | 2.0198 | 2.0071 | 1.1270 | 1.1277 | 620 | 557 | 539.40 | 543.66 |
| 2209 | 2.2891 | 1.8611 | 1.0751 | 1.0509 | 509 | 505 | 467.21 | 467.50 |
| 2211 | 1.4050 | 1.4058 | 1.0066 | 1.0061 | 246 | 245 | 254.50 | 260.69 |

These are descriptive development results, not evidence of a repeatable P99 improvement: retention helped P99 strongly on one trace, slightly on another and worsened it slightly on the third. Individual workflows can lose time even when aggregate P99 improves; the largest retain-minus-release losses were 0.7293, 1.6796 and 0.5740 seconds respectively. Paired per-request results and task traces are saved under `results/host-network/f7-relayout-retention-v1/` for the fuller donor-wait and downstream analysis.

## Paired workflow and task trace inspection (3 December 2026)

On seed 2209, the intervention at 732 s retained a second shuffle replica on logical node 2 by foregoing one proposed reduce replica there. On the 3,230 workflows arriving in the next 60 s, mean makespan fell from 1.5879 s to 1.3154 s and P99 from 2.7893 s to 2.2942 s. Among shuffle tasks first queued in that interval, mean queue-to-start time fell from 0.5125 s to 0.2078 s; reduce tasks' mean rose from 0.0202 s to 0.0510 s. These task waits are queue-to-start durations, which can include pre-start moves; they are not additive workflow critical-path components. Several parallel tasks can overlap.

For example, workflow 27180 arrived 42.396 s after the intervention. Its shuffle waited 1.693 s in the release branch and started immediately in the retain branch, on the same logical node; workflow makespan fell from 2.641 s to 0.904 s. Its task execution draws matched and neither branch moved its tasks before execution. This example supports a queueing explanation for its improvement, not a transfer-time explanation.

At 792 s F7's own subsequent decisions still differed: the retained branch had an extra shuffle replica at node 2 but one fewer at node 7. At 852 s the layouts matched. Nevertheless, for workflows arriving 120–180 s after the intervention, P99 increased from 1.3241 s to 2.0227 s. For shuffle tasks first queued during 852–912 s, mean queue-to-start time at node 6 rose from 0.023 s to 0.194 s (P99 0.223 s to 1.477 s). Workflow 29495's makespan grew from 0.818 s to 2.497 s; its shuffle wait on node 6 grew from 0.001 s to 1.663 s. The state history and routing can differ after the intervention even when later layouts match; these observations do not establish which of those differences caused the later queue.

Seed 2207 shows the donor-side risk clearly: the retained replica displaced split capacity, and the mean queue-to-start time of split tasks first queued in the next interval increased from 0.0604 s to 0.1258 s. Some later workflows were also harmed by reduce queueing. Seed 2211 also shows individual shuffle improvements and split-related harms, although its full-run P99 changed little. Full-run cross-host traffic rose from 467.21 to 467.50 MB on 2209, 539.40 to 543.66 MB on 2207, and 254.50 to 260.69 MB on 2211.

The paired traces support the mechanism “avoid prematurely removing busy shuffle capacity”, with a demonstrated cost to donor stages and downstream effects. They do not establish that a fixed one-interval hold is safe or that the later node-6 queue was caused by a particular router or mover decision. A future rule would need to consider both recipient and donor demand and the evolving cluster state; it needs fresh traces for any prospective claim. The descriptive inspection script is `output/data-analysis/f7_retention_trace_inspect.py`.

## Seed 2209: later node-6 queue (3 December 2026)

The paired traces expose an interaction between the experimental conversion rule, its 60 s per-node/per-target cooldown, and F7's re-layout. In the retain branch, the conversion rule added a shuffle replica on node 6 at 848.050 s by converting a reduce replica. The re-layout at 852 s removed that additional shuffle replica: afterward both branches had the same node-6 layout `[7, 13, 1, 3]` (map, reduce, shuffle, split). In the release branch, an eligible conversion at 859.008 s added a shuffle replica on node 6 by converting a map replica. In the retain branch, a conversion check at that same time saw four queued shuffle tasks but the prior node-6/shuffle conversion was only 10.958 s old, so the 60 s cooldown stopped the check before donor scoring.

A separately instrumented retain replay reproduced the saved event hash, arrival and completion counts, makespan metrics and service-draw hash. During 855–865 s it recorded 281 node-6/shuffle conversion checks stopped by this cooldown; these are checks, not 281 distinct workflows. The trace proves the cooldown prevented scoring at those checks, not that any particular suppressed conversion would have passed the later gate or improved workflow latency.

For shuffle tasks executing on node 6 without pre-start moves, the retained branch had six still waiting at 865 s; the release branch had none. The affected workflow 29495 reached the node-6 shuffle queue at 862.654 s in both branches. It started at 862.655 s in release and 864.317 s in retention, with no pre-start move. Among 725 matched shuffle tasks first ready between 856 and 870 s in the release branch, 208 executed on node 6 in both branches; 23 went from node 6 in release to another node in retention, and none went from another node to node 6 in retention. These are execution-node comparisons, not complete records of the original routing decisions. Moved tasks are excluded from the reconstructed queue count.

Thus, changed destinations alone do not explain this example: the same workflow reached the same node at the same time and waited longer in retention. The earlier intervention changed later controller history, after which a conversion was removed by re-layout while its cooldown remained active. This identifies a testable coordination problem; establishing that resetting or changing the cooldown improves end-to-end P99 requires a matched counterfactual, including its effects on donor functions and later workflows. Scripts `output/data-analysis/f7_retention_node6_trace.py` and `output/data-analysis/f7_retention_cooldown_trace.py` reproduce the descriptive analysis and the parity-checked instrumented replay.

## Registered cooldown-reset follow-up (3 December 2026)

On the three consumed, actionable development traces 2207, 2209 and 2211, compare the previously saved unchanged cooldown with a reset variant, separately for both release and retain. This is a descriptive, hypothesis-generating study because the traces informed the rule; reserved traces remain closed. The variant clears an active node/shuffle cooldown immediately after a scheduled re-layout only if the actual local shuffle count decreases at that re-layout. A local count decrease is an observable proxy for removal of a converted replica; container identity is not tracked, so the rule cannot prove which replica was removed. It does not force any conversion; the existing checks and gate still decide. No reset occurs for increases, unchanged counts, inactive/expired cooldowns, other functions, or mover ticks. Record each reset.

Reuse the six existing release/retain runs as controls. Run six matched reset cells with the same trace, arrival sequence, initial layout, keyed service draws, and the same release/retain intervention rules. Reset decisions may change the state before an intervention, so verify branch-specific intervention availability and flag missing, changed, or non-actionable interventions instead of claiming identical intervention states. Require identical completed request IDs, no unfinished workflows, matching service draws and simulator invariants. Report per-seed full-workflow mean, P50, P99 and completion counts, request-level wins/losses and largest loss, shuffle and donor queue waits, moves, cross-host MB per completed workflow and reset/conversion events. For 2209 inspect the 848/852/859 s sequence and later 120–180 s arrival cohort. Stop a cell at 45 minutes and report failures. No transformer is trained in this follow-up.
