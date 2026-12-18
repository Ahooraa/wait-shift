---
title: "Cross-workflow reset opportunities and simple scorer"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: draft
author: llm
---

# Cross-workflow reset opportunities and simple scorer

## Evidence base

[[f7-cooldown-reset-gain-diagnosis]] found two isolated MapReduce opportunities on consumed traces. The conversion policy applies only to join tasks: ML's current DAG has no join; MapReduce, Video and ExCamera do. This study tests a transparent scorer before any transformer training. The adaptation extends the frozen count-decrease reset to each workflow's join functions; it is a new cross-workflow experiment, not evidence that the earlier MapReduce rule has already generalized.

## Registered design

Reserve 12 new development seeds and disjoint Azure windows via metadata and audit historical metadata before outcomes. Assign three seeds each, in order, to ML, MapReduce, Video and ExCamera. Exclude all earlier reserved validation windows and held-out seeds 7–10. Use HOST-1, CAP-W2, 10 nodes, uncapped nominal load 0.5; warm-up 60 s for all four workflows, followed by 900 s measurement and up to 600 s drain. ExCamera's warm-up differs from the earlier live setup and is disclosed. F7 routing, sizing, scheduled layout and mover remain unchanged. The experimental gated conversion policy only considers join tasks.

Per trace run F7, the existing gated conversion policy with its unchanged cooldown, and a generalized reset rule applied to all eligible join functions. Match arrivals, initial layout, keyed service draws and completed workflow IDs; check invariants and count unfinished workflows. Report full-run P99, mean, P50, donor queue waits, moves, cross-host MB per completed workflow, number of resets and opportunities. ML is a structural negative control: no join implies no conversion opportunity. Do not equate no action with a failure to improve.

For scoring, from each unchanged-cooldown gated run, capture qualifying post-re-layout states where an active join-target cooldown is present and the local join-replica count fell. From each trace select at most two states: first qualifying state before the measurement midpoint and first at or after it; tie-break by time, then node, then function. Include every selected state whether or not a donor is immediately available. Replay each from the beginning with exactly that one cooldown reset; no other reset is allowed. Confirm the same decision prefix and observable state, arrivals, initial layouts, service draws and workflow cohort. Follow all workflows through completion, and record P99 change, individual workflow gains/losses, donor wait, moves and cross-host MB. Report all failures and no-op branches.

The prespecified feature scorer uses only state at re-layout: per-node join-target and donor work estimated from unfinished assigned workflow tasks, remaining busy work, and the controller's trailing-rate 60 s work; replica counts, currently idle feasible donors, and cold-start delay. For each currently feasible donor compute `before=max(target_work/target_count, donor_work/donor_count)` and `after=max(cold_start+target_work/(target_count+1), donor_work/(donor_count-1))`; score reset by the maximum `before-after`, and keep when the score is nonpositive or no donor is feasible. This is a fixed heuristic in work-seconds, not a trained model or a direct P99 forecast. Report scores and paired outcomes for all states; report predicted-vs-observed direction, including zero and no-op cases, and rank agreement only if at least four non-identical outcomes exist. A material win/harm is at least 1% of the control P99; report all absolute differences and individual workflow costs. Do not tune on these states. Use leave-one-workflow summaries only when enough independent traces and classes exist; otherwise state that the sample is insufficient. Train no model in this study.

The development question is whether material P99 wins recur on multiple traces and whether the fixed scorer distinguishes wins from ties/harms without relying on future information. A transformer is justified for subsequent testing only if choices recur, outcomes vary, and the simple scorer leaves a measurable selection gap. Prespecified seed and state counts are exploratory, not statistical guarantees. Stop each cell after 45 minutes and report missing or incomplete outcomes. Freeze source, reservation, profile, trace-cache and protocol hashes before running. Formal evaluation traces stay closed.

## What stays open

The trace-selected small sample does not establish generalization, and the simple heuristic is only one possible comparator. Larger independent samples, overhead and live-emulation validation remain future work.
