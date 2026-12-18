---
title: "F7 task move versus local conversion study"
type: synthesis
created: 2026-12-06
updated: 2026-12-06
status: draft
author: llm
---

# F7 task move versus local conversion study

## Question and scope

At an F7 request-mover decision, does changing one waiting task's destination to another existing replica improve full-workflow arrival-to-completion P99 more often than leaving F7's complete decision unchanged or converting one feasible idle local donor? This is a development study on MapReduce under HOST-1. The primary outcome is P99 in absolute seconds. Cross-physical-host MB per completed workflow, same-host MB, task and donor queue waits, later moves, individual workflow gains/losses, and decision overhead are diagnostics.

The study changes one action inside F7's existing 4-second controller decision. The hook is after any scheduled re-layout at that timestamp and after F7's inner solver returns its complete `Sol`, but immediately before `Sim.apply_solution` applies that solution. F7 sizing, initial placement, queue priority, all other decisions in the returned solution, lifecycle, later mover decisions, and scheduled 60-second re-layout remain active. No future arrival, service duration, tail membership, or later controller callback may influence the action or sample selection. Formal evaluation traces and held-out seeds 7–10 remain closed.

## Stage 1 — Explain the saved cases (descriptive)

The consumed seed-2388 and seed-2390 conversion replays are described in [[f7-timing-aware-conversion-results]]. They show why local shuffle-start gains did not change P99 in one case but did in the other, and how the native mover's next pass differed. These records motivate comparing a task move with added local capacity; they do not count as evidence that moving is better.

## Stage 2 — Common decision point and actions

Use the returned F7 solution (`Sol`) at each 4-second inner-solver decision, after any scheduled re-layout at that timestamp and before the simulator applies its count changes and queued-task routes. This is the actual F7 decision point: the native request-mover choices are recorded in `Sol.rnode`; `rebalance_step` is not used by the frozen7 arm. A sampled task must already be queued and not started. Candidate feasibility is checked against the returned layout and its projected storage, while queue and transfer estimates use only the observable simulator state at this callback. Record the native destination and time relative to the next mover pass and nominal scheduled re-layout.

The three one-time actions are:

1. **Native F7:** make no intervention; F7 runs its normal mover at the callback.
2. **Move now:** override only the selected task's route in the returned `Sol`; all other F7 layout and route decisions in that solution remain unchanged. Rank destinations with a fixed, deterministic estimate: actual HOST-1 input transfer time, existing queue-priority order, busy/cold replica availability via `Sol.service_estimate`, currently scheduled in-flight state/enqueue work expected before input arrival, and the task's planned child-output transfer. Keep the source as an explicit stay score; select a move only when its estimate is strictly lower. Ties use lower node index. The move is subsequently applied exactly once through normal `Sim.apply_solution`/`Sim.relocate`.
3. **Convert locally:** keep the selected task at its source, execute the registered feasible idle-donor exchange from `f7_donor_swap.choose_donor`, and add the same donor-to-recipient count delta to the returned `Sol` before normal application. The recipient replica has the simulator's measured cold-start delay. F7's remaining layout and route decisions continue normally.

After the one intervention, all ordinary F7 actions continue. Record exact move source/destination, transfer MB and delay, and whether F7 later makes an equivalent move or conversion. The callback time is shared; no arm is given an earlier intervention.

## Stage 3 — Fresh metadata reservation and capture

Before opening new outcomes, reserve four fresh MapReduce trace windows for matched state replays and four disjoint windows for a conditional Stage-5 full-run test. The reservation script reads only seed, trace-row, trace-offset and manifest identifiers. It excludes previously used or reserved identifiers, same-row windows within 60 minutes, and seeds 7–10. It does not inspect metrics or labels. Freeze protocol, reservation, scenario inputs, code and hashes before running.

Use Azure 2019 F1 arrivals; MapReduce; nominal load 0.5 uncapped; ten logical nodes; rounded CAP-W2; HOST-1; 60 seconds warm-up; 900 seconds measured; maximum drain 600 seconds. Count every waiting-task decision opportunity across each trace, separately reporting feasible same-host move, cross-host move, local conversion, and overlap. For move destinations, record the frozen scorer's choice and whether native F7 already moved that same task to that same destination during the callback.

Sample at most the earliest eligible state in each of four strata per trace: first/second half of the 900-second measurement window × one queued task / at least two queued tasks at the selected node/function. Choose the selected task by F7's own mover traversal order. A state is eligible if at least one alternative action is feasible. If no state occurs in a stratum, report it missing; do not substitute a later outcome-selected state. Retain the full opportunity counts so the sample is not represented as a frequency sample.

## Stage 4 — Matched replay and outcomes

Replay every sampled state from the beginning of its trace. Compare the native F7 run with the best-scored same-host move, best-scored cross-host move, and, where feasible, the local-conversion branch. If a move category is absent, mark it unavailable. The global move choice is the lowest-scored destination across both categories and is selected only when it beats the stay score. Replays must have identical trace row/offset, arrival hash, initial-layout hash, keyed service-draw hash, decision prefix and observable-state hash. All branches must complete the same request IDs with zero unfinished workflows and pass simulator invariants. Require a consumed-trace pilot where native instrumentation and an explicit native-equivalent move reproduce the uninstrumented F7 event hash and metrics before any fresh replay.

The move integrity gate requires exactly one forced relocation at the selected decision, one transfer charge per input state, no duplicate execution, feasible destination storage, and a valid post-action layout. Conversion must preserve node capacity and local/cluster replica coverage. If any gate fails, stop and repair the named measurement issue before opening fresh outcomes.

### Pre-outcome amendment: correct F7 decision hook (6 Dec)

Two consumed-trace pilot attempts showed that the instrumented run matched unmodified F7, but neither found a native move at the wrapped `rebalance_step`. Inspection of `O3SimAdjuster.run` established that frozen7 does not use this hook: its actual routes are in the `Sol` returned by `inner.run` and are applied immediately afterward. The hook and intervention were therefore moved to the returned `Sol`, before `Sim.apply_solution`; this preserves the timing and changes only the selected task's route or one local donor conversion. This is a named measurement-hook correction, not a result or a change to the fresh-trace selection, registered actions, metrics, or advance rule. The two failed attempts remain recorded; no reserved Stage-4 outcome was opened.

For each sampled state report absolute P99 in seconds and paired absolute/relative changes; workflows helped, harmed and tied; largest individual workflow loss; selected task queue wait, transfer, start, finish and workflow completion; donor-stage waits; moves and later equivalent actions; same-host and cross-host MB per completed workflow; and action overhead. Count tail entrants/exits using the native branch P99 cutoff. The material threshold is 1% of native P99; smaller changes are ties. Trace is the independent unit. Several samples on one trace are correlated and will be presented as descriptive matched cases, not independent observations.

## Stage 5 — Conditional simple policy

Open the four separately reserved conditional traces only if move opportunities occur on at least three of four Stage-4 traces and the frozen move action has at least two material P99 wins across at least two traces, without a larger number of material harms. If most gains are already made by native F7 during the same callback, or moving loses its P99 benefit to transfer and destination queueing, stop the mover direction.

If the gate passes, first register and freeze a deterministic repeated move/stay rule using only the same observable score. Compare it with native F7 and local conversion on the conditional traces. Limit the rule to one decision per task per mover pass; record repeated moves, queue growth and decision time. No learned method is part of this registration.

## Stage 6 — Graph–Set gate

Consider Graph–Set training only if the repeated simple mover improves P99 on the conditional traces, while held-out matched replay states contain recurring beneficial move/stay choices that the fixed estimate fails to rank. A hierarchical graph transformer may encode workflow dependencies and host locality; a set transformer may compare feasible nodes and stay. Train only on separate development traces and compare with the frozen simple rule before any formal evaluation.

## Advance, stop, and failure rules

- **Advance** to Stage 5 only if the Stage-4 recurrence and material-P99 criteria above pass.
- **Stop** the learned-mover path if no recurring P99 headroom remains beyond native F7 or the move scorer does not identify it.
- **Fix a named measurement failure** if parity, prefix, cohort, input-transfer, capacity, or completion checks fail. Preserve failed artifacts; do not substitute states or traces.
- At every stage, keep consumed replays descriptive, keep formal evaluation closed, and record the result and decision in [[f7-task-move-vs-convert-results]].

## Evidence base

[[f7-timing-aware-conversion-results]] documents the two contrasting saved conversion cases and the wider conversion replays. [[f7-shuffle-route-aware-results]] shows that F7 late binding changes many planned routes before tasks start. These findings motivate testing an actual task move at the F7 mover callback while measuring downstream whole-workflow outcomes.

## What stays open

Whether local donor conversions can reduce workflow P99 across independent traces without increasing cross-host traffic or creating large individual workflow losses. The registered task-move path stopped at Stage 4 and will not proceed to its conditional Stage 5.

### Pre-outcome amendment: index the exact native route map (6 Dec)

The v3 consumed-trace pilot passed native-versus-instrumented parity but again failed to select a native-moved task. A separate probe stopped at the first ordinary MV-4 route and confirmed that F7 had placed that task in `Sol.rnode` before `Sim.apply_solution`. The failure was in the capture's queue traversal, not in F7's mover. The v4 capture now reads the exact route map at `Sim.apply_solution` entry and keys each route by `(request_id, task)`; the action is applied to that same solution before execution. Fresh trace reservations, sampling strata, candidate scoring, outcomes and advance criteria are unchanged. The v3 failure is preserved as a measurement failure; no Stage-4 outcome was opened. A new consumed-trace parity pilot is required before fresh capture.

### Pre-outcome amendment: resolve donor instances without token IDs (7 Dec)

The v4 Stage-4 capture completed on the four reserved traces, and the first move branch for each trace completed. The paired conversion branches then failed at the intervention point: `Sim.Instance.token` is initialized to zero and is not unique, so looking up an instance by token could select a busy replica instead of the captured idle donor. The four captures, four completed move branches, and four failed conversion attempts are preserved under the v4 artifact paths and excluded from the v5 result set; their branch metrics were not inspected. V5 leaves the action, scoring, sample, and reserved trace IDs unchanged, but re-resolves the donor with the same deterministic donor-selection rule at the matched callback and records its position in that node/function instance list. The v5 outputs use a separate directory, so no v4 artifacts are overwritten. The opportunity summary counts mover passes from the saved pass records because the original aggregate counter was not incremented. Before v5 fresh-trace capture, a focused test and consumed-trace pilot must validate both native parity and one feasible conversion. The conditional Stage-5 traces and held-out seeds remain sealed.

### Stage 4 result and decision (7 Dec)

The v5 parity pilot passed, and the four fresh captures matched the v4 state IDs and event hashes. All 32 matched branches completed their full cohorts. The 16 cross-host task-move branches produced 0 material P99 wins, 0 harms and 16 ties. Local donor conversion produced 2 material wins, 0 harms and 14 ties; both wins were late Map-to-shuffle conversions in the same seed-2409 burst, so they are not independent trace replications. The registered Stage-5 gate requires material move wins across at least two traces and did not pass. **Stop before Stage 5; do not open its conditional traces.** The conversion pattern may motivate a separately preregistered replication, but it does not change this gate. Full results and limitations: [[f7-task-move-vs-convert-results]].
