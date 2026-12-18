---
title: "F7 cumulative replica-release development study"
type: synthesis
created: 2026-12-09
updated: 2026-12-09
status: review
author: llm
---

# F7 cumulative replica-release development study

## Evidence base

The [[f7-one-replica-release-capacity]] screen showed that one absent replica can save at most 0.650–0.813% of F7's measured CAP-W2 capacity-seconds in the saved HOST-1 cell. It explicitly did not bound a policy that carries several count reductions across scheduled decisions. This registered development study tests that distinct cumulative hypothesis. The same consumed nominal-load-0.5 cells (ML, MapReduce, Video, ExCamera; seeds 1–3 each; 10 logical nodes, HOST-1, CAP-W2, 900-second measured window) are used as matched F7 controls. They are exploratory development traces, not formal evaluation. The independent Azure source window within each workload is the replication unit.

## Frozen design before policy outcomes

**Registered on 9 Dec 2026, before implementation outcomes were opened.** No held-out seeds 7–10, reserved validation windows, or new traces are used.

### Action, budget and retention

At F7's scheduled re-layout callback, compute its normal target first. The policy may suppress one retained, idle function replica at a logical node. The policy has a fixed budget of **12 concurrent held releases** and starts at most **four new releases per callback**. Each new hold lasts for **180 simulated seconds** (three nominal 60-second intervals) unless an observable safety condition ends it earlier. The hold caps the target count at the post-release count; it never subtracts a second replica at the same `(node, function)` merely because F7 itself reduced its target. At expiry, F7's ordinary target may refill the slot. The policy may release an eligible replica again at a later callback, subject to the same budget. No release occurs outside F7's scheduled re-layout. A no-op target is recorded rather than counted as a realized release.

A new release requires: (i) F7's proposal retains the present count for that `(node, function)`; (ii) an idle, unbound instance of that function exists there and no incoming conversion or removal is pending; (iii) no task of that function is queued anywhere; (iv) after release the proposed cluster-wide function count remains at least `max(1, ceil(past_rate_f * mean_service_f / 0.8) + 1)`; and (v) the target still satisfies node capacity and function coverage. The rate is F7's observed-history function rate at the callback, not a future arrival count. Among eligible actions, rank larger remaining count slack first, then larger CAP-W2 weight, then lower logical node and function index. Recompute eligibility after each selected release. Do not select an already held `(node, function)`.

At each subsequent callback, drop a hold if its 180-second term elapsed, the function has any queued task, or F7's proposed global function count is no larger than `ceil(past_rate_f * mean_service_f / 0.8)`. Otherwise cap that node/function target at the hold's stored post-release count. If F7 independently proposes an even lower count, accept F7's lower count and record that the hold had no incremental suppression there. A hold that still protects capacity can create a cold-start cost when it expires or is lifted. F7's router, request mover, other lifecycle, sizing and scheduled callback timing remain active. The policy changes F7's realized replica counts, so it is a **sizing/lifecycle variant**, not a placement-only improvement.

### Primary outcome, guard and parity

Primary outcome is provisioned weighted capacity-seconds (idle + busy + cold) divided by completed workflows arriving in `[warmup, duration)`, with the numerator also reported. Match each policy run to F7 on the identical arrival IDs, initial layout, network, keyed service draws and completed request-ID set. The per-trace saving is `1 - policy_capacity_s_per_completion / F7_capacity_s_per_completion`. A trace qualifies only with **at least 5%** savings and policy arrival-to-completion P99 **≤1.05 × F7 P99**. Report absolute P99 and percentage change; do not hide guard failures. Also report P50, mean, completion counts, request moves, cold starts, same-host and cross-host MB per completion, attempted and realized releases, active-hold peak, refill and safety exits. These are modeled resource units, not financial cost.

First verify an unmodified native F7 run against the saved archive on one Video seed and one MapReduce seed: event hash, arrival/completion counts, P99 and capacity-seconds must agree (floating tolerance `1e-6` absolute for numeric metrics). A policy set to zero release budget must reproduce native F7's full result and completed IDs. Verify on a small synthetic layout that each release removes an idle instance immediately, the CAP-W2 capacity integral drops over an interval, the cap persists through the next callback and expires at 180 seconds, and function coverage and node capacity always hold. A mismatch stops the study as **fix measurement failure** before interpreting policy outcomes.

### Coverage, recurrence and stop

Run all 12 registered development cells, no selection of favorable seeds. Report each workload separately. A recurring success requires the joint capacity/P99 criterion in at least **two of three independent traces** of that workload, with all three complete and request IDs matched. With fewer than three valid cells, report **insufficient coverage**, not a negative conclusion. Stop a cell at two hours of wall time; report rather than replace any timeout. Stop the study if a feasibility assertion, request-ID mismatch, or parity failure occurs. A one-seed pilot verifies implementation but is not a basis for tuning this frozen rule. If the policy cannot realize releases or reaches the budget only through no-op holds, report that failure rather than change the budget after seeing outcomes. No model is trained in this stage. Any change to budget, lifetime or eligibility requires a new registered version and new development traces.

## Results

The initial 12 cells completed. A serialization error in the first Video result row was corrected by casting its ratios and pass field to native Python scalar types; the policy did not change. The full 12-cell batch was repeated with an observer that counts selected releases actually reflected in the applied layout. All matched baselines and policy runs reproduced the first batch **exactly** for event hash, arrivals/completions, mean/P50/P99, moves, cold starts, capacity-seconds, cross-host MB and request-ID hash. The repeat therefore verifies the observer without changing the registered policy outcome. Full rows are in `output/data-analysis/f7-cumulative-release/readings.csv`; run-level records are under `output/data-analysis/f7-cumulative-release/instrumented/`.

| Workload, load 0.5 | Joint threshold passed | Capacity saving per seed | P99 change per seed | Realized releases per seed |
| --- | ---: | --- | --- | --- |
| ML | 3/3 | 6.97%, 6.73%, 7.47% | +0.29%, +0.19%, +0.34% | 64, 64, 64 |
| MapReduce | 3/3 | 6.81%, 6.27%, 6.46% | −0.03%, −0.05%, +0.00% | 64, 64, 63 |
| Video | 1/3 | 4.89%, 3.68%, 5.08% | +0.60%, +0.01%, +1.63% | 55, 49, 57 |
| ExCamera | 1/3 | 3.37%, 3.67%, 5.01% | +3.60%, +2.69%, −0.86% | 49, 54, 67 |

All 12 traces completed with the same arrival and completed request-ID sets as F7. The registered two-of-three rule passes for ML and MapReduce and fails for Video and ExCamera. Thus the cumulative rule is promising as a **modeled capacity-efficiency variant for ML and MapReduce at this load**. It does not establish a cross-workload improvement, nor does it test other loads or physical testbed cost. Realized releases are counts over the trace, not concurrent held replicas; the fixed peak of twelve is enforced. The release rule also raises cold starts substantially relative to F7 in some runs, so that trade-off must be retained in any claim.

### Stage decision

The implementation and parity gates pass. Advance to a separate, preregistered development replication on fresh traces for **ML and MapReduce only**, carrying forward the frozen budget and retention rule unchanged. Do not train a transformer yet: first confirm the joint capacity/P99 result on disjoint source traces. Video and ExCamera remain unconfirmed for this rule. Keep formal evaluation seeds closed.

## What stays open

Whether a cumulative policy that does not change F7's replica counts, or a Graph–Set model that chooses releases, can improve capacity efficiency is outside this matched rule. Formal evaluation requires a separate registration and untouched traces.
