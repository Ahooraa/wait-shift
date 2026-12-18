---
title: "F7 local donor-to-queue exchange study"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# F7 local donor-to-queue exchange study

## Research question

Across ML, MapReduce, Video and ExCamera, when F7 has local work waiting, does keeping its proposed layout, removing an idle donor replica, or converting that same idle donor into a replica of the queued function change complete-cohort arrival-to-completion P99?

## Registration

Use F7 with HOST-1, CAP-W2 rounded, 10 logical nodes, Azure 2019 F1 development arrivals, and uncapped nominal load 0.5. Reserve three fresh development traces per workflow by metadata only, avoiding all recorded seeds and trace windows and held-out seeds 7–10. Use 60 s warm-up, 900 s measurement, and at most 600 s drain. Do not open formal evaluation traces.

Keep F7's routing, sizing, re-layout, request mover, queue discipline and lifecycle fixed. Inspect every scheduled re-layout and between-re-layout mover decision during the measured 900 s. At each decision, record local queues, incoming work, unfinished upstream tasks by node and function, replica states, donor pressure, the F7 proposed layout and time. A local queued target has queued work and no idle replica at that node. An ordinary queued control has queued work and at least one idle replica there. An exchange candidate requires an idle donor of another function on the same node, no donor queue/incoming/unfinished-upstream work there, remaining cluster-wide donor coverage, and a feasible post-action weighted node capacity.

Count every feasible opportunity and ordinary queued-control state across each complete trace. Within each of four strata (scheduled/between-re-layout × first/second half of the measurement window), replay the first eligible opportunity and first eligible ordinary state, up to eight sampled states per trace. If a stratum has none, record zero and do not substitute a different state. Select the recipient by greatest tuple (local queue length, incoming tasks, unfinished upstream tasks), with lower node and function indices breaking ties. Select the donor by least local observable pressure, then lower function index. These rules use only state visible at decision time.

At every sampled state compare exactly three branches from the same event prefix and state: (1) keep F7's proposed layout; (2) remove the selected idle donor; (3) replace that same donor with one replica of the selected queued function on the same node. At between-re-layout decisions, the F7 layout is the current layout. After the single intervention, F7 continues normally, including later moves and re-layouts. Require matched arrivals, initial layout, keyed task-duration draws, request cohort, and a verified native replay. Report failed and infeasible states without replacement.

The primary outcome is full measured-cohort workflow P99 from arrival, in absolute seconds, computed separately for every trace and branch. Report paired change from keep-F7 for removal and conversion, plus paired conversion-minus-removal. Report completed/arrived counts and cross-host MB per completed workflow for every branch. Also report event opportunity frequencies, ordinary-control frequencies, sampled states, action feasibility and branch completion by workflow and trace. The result is a counterfactual screen, not an estimate of a combined deployable policy. No training occurs in this study.

## Decision rule

Use the results to decide whether local queue-to-donor exchange deserves a frozen simple scorer study. Require material full-run P99 wins for conversion versus both keep-F7 and removal on at least two fresh traces in at least two workflows, without an incomplete matched cohort. Cross-host MB is diagnostic and does not override the P99 decision. If the criterion fails, preserve the measured opportunity counts and stop before transformer training.

## Stop and reproducibility

Freeze trace reservation, action selection, sampling strata, sources and settings before outcomes. Each trace run has a 45-minute ceiling and a heartbeat. Replays must match the captured pre-action event prefix and state, arrivals, initial layout and service draws; all three branches must complete the same request cohort. Keep failed attempts and original data. Use whole traces per machine and verify source/input checksums before dispatch.

## Evidence base

[[f7-replica-action-results]] showed possible P99 changes but sampled four fixed times and replayed only removal actions. [[f7-replica-action-timing-audit]] found that local exchanges were feasible in sampled states across all workflows, while MapReduce tail arrivals were outside sampled post-decision minute windows. Earlier MapReduce retention and donor-conversion studies showed both substantial gains and donor-stage regressions. This registration therefore samples queue-driven opportunities and ordinary queued states throughout each trace and distinguishes removal from conversion at the same state.

## What stays open

Whether a feasible local exchange produces repeatable full-workflow P99 gains, whether the same observable state predicts those gains across workflows, and whether such a signal justifies a Graph–Set scorer remain open until the registered outcomes are reported.
