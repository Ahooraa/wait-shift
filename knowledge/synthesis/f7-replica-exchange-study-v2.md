---
title: "F7 local donor-to-queue exchange study, revised control sampling"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# F7 local donor-to-queue exchange study, revised control sampling

## Research question

Across ML, MapReduce, Video and ExCamera, when F7 has local work waiting or visible work approaching, does keeping its proposed layout, removing an idle donor replica, or converting that same idle donor into recipient capacity change full-cohort arrival-to-completion P99?

## Registration

Use F7 with HOST-1, CAP-W2 rounded, 10 logical nodes, Azure 2019 F1 development arrivals, uncapped nominal load 0.5. Reserve three fresh development traces per workflow by metadata only, avoiding all recorded seeds and trace windows and held-out seeds 7–10. Use 60 s warm-up, 900 s measurement, and at most 600 s drain. Do not open formal evaluation traces. The earlier v1 reservation and its seed-2330 parity pilot are excluded from outcomes.

The outcome traces are ML seeds 2359, 2345, 2346; MapReduce 2348–2350; Video 2351–2353; and ExCamera 2356–2358. Seed 2344 was used only for the v2 parity pilot and is excluded; metadata-only scanning selected seed 2359 as its replacement before any outcome run. The pilot freeze is retained separately for audit. The frozen manifest carries the reservation hash and this amendment.

Keep F7's routing, sizing, re-layout, request mover, queue discipline and lifecycle fixed. Inspect every scheduled re-layout and between-re-layout mover decision during the measured 900 s. At each decision, record local queues, incoming work, unfinished upstream tasks by node and function, replica states, donor pressure, the F7 proposed layout and time. A queue-pressure opportunity has local queued work and no idle replica of that function at the node. An ordinary anticipatory control has no local queue, but has incoming or unfinished-upstream work visibly assigned to the function at that node. Also count queued states with an idle replica and donor-infeasible pressure states.

A donor must be an idle replica of another function on the same node, with no donor queue, incoming work or unfinished-upstream demand there. The proposed layout must retain at least one donor replica cluster-wide. Both removing the donor and converting it to recipient capacity must satisfy per-node weighted capacity. Select the recipient by greatest observable demand tuple: opportunity states use (queued, incoming, unfinished-upstream), while control states use (incoming, unfinished-upstream, queued). Break ties by lower node and function index. Select the donor by least local observable pressure, then lower function index. Record every opportunity, control and infeasibility throughout the trace.

Within each of four strata (scheduled/between-re-layout × first/second half of the measurement window), replay the first feasible opportunity state and first feasible ordinary anticipatory-control state, up to eight sampled states per trace. If a stratum has none, record zero and do not substitute another state.

At every sampled state compare exactly three branches from the same event prefix and state: (1) keep F7's proposed layout; (2) remove the selected idle donor; (3) replace that same donor with one replica of the selected function on the same node. For an opportunity state this is the queued function. For an ordinary control it is the function with visible incoming/upstream demand. At between-re-layout decisions, the F7 layout is the current layout. After the single intervention, F7 continues normally, including later moves and re-layouts. Require matched arrivals, initial layout, keyed task-duration draws, request cohort, and a verified native replay. Report failed and infeasible states without replacement.

The primary outcome is full measured-cohort workflow P99 from arrival, in absolute seconds, computed separately for every trace and branch. A material win is a P99 reduction of at least 1% relative to the matched keep-F7 branch. Report paired change from keep-F7 for removal and conversion, plus paired conversion-minus-removal. Report completed/arrived counts and cross-host MB per completed workflow for every branch. Also report event opportunity frequencies, ordinary-control frequencies, sampled states, action feasibility and branch completion by workflow and trace. The result is a counterfactual screen, not an estimate of a combined deployable policy. No training occurs in this study.

## Decision rule

Advance to a frozen simple scorer study only if conversion produces material full-run P99 wins versus both keep-F7 and removal on at least two fresh traces in at least two workflows, without an incomplete matched cohort. Cross-host MB is diagnostic and does not override the P99 decision. If the criterion fails, preserve the measured opportunity counts and stop before transformer training.

## Stop and reproducibility

Freeze trace reservation, action selection, sampling strata, sources and settings before outcomes. Each trace run has a 45-minute ceiling and a heartbeat. Replays must match the captured pre-action event prefix and state, arrivals, initial layout and service draws; all three branches must complete the same request cohort. Keep failed attempts and original data. Use whole traces per machine and verify source/input checksums before dispatch.

## Evidence base

The first registered screen sampled four fixed times and replayed only removal actions. A post-result audit found candidate opportunities it had not replayed. A parity pilot for the first continuous scan then found no ordinary control state under its queued-plus-idle definition on seed 2330. This revision instead defines the ordinary control prospectively as no local queue with visible incoming or unfinished-upstream work. The seed-2344 parity pilot then verified this revised sampling and three-way replay, finding both feasible pressure opportunities and ordinary controls across the trace. Because the pilot consumed one reserved ML trace, seed 2344 is excluded from outcomes and was replaced by seed 2359 through another metadata-only scan before the outcome freeze. The pilot outcomes are descriptive implementation checks and are not included in the study tables.

## What stays open

Whether a feasible local exchange produces repeatable full-workflow P99 gains, whether the same observable state predicts those gains across workflows, and whether such a signal justifies a Graph–Set scorer remain open until the registered outcomes are reported.
