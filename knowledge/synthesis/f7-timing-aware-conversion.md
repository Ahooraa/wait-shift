---
title: "Timing-aware F7 replica-conversion study"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# Timing-aware F7 replica-conversion study

## Research question and scope

On fresh MapReduce development traces, can a fixed past-only rule improve the timing of F7's local idle-donor conversions, and do the tested conversion choices materially reduce complete-workflow arrival-to-completion P99? The study holds F7 sizing, routing, request mover, lifecycle and scheduled re-layout fixed. It changes only the decision at the existing local conversion hook. The learned-model question is conditional: transformers are considered only if the frozen simple rule leaves repeatable useful choices unranked.

Primary outcome: full measured-cohort workflow P99 in seconds, measured from request arrival. Diagnostics: cross-physical-host MB per completed workflow, donor-function queue-to-start waiting, later conversions and re-layouts, request moves, per-workflow gain/loss and largest individual loss. No claim is made from task wait alone.

## Stage 1: metadata reservation and frozen rule

Reserve eight unused Azure trace windows from metadata only: four Stage-1 MapReduce traces and four disjoint traces reserved for a conditional Stage-3 sequence test. Scan result metadata and reservation manifests under the repository `results/` and `~/testbed-results/` trees, including compressed and line-oriented JSON. Exclude every previously used or reserved seed, held-out seeds 7–10, and any same-row window starting less than 60 minutes from a previously used/reserved window. Selection is deterministic from the first available seed. Do not inspect outcome metrics during selection. The Stage-3 split remains unopened unless the registered sequence condition is met.

Fixed scenario: Azure 2019 trace arrivals; MapReduce; nominal load 0.5 uncapped; ten logical nodes; rounded CAP-W2; HOST-1; 60 s warm-up; 900 s measurement; up to 600 s drain. Every full run must complete the same request cohort.

At an eligible local conversion hook, retain only the existing feasible candidate set. A donor must have an idle instance, at least one other local replica after conversion, no queued donor work, and sufficient rounded weighted capacity; the existing target-idle, target-pending and cooldown guards remain. `keep` is an explicit action.

The fixed scorer uses no future arrivals, service durations, final-tail membership or later controller events. For each recipient and donor it starts from F7's current unfinished-work estimate: already assigned but unstarted workflow tasks (including tasks blocked by upstream dependencies), nominal residual work for busy tasks, and a 60-second demand forecast. Replace the forecast's scenario-rate term with a past-only local rate: count distinct tasks that became ready and were enqueued at that node/function in the trailing 60 s, shrunk toward the simulator's current past-only rate using a fixed 30 s prior exposure. A task is counted once, at its first ready enqueue and final chosen node. The recent-arrival history is recorded online; unfinished tasks whose upstream inputs are still pending remain represented in F7's separate unstarted-work term. No future task, service draw or controller callback is read.

For a candidate, compute the maximum of recipient and donor projected pressure before and after the exchange. Recipient-after includes its measured cold-start delay; donor-after uses the remaining replicas. The net pressure reduction is `gain_s`. The time-adjusted value is `gain_s × min(1, max(0, seconds_to_next_nominal_relayout)/60)`. Convert the highest-valued feasible donor only when both (a) at least 30.0 s remain before the nominal re-layout and (b) time-adjusted value is at least 0.05 s. Otherwise choose `keep`. Ties between donors use the smaller donor function ID. The actual later re-layout callback is recorded only as an outcome; it never enters the decision.

Before outcomes, unit checks cover the 29.999/30.000/30.001 s lifetime boundary, values just below/at/above the 0.05 s benefit threshold, candidate feasibility, and that recent-history features are cut off at `sim.now`. The run logger keeps the simulator's same-host/cross-host transfer counters but skips container-second integration, which is not an outcome in this study and otherwise scans all instances at every event; event-hash and metrics parity remain required. Freeze code, protocol, reservation and inputs before simulator runs.

## Stage 2: sampled matched action replays

Capture one full run of the frozen timing rule per Stage-1 trace. At each hook count total and feasible opportunities and whether the existing gate would accept or reject. Select at most one feasible state in each stratum formed by (i) first/second half of the measurement window, (ii) current-gate accept/reject, and (iii) at least 30 s / less than 30 s to the next nominal re-layout: at most eight states per trace. Select the earliest state in each stratum; absent strata remain missing. This provides window coverage and explicit coverage of the timing boundary without outcome-based substitution.

At each selected state, replay **keep** and the highest-utility feasible conversion from the identical captured prefix. If the rule selects keep, still test that best feasible conversion to measure a missed opportunity; label it as a counterfactual, not a selected action. In each branch, the frozen timing rule handles all later decisions, while F7's router, mover, lifecycle and scheduled re-layout remain active. For every run, record the subsequent conversion sequence, node/function counts after each conversion, donor and recipient queues, scheduled layout snapshots, nominal re-layout deadline and actual callback time, and the first time the extra recipient capacity disappears. Flag a forced keep followed within 15 s by a conversion to the same recipient function on the same node as a near-immediate replacement/timing comparison.

Require exact capture-to-native-reconstruction event-hash and metrics parity; matching state and prefix hashes; same reserved row and offset, arrivals, initial layout and keyed service-draw hash; exactly one feasible forced action; identical complete request-ID cohorts and arrival timestamps; zero unfinished workflows; and simulator invariants. Failed/missing states are reported without replacement. Per-cell runtime cap: 45 minutes.

For every trace and sampled state, report absolute keep and convert P99, absolute and relative P99 change, workflows helped/harmed/tied, largest individual loss, donor-stage queue-to-start wait, request-move count, cross-host MB/completion, action selected by the frozen scorer, native-gate choice, opportunity counts and duration of the extra capacity. A P99 change under 1% of keep P99 is a tie; at least 1% lower/higher is a material win/harm. Report traces as the independent units and sampled branches separately.

## Stage 3: conditional short-sequence test and transformer gate

Stage 3 is run only if more than half of valid single-action comparisons are ties **and** at least half of those ties show the registered same-node/same-recipient conversion within 15 s after forced keep. Use only the four separately reserved Stage-3 traces. Compare three interventions from matched states, continuing all other F7 behavior: (1) suppress conversion to the same recipient at the same node through the next nominal re-layout; (2) convert the selected donor immediately; (3) defer for at most 15 s, then convert the best feasible donor at the first matching opportunity, if one occurs before the nominal re-layout. No further intervention is made for that recipient/node until the next scheduled re-layout. The allowed sequence has at most one conversion and a maximum 15 s deferral; all other nodes and functions continue normally. Use the same parity, cohort, outcome and stop rules as Stage 2.

Train a Graph–Set scorer only if the simple rule or the registered sequence produces a material P99 improvement on at least three of four distinct traces, while a frozen observable-feature comparator fails to rank at least 75% of non-tied outcomes correctly. The graph transformer may encode unfinished workflow dependencies and host locality; the set transformer may compare feasible donors and `keep`. Compare the frozen model against the simple rule on a fresh development split before any formal evaluation. Formal evaluation traces, including held-out seeds 7–10, remain closed.

## Decisions and stop rules

- **Advance** from Stage 2 to Stage 3 only when its registered tie-and-replacement condition holds.
- **Advance** to transformer training only when the registered repeatable-P99 and simple-rule-gap conditions both hold.
- **Stop** otherwise; do not tune thresholds on consumed traces.
- **Fix a named measurement failure** if any parity, matching, feasibility or completion gate fails. Preserve the failed state and do not replace it.

## Evidence base

[[f7-gated-trajectory-results]] found that local shuffle-queue and move changes often accompany F7 P99 changes. [[f7-conversion-simple-scorer-results]] showed that a positive time multiplier did not alter a sign-only action rule. [[f7-conversion-three-case-diagnosis]] showed that nominal re-layout deadlines differ from actual callback times and that later actions can change tail membership. This study tests a frozen minimum-useful-lifetime and benefit-margin rule; it does not tune on those consumed cases.

## What stays open

Whether a simple timing-aware conversion rule yields repeatable full-workflow P99 gains, whether later actions erase single-conversion effects, and whether a Graph–Set model adds value beyond the frozen comparator.
