---
title: "Frozen simple scorer for local replica conversions"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# Frozen simple scorer for local replica conversions

## Question and decision rule

On fresh MapReduce development traces, can a fixed past-only scorer distinguish when the same feasible local donor-to-join conversion helps or harms full-cohort workflow P99? Compare exactly two actions at each state: keep the current layout or convert the highest-ranked feasible donor according to the existing node-join score. The scorer chooses conversion if its predicted gain is positive and keep otherwise; ties select keep.

For recipient and donor, use the existing function-work estimate: nominal work of already assigned unfinished tasks, remaining nominal busy work, and trailing arrival-rate work over 60 seconds. Divide by the local replica count (minimum one), and use the existing scorer's maximum of recipient and donor pressure before versus after conversion, including recipient cold-start time. Multiply that difference in seconds by `min(1, max(0, seconds_to_next_relayout)/60)`; this fixed factor expresses how long the current layout can persist. The scorer sees only state available at that decision, never future arrivals, future service durations, final-tail membership or replay results. This is a simple hypothesis-driven comparator, not a fitted model and not a claim that the score equals actual workflow seconds saved.

## Sampling and matched replays

Reserve four new training-only MapReduce trace windows using metadata only; exclude used and held-out seeds 7–10, formal evaluation identifiers, and same-row windows within 60 minutes. Use HOST-1, rounded CAP-W2, 10 nodes, rho 0.5 uncapped, 60 s warm-up, 900 s measurement and 600 s maximum drain. Freeze source, protocol and reservation before outcomes. Keep F7 sizing, routing, lifecycle, mover and scheduled re-layout enabled.

At the existing gated conversion decision hook, consider states with at least one feasible donor. Preselect up to four states per trace without outcome information: the earliest gate-accepted and the earliest gate-rejected feasible state in each of two equal 450-second measurement-window bins. A state may be selected only once; missing strata stay missing. Use the same candidate and capture the decision-time features and exact prefix/state hashes. Include zero or negative score candidates when feasible. Report total eligible opportunities and stratum counts so this intentionally stratified sample is not presented as representative of all decisions.

At each selected state, reconstruct the native gated run and require the complete event hash, arrival/initial-layout and keyed service-draw hashes, measured request IDs and metrics to match its capture. From the identical prefix force keep once or force the selected feasible donor conversion once, then let the same gate, router, mover and re-layout continue. Record whether future actions replace the intervened conversion: this may make the test measure a small timing change rather than preventing later conversions. Require one intervention, equal decision prefix and observable state hashes, feasible capacity, all request IDs and arrivals matched, and complete request cohorts. Preserve failures and do not replace states or traces. Cap every run at 45 minutes.

## Outcomes and stopping rule

Primary outcome is full measured-cohort arrival-to-completion P99 in absolute seconds for keep and convert. A material win or harm is at least 1% of the keep P99, otherwise classify the state as a tie. Report the frozen scorer's choice, correct and wrong material rankings, ties, false conversions, missed wins, absolute P99 difference, conversion frequency and state coverage by trace and stratum. Count matched branches separately from independent traces. Report workflow wins/losses, largest individual loss, donor-function queue-to-start and task completion changes, cross-host MB per completion, and time to next re-layout. A no-op result is not proof of correct ranking.

Treat the scorer as showing prospective signal only if at least four distinct traces each provide a valid non-tied state, the scorer ranks at least 75% of all non-tied states correctly, at least three traces show a correctly ranked material win, and it makes no more false conversions than correct material wins. Otherwise stop before transformer training and state which condition failed. Small samples and repeated states within traces limit inference; results remain exploratory development evidence. No formal evaluation traces are opened.

## Evidence base

[[f7-gated-trajectory-results]] found policy-level P99 gains with observable recipient and donor features, but did not compare alternative decisions. [[f7-accepted-conversion-replays]] found that an accepted conversion is often rapidly replaced after a forced keep, making single-action effects small. The present test measures that limitation explicitly.

## What stays open

Whether a simple past-only score can identify useful conversions and whether a graph/set model adds value beyond it.
