---
title: "F7 shuffle convergence early-warning validation"
type: synthesis
created: 2026-12-06
updated: 2026-12-06
status: review
author: llm
---

# F7 shuffle convergence early-warning validation

## Question and scope

On fresh MapReduce development traces, can a decision-time estimate identify additional shuffle joins that will become ready at a candidate node before its next nominal re-layout, while only one or two distinct workflows are already queued there? The study validates the early-warning signal. It does not evaluate whether converting a donor improves P99.

Run the frozen F7 controller with its router, mover, lifecycle and scheduled re-layout active. At the diagnostic conversion hook, force `keep` so the observer cannot change the run. Use the same HOST-1 network, CAP-W2 capacity, 10 logical nodes, Azure 2019 arrivals, nominal rho 0.5 uncapped, 60 s warm-up, 900 s measurement and 600 s maximum drain as the timing-conversion study.

## Fresh trace reservation

Reserve four MapReduce trace windows using identifier metadata only. Scan result files and reservation manifests under the repository `results/` and `~/testbed-results/`, including gzip and JSONL. Do not read outcome metrics during selection. Exclude every used or reserved seed, held-out seeds 7–10, all traces reserved by the timing-conversion study including its unopened sequence split, and any same-row window starting less than 60 minutes from a known window. Select the first four available seeds starting at 2400. Record row, offset, scan counts and exclusions in the ignored result reservation artifacts before any run outcome is opened.

## Frozen early-warning signal

At every eligible local shuffle conversion hook, count distinct workflows already queued on that node. Count eligible opportunities by four measurement-window quartiles and queue buckets 1, 2, and 3 or more. Record the earliest eligible state in each quartile and queue bucket, with absent buckets left missing. Capture every feasible donor option for the sampled state. Report the full opportunity counts as well as sampled states.

For each sampled state, inspect active shuffle joins whose F7 plan assigns them to the candidate node and whose decision-time `pending` count is exactly one map input. Identify the missing map parent from task state. Estimate its remaining execution only when it is already running, using the empirical mean residual among map durations completed before the snapshot and longer than the current elapsed time. If that conditional sample is empty, shrink to the mean of previously completed map durations and mark the fallback; if there is no completed sample, use the profile mean and mark it separately. Add HOST-1 transfer time from the running map replica's node to the candidate node. A prediction is within the warning horizon when estimated execution plus transfer is no greater than the time remaining to the next nominal re-layout. Joins whose missing map parent has not started are counted as not yet forecastable; report them separately. Do not use future arrivals, service durations, task completions, task-ready times or actual re-layout callbacks as inputs.

For each feasible donor, report its remaining local replicas, distinct active workflows with an unstarted donor task planned to the candidate node, how many such tasks are ready, and how many have exactly one upstream input remaining whose parent is already running. Apply the same past-only residual-plus-HOST-1-transfer estimate to those one-input tasks and count how many are predicted to need that donor before the next nominal re-layout. These are decision-time donor-pressure indicators. They do not form a conversion score.

For every sampled decision, also save each eligible shuffle node's replica availability (including busy-replica ages), queue length and task IDs, incoming planned work, input-transfer time, and current queue/service estimate. Save F7's feasible donor scores and all active workflow/task inputs used by the signal. Do not serialize the event heap or scheduled task completions.

## Sampling and outcomes

Use the first eligible state per trace × measurement quartile × queue bucket. The resulting maximum is 12 states per trace. Save the active workflow graphs, task states, queues, replica counts, candidate node, feasible donors, decision-time features and hashes, excluding scheduled future events and future outcomes. Force `keep` at every hook so the observer cannot change F7's trajectory. Compare each forecastable recipient join and donor task with its eventual first-ready time and node. A prediction is correct if the task first becomes ready at the candidate node before the recorded next nominal re-layout time. Record actual readiness time, whether it starts there, and any pre-start move. These future fields are labels only. Report forecastable and not-yet-forecastable work separately. For pooled prediction accuracy, count each `(trace, request, task, candidate node, role)` once, using its earliest sampled forecastable state; retain all state-level opportunity counts separately.

Before freezing the implementation, run one parity-only engineering pilot on previously used seed 2390. Exclude it from all fresh-trace counts and accuracy summaries. Require the observer-only F7 run and a matched native F7 run to match arrivals, initial layout, service-draw hash, event hash, completion counts and mean/P50/P99 exactly. Then freeze protocol, reservation and source hashes before opening any of the four reserved outcomes. Report missing strata without substitution. Stop a cell at 45 minutes or on any parity failure, invariant failure or incomplete request cohort.

Primary descriptive measures are eligible opportunity counts, coverage of queue buckets, early-warning precision and recall for forecastable recipient joins becoming ready before the re-layout, and median absolute arrival-time estimation error. Report the same three accuracy measures separately for forecastable donor tasks. Report per-trace values and pooled counts, plus donor replica counts and decision-time demand indicators. Do not count repeated workflow appearances across snapshots as independent workflows.

Advance to a prospective conversion-rule test only if at least three of four traces contain the same sampled state with a one- or two-workflow queue and forecastable work for at least one feasible donor, and both the recipient and donor forecasts separately achieve pooled precision of at least 70%, recall of at least 50%, and median absolute timing error of at most 0.25 s. Otherwise stop and report which condition failed. These thresholds evaluate prediction of near-term demand, not P99 benefit or the value of a conversion.

## Evidence base

The descriptive analysis of eight material states and 28 saved strata is in [[f7-timing-aware-conversion-results]]. The current trace reservation and implementation are not used to select these thresholds.

## What stays open

Whether this past-only signal generalizes to fresh traces and whether predicted shuffle convergence, combined with donor pressure, identifies conversions that improve whole-workflow P99.
