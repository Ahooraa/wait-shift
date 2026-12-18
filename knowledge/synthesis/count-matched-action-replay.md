---
title: "Matched placement action replay"
type: synthesis
created: 2026-12-07
updated: 2026-12-07
status: draft
author: llm
---

# Matched placement action replay

## Registration

Test whether the count-preserving moves and swaps from [[count-matched-action-interface]] expose repeatable full-workflow P99 improvements on fresh ML development traces. Reserve four traces from metadata across repository and local testbed archives, excluding held-out seeds 7–10, reserved IDs and same-row windows within 60 minutes. The reservation manifest records scan limitations; stop on an unresolved overlap.

At the first scheduled re-layout at or after the 60-second measurement boundary, capture F7's state and proposal. Fix a deterministic bank: keep the proposal, the first and middle feasible move, and the first and middle feasible swap in stable action order; deduplicate layouts. If an action type is unavailable report it, without substitution. Apply one candidate once and let F7's sizing, router, mover, lifecycle and subsequent re-layouts continue normally. Each branch uses identical arrivals and keyed service draws. This is a one-decision headroom diagnostic starting from F7's proposal, not an independent RL policy.

Check initial layout and arrival hashes, decision event prefix and observation, node capacity and exact function counts. Compare the keep branch against a separately reconstructed uninstrumented F7 control by event hash and metrics. Require all measured arrivals to complete in every accepted branch; with identical arrival IDs and all completed, cohorts match. Capture P99 from arrival, mean, P50, cross-host MB per completion and request moves. Record per-branch timing, missing actions and failures. Stop on parity failure, incomplete runs, infeasibility or 45 minutes per branch.

Material headroom is a P99 reduction of at least 1% in at least one tested action on at least three of four independent traces. Report best tested actions as hindsight and count harms of 1% or more separately. If this gate passes, reserve another disjoint split before comparing a simple action policy with Graph–Set or training RL; otherwise stop this action neighborhood. Do not access formal evaluation traces or train in this study.

## Results

All four registered fresh development traces finished: seeds 3000–3003, with distinct Azure rows and no archived or reserved window found within 60 minutes on the same row. The metadata scan covered 18,835 files and 53 manifests; 16,583 files lacked trace-window identifiers, so disjointness is limited to the identifiers available in the archives. The reused reservation utility labels its manifest as an earlier task-move study; its four `stage4_replays` entries are the traces reserved for this study and there is no conditional split.

Each trace had three distinct actions: keep and two swaps. No single-replica move was feasible. All measured requests completed, every branch reproduced the saved decision prefix, and the keep branch exactly matched a separate native F7 run by event hash and metrics. The candidate proposals preserved per-function counts and respected node capacity. The controller log reports a layout switch on each swap branch. In an instrumented repeat, the matrix passed to `apply_placement` matched each proposed layout exactly; all branch event hashes matched the original run. The live replica transition can be deferred while busy containers complete, so this check establishes the accepted target, not instantaneous physical readiness.

| Seed | F7 P99 (s) | Best tested swap P99 (s) | Best change | Worst change | Completed per branch |
|---:|---:|---:|---:|---:|---:|
| 3000 | 0.765327 | 0.765550 | +0.029% | +0.034% | 51,592 |
| 3001 | 0.767187 | 0.766990 | −0.026% | −0.015% | 53,164 |
| 3002 | 0.766938 | 0.766638 | −0.039% | +0.014% | 56,029 |
| 3003 | 0.768507 | 0.768507 | 0.000% | +0.027% | 39,261 |

Best tested swap is selected after observing outcomes and is a hindsight bound. No trace reached the preregistered 1% improvement; no branch worsened P99 by 1%. **Decision: stop this registered one-swap neighborhood.** The observed changes provide no evidence for training RL or the transformers. This result is limited to one sampled time, two fixed swaps and the ML workload under the specified load. Raw branches, cross-host MB and moves: `results/host-network/count-matched-action-replay/`.

No model was trained and no formal evaluation traces were opened.

## Evidence base

The saved-state action feasibility audit is [[count-matched-action-interface]]; the preceding count-matched negative result is [[hsp-count-matched-ml-placement]].

## What stays open

Whether a deployable policy can generate an independently feasible starting layout and reliably select useful actions without observing future outcomes.
