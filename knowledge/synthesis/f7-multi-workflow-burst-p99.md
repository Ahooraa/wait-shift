---
title: "F7 multi-workflow burst P99 headroom study"
type: synthesis
created: 2026-12-11
updated: 2026-12-11
status: review
author: llm
---

# F7 multi-workflow burst P99 headroom study

## Status and scope

**Stage A and A.1 complete; the Video-only admission-trigger study is registered with Δ=0 diagnostic and Δ=12 primary arms, but no trigger run has started. Stage B remains on hold.** The archived ML records do not contain the time series required for the requested utilization and tail-window check, so they cannot support an ML/Stage B decision. The earlier 0/24 and 0/264 structural-conflict results remain closed for their registered capacity-packing question; this study does not reopen or reinterpret them.

The system under test is F7 on the existing ten-logical-node HOST-1 setup. F7's scheduled layout counts, placement and timing remain as implemented. The study measures arrival-to-completion workflow P99 in absolute seconds, separately for each workflow. It does not claim that a static locality conflict exists.

## Falsifiable premise

> F7's P99 degrades when multiple workflows share the cluster because it does not reserve burst headroom across workflows; a burst-aware joint re-layout can capture that P99 headroom without raising another workflow's P99 by more than 5%.

F7 already computes one global count-and-placement target from combined workflow demand. The premise is specifically about the lack of an explicit reserve for an unseen workflow-specific burst, not per-workflow admission-order allocation.

## Frozen workload-pair selection

Pair choice uses saved DAG/profile data only, before any outcomes. For each core workflow, calculate total nominal edge volume per request using the existing conversion: each DAG edge receives `max(0.001 MB, producer median blob-upload bytes / 1e6 / producer out-degree)`. The saved totals are:

| Workflow | Nominal DAG edge volume per request |
|---|---:|
| Video | 23.731831 MB |
| MapReduce | 0.031001 MB |
| ExCamera | 16.904814 MB |
| ML | 4.100256 MB |

**Selection rule:** choose the pair with the largest edge-volume ratio among the four workflows, then pair the two remaining workflows. This gives:

- **MapReduce (A, background) + Video (B, burst):** 765.518× volume ratio.
- **ML (A, background) + ExCamera (B, burst):** 4.123× volume ratio.

Within each pair, the lower-volume workflow is A and starts at time 0; the higher-volume workflow is B and is admitted at time 13 seconds. The pair selection and roles are fixed and will not be changed after outcomes.

Pairs were selected by the volume-ratio rule, which maximizes burst contrast. A no-penalty result does not generalize to similar-scale pairs, which were not tested.

## Stage A — test for a recurring co-residency penalty

For each pair, use two independent development traces. Each trace has three F7 arms: mixed A+B, A-only arrivals, and B-only arrivals. Total: **2 pairs × 2 traces × 3 arms = 12 full simulator runs**.

**Metadata-only reservation (11 Dec 2026):** the reservation scan inspected identifiers from 19,720 result/manifest files under the repository results tree and `~/testbed-results`, including 69 reservation/manifest files; it did not read outcome values to select traces. The four first unused seed IDs from 10,000 were reserved and assigned as follows: MapReduce+Video: **10020, 10021**; ML+ExCamera: **10022, 10023**. Seeds 7–10 remain excluded. The four distinct seeds define independent Poisson-arrival and capacity realizations. The reservation record is in the ignored results directory.

- A is offered at nominal `rho=0.4` from time 0 and continues through the run. B is offered at nominal `rho=0.4` beginning at `t=13 s`; the mixed scenario therefore offers nominal total `rho=0.8` after the step.
- F7's first re-layout threshold is `t=10 s`, followed by a 60-second epoch. The adjuster is invoked on a 4-second tick, so the first decision is actually processed at `t=12 s`; the next threshold at `t=70 s` is processed at `t=72 s`. B's stream begins after `t=13 s`, one second after the actual first decision and about 59 seconds before the next one.
- The post-step arrival cohort is `[13, 613)`, a fixed 600-second comparison window. Let all requests in that cohort drain to completion before computing P99. For A, compare only its requests arriving in this window; for B, compare its requests from its admission onward.
- All arms for a trace use the same capacities, complete two-workflow DAG/function set, HOST-1 configuration, CAP-W2 weights, and exact initial layout. In a single-workflow control, the inactive workflow has no arrivals; the common scenario and initial layout remain unchanged.
- Generate per-workflow arrivals from independent, seed-keyed streams. A's stream must match byte-for-byte in mixed and A-only arms. B's stream must match byte-for-byte in mixed and B-only arms and begin at exactly `t=13 s`; B must have no earlier arrivals. The post-step window duration is identical. Use the same keyed task-service draws in matched arms.
- Before any run, save and compare the serialized A and B arrival records and their hashes across arms. Fail the preflight if A's records differ, if B's records differ or start at a time other than 13 seconds, or if the comparison windows differ. Do not replace a failed trace.
- Record P99 per workflow in absolute seconds, completed-request counts and unfinished counts. Around the step, also record **idle provisioned replicas** by function and node using the same count and denominator as the release study; report the 6.99%/6.47% releasable-capacity figures only as context, not as a substitute measurement.

For each instantaneous snapshot, report the number of ready idle provisioned replicas over total currently provisioned replicas, and the CAP-W2 weighted idle capacity units over total currently provisioned capacity units. Count only actually instantiated replicas in each denominator; exclude replicas already marked for conversion or removal from the available-idle numerator. These are point-in-time slack measurements, not capacity-seconds.

**Preflight passed before outcomes (11 Dec 2026):** all four trace cases passed. The A and B arrival records were byte-identical between mixed and their corresponding alone controls; B's first arrivals were after 13 s. The per-request keyed task-duration records also matched exactly between each pair of corresponding arms. Scenario/capacity and initial-layout hashes matched across the three arms within every case. The checksums of the simulation/scenario/controller implementation and frozen profile inputs are saved with the preflight manifest.

**Stage A gate (frozen):** advance only if the **same workflow** in the mixed arm has P99 at least 5% higher than its matched alone arm in **both independent traces of the same pair**. A one-trace penalty is an unreplicated signal and does not authorize Stage B. If neither pair passes, close this tested burst-step setting.

## Stage A results (11 Dec 2026)

All 12 registered runs completed. Every post-step workflow cohort had matching arrival and completion counts, zero unfinished requests, and identical completed-request ID sets between mixed and its corresponding alone arm. The runtime keyed service-draw fingerprint matched its preflight value in all 12 runs. No failed or substituted trace occurred. At `t=12.999 s`, the mixed and A-alone arms also had identical idle/provisioned replica states by function and logical node in all four cases; the full 260-row breakdown is saved as `idle-slack-by-node.csv` in the ignored result directory.

| Pair / seed | A P99: mixed vs A-alone (n; change) | A ≥5%? | B P99: mixed vs B-alone (n; change) | B ≥5%? |
|---|---:|:---:|---:|:---:|
| MapReduce + Video / 10020 | 1.220 vs 1.168 s (11,178; +4.45%) | No | 72.959 vs 50.133 s (606; +45.53%) | Yes |
| MapReduce + Video / 10021 | 1.220 vs 1.170 s (17,080; +4.26%) | No | 77.563 vs 53.762 s (917; +44.27%) | Yes |
| ML + ExCamera / 10022 | 33.618 vs 2.344 s (42,902; +1,334.48%) | Yes | 163.279 vs 86.359 s (149; +89.07%) | Yes |
| ML + ExCamera / 10023 | 76.312 vs 2.908 s (36,368; +2,524.28%) | Yes | 203.883 vs 105.894 s (150; +92.54%) | Yes |

**Frozen gate outcome:** MapReduce+Video passes because Video exceeds the 5% penalty threshold in both traces; MapReduce does not. ML+ExCamera passes for both ML and ExCamera in both traces. Thus **both pairs pass Stage A**. This establishes a recurring co-residency penalty for these two selected burst settings; it does not establish that a joint re-layout can remove it.

**Stage A confound and scope correction:** The A-alone and B-alone arms run at `rho=0.4` while the mixed arms run at `rho=0.8` total. The ≥5% penalties are therefore partly or mostly explained by load increase, not by F7's placement or burst-reservation behavior. The registered gate passes on this comparison, and the result is “F7 is load-sensitive,” not “F7's placement is deficient.” The narrower finding supporting the burst hypothesis is that the newly admitted workflow suffers substantially more than the incumbent in MapReduce+Video (Video +45.53%/+44.27% vs MapReduce +4.45%/+4.26%), consistent with the incumbent's already-placed replicas constraining where the burst can land. The Stage A.1 same-load comparison below is the diagnostic for whether this is specifically due to the arrival step.

### Stage A.1 — paired steady-mixed timing diagnostic

To separate burst timing from the total-load difference, four additional diagnostic runs are authorized: one `steady-mixed` run for each of the two pairs and each already-reserved seed (10020–10023). No new seed is selected; these are paired replays on the Stage A scenarios, not independent traces. Stage B remains unauthorized.

- Offer both A and B at `rho=0.4` from `t=0`, giving total offered `rho=0.8` throughout. Preserve the Stage A mixed arm's A arrival records exactly. Preserve every Stage A B arrival at `t>=13 s` exactly; add a separate seed-keyed Poisson B prefix on `[0,13 s)` at B's registered rate. The realized simulator state at `t=13` is expected to differ because B has already run in this arm.
- Keep the scenario, capacities, HOST-1 profile, CAP-W2 weights, initial layout, F7 controller, service-time sampler, and `[13,613)` measured arrival cohort fixed. Use the same keyed service draws for every shared A/B request; prefix requests receive unique stable request keys and deterministic draws.
- Before outcomes, verify source arrival records and scenario/layout hashes against Stage A, verify the post-13 A and B arrival records byte-for-byte, and verify keyed service-draw parity for all shared post-13 requests. Fail without substitution if any check fails. Save frozen code/input checksums.
- Report, per trace and workflow, steady-mixed versus the existing step-mixed P99 in absolute seconds and percent, cohort counts/completeness, and event/draw parity. This is a descriptive timing diagnostic; it adds no new materiality gate and does not change the Stage A gate.
- Interpret a much higher step-mixed P99 than steady-mixed as evidence consistent with burst-timing sensitivity; similar values point to load/co-residency rather than the step timing. These comparisons do not by themselves establish that placement is the cause or that Stage B can fix it.

**Stage A.1 status:** all four steady-mixed runs completed; parity checks passed. Stage B remains unauthorized.

**Stage A.1 results (11 Dec 2026):** all four runs completed, with zero unfinished post-step workflows. Each run matched its Stage A scenario and initial-layout hashes; the post-13 A/B arrival cohorts matched exactly; every shared keyed service draw matched; and the measured request-ID cohorts were identical. Values below compare the same `[13,613)` arrival cohorts. Percent is `(steady-mixed / step-mixed − 1) × 100`.

| Pair / seed | Workflow | Step-mixed P99 (s) | Steady-mixed P99 (s) | Steady − step (s) | Change |
|---|---|---:|---:|---:|---:|
| MapReduce + Video / 10020 | MapReduce | 1.220 | 1.261 | +0.041 | +3.35% |
| MapReduce + Video / 10020 | Video | 72.959 | 26.986 | −45.973 | −63.01% |
| MapReduce + Video / 10021 | MapReduce | 1.220 | 1.254 | +0.034 | +2.80% |
| MapReduce + Video / 10021 | Video | 77.563 | 26.858 | −50.705 | −65.37% |
| ML + ExCamera / 10022 | ML | 33.618 | 40.692 | +7.074 | +21.04% |
| ML + ExCamera / 10022 | ExCamera | 163.279 | 139.386 | −23.893 | −14.63% |
| ML + ExCamera / 10023 | ML | 76.312 | 85.797 | +9.485 | +12.43% |
| ML + ExCamera / 10023 | ExCamera | 203.883 | 184.207 | −19.677 | −9.65% |

The MapReduce+Video result is a strong, replicated **arrival-timing / first-layout-history effect**: at the same post-step load, Video's P99 is 63–65% higher in the step arm, while MapReduce changes only 2.8–3.4%. In the steady arm, B demand is visible to F7's first actual re-layout decision; in the step arm, B starts just after that decision. By `t=12.999`, seed 10020's step arm has MapReduce map/reduce/shuffle/split counts 144/191/11/56 and Video analyse/decode/summarize counts 1/1/4; the steady arm has 26/34/3/11 and 78/6/4. On seed 10021 the corresponding counts are MapReduce 219/290/15/84 and Video 1/1/4 (step), versus 53/70/5/21 and 109/8/3 (steady). This directly shows that arrival history changes the first re-layout's allocation and the resulting Video P99; it does not show that an alternative layout at the later re-layout would fix the step arm.

### Stage A.2 — Video admission-trigger timing study (complete; consumed traces)

The system-level finding to test is: **F7's first layout decision at `t=12` is blind to Video demand arriving just after it, and its next scheduled layout is applied at `t=72`. This produces a 63–65% Video P99 penalty at matched load.** This is a systems study of re-layout timing: the proposed fix is a simple admission-triggered re-layout. No learned model is required, and the result does not bear on the transformer question. It covers only MapReduce+Video; ML+ExCamera is explicitly out of scope.

- **Cases:** the existing paired MapReduce+Video development traces, seeds 10020 and 10021. These outcomes have already been inspected, so this is a matched follow-up on consumed traces, not fresh independent confirmation. No seeds are added or substituted.
- **Arms:** use the saved Stage A step-mixed F7 run as the reference; compare two new arms per seed: `F7 + admission-trigger Δ=0` (diagnostic) and `F7 + admission-trigger Δ=12 s` (primary). The saved steady-mixed run supplies only the already-observed gap denominator; it is not a new experimental arm. Total: four new trigger runs.
- **Trigger timing:** the first Video requests arrive at 13.022882 s and 13.789239 s. The Δ=0 diagnostic triggers at those arrivals. The primary trigger fires **Δ=12 s after the first Video request**, at 25.022882 s and 25.789239 s, so F7 has 12 seconds of Video arrivals—the same evidence window it had at the scheduled `t=12` re-layout in the steady arm. A Δ=0 trigger is not the primary design because F7's past-only 30-second estimator has near-zero Video evidence at the first request. Keep F7's router, scheduled re-layout, lifecycle and request mover unchanged. Preserve the nominal scheduled callback at `t=72`; neither trigger may reset or suppress it.
- **Matching gate:** reproduce the saved scenario, capacities, initial layout and all arrival records exactly; use the same keyed service draws for shared requests. Require matching arrival hashes, initial-layout/scenario hashes, runtime draw signatures and complete request-ID cohorts before comparing outcomes. A failed gate invalidates the case; no substitution.
- **Window and target:** compute per-workflow P99 for the same `[13,613)` arrival cohort, drained to completion. Per trace, define recovered fraction as `(P99_step − P99_trigger) / (P99_step − P99_steady)`. Judge the primary Δ=12 arm: require Video to recover at least 50% of its observed step-versus-steady gap in **both** traces. This corresponds to Video P99 ≤49.973 s for seed 10020 and ≤52.210 s for seed 10021. Report Δ=0 against the same thresholds as a diagnostic, not as the primary pass/fail test.
- **Guard:** MapReduce P99 must remain within +5% of the matched step-F7 value in each trace (≤1.28093 s for seed 10020 and ≤1.28107 s for seed 10021). Both the Video recovery rule and MapReduce guard must pass in both traces for this registered test to pass.
- **Failure interpretation:** a failed Δ=12 trigger would show that the Video penalty is not primarily a re-layout-timing artifact; the next candidate explanation is that F7's global sizing at any re-layout prioritizes the incumbent, or that the step arm's Video placement is constrained by the incumbent's already-placed replicas in a way a single re-layout cannot undo.
- **Report:** absolute per-workflow P99 and paired changes, recovered-gap fraction, arrival/draw parity, completion counts, re-layout/move counts and decision overhead. If the gate fails or the result is mixed, report the cases without changing thresholds or claiming generalization.

**Pre-committed interpretation (frozen before trigger outcomes):** an arm “passes” only if it meets both the Video recovery rule and MapReduce guard in both traces.

| Outcome | Finding |
|---|---|
| Δ=12 passes, Δ=0 fails | Timing confirmed: the trigger helps when F7 has the registered 12-second evidence window. |
| Δ=12 passes, Δ=0 passes | An admission trigger helps; this study does not show that the evidence delay is specifically required. |
| Δ=12 fails, Δ=0 fails | Timing is not the constraint; next candidate is incumbent-prioritizing sizing or a placement constraint one re-layout cannot undo. |
| Δ=12 fails, Δ=0 passes | Unexpected; check measurement error or interaction with the scheduled `t=72` re-layout before concluding. |

The first capture attempt executed all four registered seed/arm cells and emitted one trigger-fire record per cell, but failed while saving the final result because strict JSON serialization rejected `NaN` values in F7's diagnostic score fields. No P99 result files were saved, so that attempt is **invalid as an outcome capture**; its fire logs are preserved for audit and are not used as results. A capture-only correction maps non-finite diagnostic values to JSON `null`; it did not change policy behavior, inputs, thresholds or interpretation. The exact same four registered cells were then rerun under a separate output directory. The valid results below come only from that retry; no replacement traces or additional cells were used.

**Results (four valid cells; same consumed traces):** the trigger fired once in every cell, and all 606/606 Video plus 11,178/11,178 MapReduce requests in seed 10020 and 917/917 Video plus 17,080/17,080 MapReduce requests in seed 10021 completed. The normal scheduled re-layout callback at `t=72` is present in all four logs. Counts below are the per-function placement counts immediately after the trigger decision, in this order: Video `analyse/decode/summarize`; MapReduce `map/reduce/shuffle/split`. Queue depths are Video waiting-task counts just before the decision.

| Seed | Δ | Fire time (s) | Video P99 (s) | MapReduce P99 (s) | Video queue at fire (`analyse/decode/summarize`) | Target counts after decision (`Video; MapReduce`) | Gate |
|---:|---:|---:|---:|---:|---|---|---|
| 10020 | 0 | 13.022882 | 72.9592 | 1.21993 | 0/0/0 | 1/1/4; 144/191/11/56 | Video fail; MR pass |
| 10020 | 12 | 25.022882 | 29.5562 | 1.22607 | 9/6/0 | 59/4/5; 55/73/6/23 | Video pass; MR pass |
| 10021 | 0 | 13.789239 | 77.5628 | 1.22006 | 0/0/0 | 1/1/4; 219/290/15/84 | Video fail; MR pass |
| 10021 | 12 | 25.789239 | 35.4596 | 1.26168 | 7/17/0 | 97/6/6; 73/96/6/28 | Video pass; MR pass |

The registered Video cutoffs are 49.9726 s and 52.2102 s; the MapReduce +5% cutoffs are 1.28093 s and 1.28107 s. Δ=12 recovers **94.4%** and **83.0%** of the respective step-to-steady Video P99 gaps. MapReduce rises by **0.50%** and **3.41%**, staying within its guard. Δ=0 leaves the target counts unchanged and reproduces the step-F7 P99 in each trace; the immediate trigger sees no accumulated Video demand and does not change the layout. Under the precommitted table, **Δ=12 passes and Δ=0 fails: timing is confirmed for these two consumed traces**. This is a systems finding on the registered cases, not fresh-seed confirmation or a transformer result. Stage B remains on hold.

Full trigger records, including both target counts and actual instance counts during transitions, are in `results/host-network/f7-multi-workflow-burst-v1/admission-trigger-v1-capture-retry/runs/`; the invalid first-attempt logs remain separately preserved in `admission-trigger-v1/`.

The ML+ExCamera result is a capacity-allocation trade-off, not a failure of one arm: the steady arm favors ExCamera (139.4/184.2 s versus 163.3/203.9 s in the step arm) at ML's expense (40.7/85.8 s versus 33.6/76.3 s); the step arm does the reverse. Neither dominates. ML's P99 is 14–30× its solo baseline, but the saved records do not establish the cause. As a rough M/M/1-style sanity check only, a 35% capacity-count reduction at offered `rho=0.4` would imply about a 1.6× response-time multiplier; this is not a queueing model of the workflow simulator and cannot rule out nonlinear interactions. The trade-off and the unavailable mechanism evidence are retained as limitations and an instrumentation target, not labeled a controller failure.

**Timing implementation correction:** `O3SimAdjuster` tests its re-layout threshold only when `Sim` invokes the adjuster; `Sim` schedules that callback every 4 seconds. Therefore thresholds at 10 and 70 seconds are acted on at 12 and 72 seconds. The saved Stage A and A.1 snapshots at 69.999/70.001 seconds are around the nominal threshold, not around the actual `t=72` callback. No claim about the state immediately after that callback can be made from these snapshots. The observed `t=12.999` state is after the first actual callback and supports the first-layout explanation above.

### Saved-data ML diagnosis and MR+Video idle-capacity audit

The saved Stage A output contains aggregate workflow completion metrics and point-in-time placement/idle snapshots, but it does not contain per-task start/finish records, queue-wait durations, or completion counts split before and after the re-layout. The ML request cohort has 42,902/42,902 completed requests in seed 10022 and 36,368/36,368 in seed 10023 across the whole `[13,613)` window; the saved aggregate cannot split those completions or mean queue wait before/after the re-layout. Therefore the exact ML queue-wait and completion-rate time split, and which arrival-time slice contributes its P99 tail, are not identifiable from saved records.

**Saved-data capacity check (ML+ExCamera):** `busy/provisioned` below is `(provisioned capacity units − idle provisioned capacity units) / provisioned capacity units`. Only snapshots exist at `t=12.999` and `t=69.999/70.001`; the latter are still before the scheduled callback actually processed at `t=72`.

| Arm / seed | `t=12.999` busy / provisioned | `t=69.999` busy / provisioned |
|---|---:|---:|
| Step / 10022 | 94.79% | 51.35% |
| Step / 10023 | 89.67% | 71.95% |
| Steady / 10022 | 70.78% | 94.69% |
| Steady / 10023 | 73.46% | 94.21% |

These are point snapshots, not time averages or percentiles. The results contain no capacity-seconds integration or sampled utilization series, so the requested mean and P90 for `[13,613)` and `[72,613)` cannot be computed from saved data. They also store only one P99 per workflow for the entire `[13,613)` arrival cohort; per-request completion times are not saved, so whether ML's P99 tail is concentrated before `t=72` or spread later cannot be determined. The snapshots are mixed (from roughly 51% to 95% busy/provisioned) and do not support either branch of the proposed ≥95% utilization decision rule. **Stage B therefore remains on hold; no utilization-based placement conclusion is made.**

**Instrumentation limitation:** The ML tail-event mechanism cannot be confirmed from saved data; per-task queue-wait and before/after-re-layout records are required. The step arm showed 51–72% busy capacity at `t=69.999` while its full-window ML P99 was 33–76 s, suggesting spare capacity existed while ML was slow. The steady arm showed 94–95% busy capacity at `t=69.999` with full-window ML P99 of 40–86 s. One snapshot near each endpoint cannot resolve whether ML's collapse is fragmentation-driven, count-reduction-driven, or capacity-driven. A continuous utilization and per-task queue-wait record is required; this is the fifth instrumentation wall in the project.

The snapshots show ML replicas remained present on all ten logical nodes through `t=70`; ExCamera replicas overlapped ML's node set on eight nodes in seed 10022 and nine in seed 10023. The exact `t=72` layout is not captured, as explained above. Co-location alone does not mean ML tasks queue behind ExCamera tasks in this simulator: queues and dispatch are indexed separately by `(node,function)` (`dfps/sim.py`, `live_availability` and `_dispatch`); different functions compete indirectly through capacity allocation, not through one shared task queue or modeled CPU contention. The counts at `t=12.999` show F7 had allocated fewer ML replicas in the steady arm after seeing ExCamera demand, and that arm has worse ML P99. This is consistent with ML capacity being traded for ExCamera capacity under shared load, but saved outputs cannot determine whether ML's P99 increase is queue wait, execution variability, or both.

In the MR+Video traces, the `t=12.999 s` CSV shows that 356/362 idle replicas in seed 10020 and 535/541 in seed 10021 belong to MapReduce functions (98.34% and 98.89% by count). Their idle weighted capacity is 92.56/95.40 units (97.02%) and 139.10/141.94 units (98.00%), respectively. Video has only one idle `analyse`, one idle `decode`, and four idle `summarize` replicas at that time. The saved per-node capacities and provisioning counts show no free node can fit even the smallest additional Video replica (the smallest Video container is 0.19 capacity units; every node has less than 0.19 free). Thus the dominant classification is **idle for functions Video does not use**, with **capacity fragmentation** as the immediate reason this idle provisioned capacity cannot host another Video replica without conversion/re-layout. Some already-provisioned Video replicas are usable immediately, but they are sparse. B starts after the first decision at `t=12`; the next threshold at `t=70` is processed at `t=72`, roughly 59 seconds after the B stream begins. This is evidence for functional fragmentation and delayed reallocation, not evidence that all 88% idle capacity was available to Video.

Immediately before B's admission, the mixed arms had the following ready idle provisioned capacity:

| Pair / seed | Idle replicas / provisioned replicas | Idle CAP-W2 units / provisioned units |
|---|---:|---:|
| MapReduce + Video / 10020 | 362 / 408 (88.73%) | 95.40 / 107.36 (88.86%) |
| MapReduce + Video / 10021 | 541 / 614 (88.11%) | 141.94 / 160.92 (88.21%) |
| ML + ExCamera / 10022 | 13 / 104 (12.50%) | 7.92 / 152.12 (5.21%) |
| ML + ExCamera / 10023 | 15 / 87 (17.24%) | 13.17 / 127.53 (10.33%) |

These are instantaneous `t=12.999 s` snapshots. In the MapReduce+Video pair, substantial idle capacity existed before the burst even though Video P99 rose by about 44–46%; that is consistent with the slack being unavailable in the functions/nodes needed by Video, but Stage A alone does not prove which re-layout would fix it. The ML+ExCamera pair had much less idle weighted capacity before admission.

### Conditional Stage B compute estimate from measured Stage A wall time

Since both pairs pass the Stage A gate, the conditional Stage B cost is now reported for review; no Stage B run has started. Using the registered 160 full-trace replays per scenario (width 16 × ten re-layouts) and each trace's observed Stage A **mixed-arm** wall time:

| Scenario | Stage A mixed wall time | 160-replay arithmetic |
|---|---:|---:|
| MapReduce + Video / 10020 | 25.706 s | 1.143 h |
| MapReduce + Video / 10021 | 38.663 s | 1.718 h |
| ML + ExCamera / 10022 | 83.802 s | 3.725 h |
| ML + ExCamera / 10023 | 120.010 s | 5.334 h |

The arithmetic totals **11.92 simulator-hours serially**, or about **5.33 hours** with four scenarios running in parallel on equally fast machines. It assumes each Stage B replay costs the same as the corresponding complete Stage A mixed run; that is the measured basis available, not an observed Stage B runtime. This measured-time arithmetic supersedes the older 21–139 hour planning projection for review. Stage B remains unauthorized until the user reviews and confirms it.

The natural-slack counter-premise is part of the test:

> Prior release results showed that 6.99% and 6.47% of F7's provisioned capacity could be released at nominal load within the P99 guard, so F7 may already have implicit burst slack; Stage A will measure idle provisioned replicas with the same method by function and node around the step to determine whether that slack is available to serve the burst.

The informative outcome is not whether co-residency raises P99, but whether F7's 6.99%/6.47% releasable slack is well-placed or misplaced relative to the burst. If Stage A shows no penalty, the slack is well-placed and the direction closes. The prior release study establishes that slack exists; if Stage A finds a penalty, the slack is not absorbing this burst and is therefore misplaced relative to it. Stage B tests whether changing shared counts and placements can address that case.

The interpretation is fixed: no Stage A penalty means the tested burst was covered by F7's existing slack and this direction closes for this setting; a recurring penalty despite measured idle provisioned replicas supports the hypothesis that the slack is not positioned in a way that protects the burst.

## Stage B — conditional joint-layout headroom test

Stage B is authorized only for pairs passing Stage A. It compares the matched mixed F7 run with an offline joint-layout oracle. The oracle may change both shared per-function replica counts and node placements, but only at F7's scheduled re-layout times. It keeps the same total cluster capacity and coverage constraints and leaves F7's router, request mover, lifecycle rules and task/service streams unchanged. It can see the full trace and is a diagnostic headroom bound, not an online policy.

The exact oracle is defined as exhaustive search, with no runtime limit, over all feasible count-and-placement matrices at every scheduled re-layout and all resulting full-trace sequences. Its best feasible trajectory would be a per-scenario upper bound on the P99 headroom available to joint re-layout. The trajectory space grows combinatorially with function types and epochs, so exhaustive search is not tractable at this scale. Therefore the registered Stage B implementation is a **bounded hindsight approximation**, not an exact oracle:

- At each re-layout, actions are F7's target or a feasible edit of at most two replicas: a one-replica transfer between function counts with feasible node placement, or a count-preserving one-replica node relocation. Preserve at least one replica per function and all node-level capacity constraints.
- Search full-trace action sequences with a fixed beam width of 16. First retain only trajectories for which every workflow's P99 is at most 1.05 times its matched F7 P99; among those, minimize the worst per-workflow P99 ratio to F7, then the sum of those ratios, then the lexicographic action sequence. If no searched trajectory passes the guard, report that no candidate passed. No post-outcome candidate changes.
- The best sequence found is feasible evidence of headroom within this frozen search space, but beam truncation means it is **not a guaranteed upper bound on all possible layouts**. Failure to find a win closes only this tested candidate family, not every possible joint allocator.

**Stage B gate (frozen):** a candidate must lower at least one workflow's P99 by 5% or more while keeping every workflow's P99 at or below 1.05× its matched F7 P99. The same pair must pass in both independent traces before Stage C. A one-trace oracle win is insufficient.

**Beam-search kill criterion:** F7 within 5% of the beam-search oracle (width 16) closes the tested direction. This bounds headroom at beam width 16, not absolutely. A wider or different search could find headroom this width misses, and the closure is stated as “no headroom found at this search width” rather than “no headroom exists.”

Width-16 beam search explores approximately 160 of the ~10¹⁰ feasible (counts, placement) combinations per scenario. A Stage B kill therefore establishes 'no headroom found at width 16,' not proximity to optimality. A wider search or a different action space could find gains this bound misses.

### Stage B compute budget

Saved single-workflow FROZEN-5 simulator records on ten logical nodes provide a planning reference for full 900-second simulation windows:

| Workload | Nominal load | Median wall time | Observed range |
|---|---:|---:|---:|
| MapReduce | 0.5 uncapped | 279.4 s | 228.7–339.6 s |
| ML | 0.5 uncapped | 195.1 s | 165.0–234.7 s |
| MapReduce | 0.7 | 939.1 s | 260.2–987.4 s |
| ML | 0.7 | 1,063.1 s | 346.6–1,145.2 s |

These are observed single-workload timings, not measurements of the proposed mixed F7 scenarios. For planning only, prorating to the 600-second post-step window gives an estimated **2–13 minutes per full-trace simulator replay**, with uncertainty from the mixed workload and drain time.

There are ten F7 re-layout callbacks in the comparison window (`t=72, 132, …, 612 s`), because the 4-second callback cadence processes the nominal 70-second threshold at 72 seconds. Under the budget definition of one full-trace replay per beam slot per re-layout, a width-16 oracle uses at most **16 × 10 = 160 replays per scenario**. Stage B has at most four scenarios (two pairs × two traces), so the maximum is **640 replays**, or approximately **21–139 simulator-hours serially**. Running one scenario on each of four laptops gives an ideal elapsed estimate of **5–35 hours**, excluding setup, machine-speed differences and interruptions.

This is a long but feasible four-machine batch if all machines are available. The replay budget is explicitly one simulator evaluation per beam slot per re-layout; any separate simulator evaluations used to score child candidates must count against the same budget. If the implementation cannot honor this accounting, Stage B is not ready to launch and its budget must be revised before Stage A authorization.

## Stage C — conditional online-rule comparison

Stage C requires recurring Stage B headroom and a separate review before launch. It will cover all six workload pairs on fresh development traces and compare F7 with a frozen simple online rule under the same arrival, initial-layout, capacity and service-draw matching. The 5% per-workflow improvement and +5% per-workflow guard remain unchanged. The rule, trace IDs, sample-size floor and analysis script must be frozen before Stage C outcomes are opened. No transformer training or formal evaluation is part of this registration.

## Stop and reporting rules

- Do not use held-out seeds 7–10. Reserve fresh development traces from metadata before launching; record their IDs here before opening outcomes.
- Report every trace and workflow separately, including absolute P99, paired change, request counts, idle provisioned replicas, and any missing or invalid arm. No substitution after a failed preflight.
- Stage A failure closes this tested burst-step setting. Stage B failure closes only the bounded candidate family because it is not an exact upper bound. Do not broaden candidates or change thresholds after seeing results.
- Stage A and the supplementary Stage A.1 diagnostic have completed. Stage B, model training, and formal evaluation have not begun; Stage B remains unauthorized.
