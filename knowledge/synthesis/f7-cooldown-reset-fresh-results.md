---
title: "Fresh development results for the cooldown reset"
type: synthesis
created: 2026-12-03
updated: 2026-12-03
status: review
author: llm
---

# Fresh development results for the cooldown reset

## Evidence base

[[f7-cooldown-reset-fresh]] preregistered six unused MapReduce development traces, a frozen rule and three matched arms. The historical metadata audit examined 17,653 files and found no confirmed conflicts; the reservation, audit, frozen source hashes, raw results and machine-readable report are in `results/host-network/f7-cooldown-reset-fresh-v1/`. All 18 cells completed. Per-trace arrival, initial-layout and keyed service-draw hashes and the completed request IDs matched across arms, all requests completed, and each simulation checked invariants. F7 is original F7; existing and reset add the experimental gated conversion policy.

## Results

| Seed | F7 P99 s | Existing P99 s | Reset P99 s | F7 mean s | Existing mean s | Reset mean s | Completed | Reset count |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2300 | 1.8818 | 1.6518 | 1.3373 | 1.0586 | 1.0282 | 1.0054 | 25861 | 6 |
| 2301 | 1.3891 | 1.3891 | 1.3891 | 1.0146 | 1.0146 | 1.0146 | 28876 | 0 |
| 2302 | 1.9225 | 1.9363 | 1.9363 | 1.1037 | 1.0809 | 1.0762 | 32746 | 3 |
| 2303 | 1.7609 | 1.4554 | 1.3121 | 1.0513 | 1.0104 | 0.9971 | 33027 | 15 |
| 2304 | 2.8258 | 1.5376 | 1.5376 | 1.2634 | 1.0394 | 1.0394 | 24976 | 0 |
| 2305 | 1.8909 | 1.8396 | 1.8172 | 1.0691 | 1.0656 | 1.0609 | 28551 | 1 |

The reset's equal-seed mean relative P99 change versus existing was −5.02%; three of six traces improved and none worsened. The preregistered gate also required improvements on at least four traces, so it did not pass. Two traces had no reset, and 2302's P99 was unchanged even though individual workflow outcomes changed.

Compared with existing, the reset helped/harmed/tied 2,620/782/22,459 workflows on 2300, 0/0/28,876 on 2301, 1,867/774/30,105 on 2302, 4,314/2,322/26,391 on 2303, 0/0/24,976 on 2304, and 1,361/598/26,592 on 2305. The largest individual increases in workflow time were 0.2778, 0, 0.4326, 0.3349, 0 and 0.2374 s respectively.

Donor-stage checks matter: on seed 2303, split queue-to-start P99 rose from 0.0820 s to 0.1249 s while shuffle P99 fell from 0.4219 s to 0.2681 s. Queue-to-start can include pre-start moves. Cross-host MB per completed workflow increased from 0.00790 to 0.00820 on that seed. Complete per-function wait summaries, P50s, moves, conversion counts and reset counts are in the report.

## What stays open

Do not adopt the reset on this evidence: it missed the prespecified trace-count gate. The fresh sample is small and limited to one workload and load. Counts rather than actual container identity trigger the reset. Reserved evaluation traces remain closed. A narrower hypothesis about when resets are useful would need its own fresh development registration; do not tune against these consumed six results and then treat them as independent validation.
