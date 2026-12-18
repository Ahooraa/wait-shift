---
title: "Results of the frozen local-conversion scorer"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: review
author: llm
---

# Results of the frozen local-conversion scorer

## Evidence base

This is the training-only, same-state screen preregistered in [[f7-conversion-simple-scorer]]. Four fresh metadata-reserved MapReduce traces (2384–2387) were used. HOST-1, rounded CAP-W2 and F7's sizing, router, lifecycle, mover and scheduled re-layout stayed active. A consumed seed-2100 pilot reproduced the historical gated event hash and passed a forced-decision prefix, state, draw and cohort check. All four fresh native reconstructions matched their captures by event hash, metrics and per-request outcomes. All 16 matched alternatives passed the decision-state and prefix checks, keyed service-draw and complete-cohort checks, the one-forced-action check and simulator invariants. Input freeze verification passed after the runs. Formal evaluation and held-out traces were not opened.

The fixed scorer uses recipient and donor projected work, recipient cold-start, and a time-to-re-layout multiplier. It selects convert for positive predicted gain, otherwise keep. The score is a pressure proxy in seconds, not a predicted P99 difference.

## Registered result

Four states per trace were sampled: the earliest accepted and rejected feasible decision in each of two measurement-window halves. The captured eligible hook counts were 14,289, 14,085, 9,279 and 14,028 respectively; these repeated events are neither independent traces nor a representative random sample. The 16 selected states gave 2 material conversion wins, 1 material conversion harm and 13 ties using the registered ±1% P99 threshold.

| Seed, sampled state | Score choice | Keep P99 | Convert P99 | Conversion effect | Assessment |
|---|---|---:|---:|---:|---|
| 2384, early rejected | Convert | 1.563 s | 1.715 s | +9.70% | False conversion |
| 2385, late rejected | Convert | 1.544 s | 1.319 s | −14.56% | Correct win |
| 2386, late rejected | Keep | 1.639 s | 1.615 s | −1.46% | Missed win |

For all three material states, the native gate selected keep. Across the three non-ties, the scorer ranked one correctly and two incorrectly (1/3). The three non-tied states occurred in three traces; one trace had a correctly selected material win. This fails the frozen requirements of four traces with non-ties, ≥75% correct non-ties and three traces with correctly selected material wins. One false conversion equals one correct material win, satisfying only that condition. This small, stratified screen cannot establish population-level accuracy; ties cannot be counted as correct predictions.

At the false conversion on 2384, 8,239 workflows improved and 6,548 worsened even though full-run P99 rose; the largest individual loss was 1.222 s. Donor-stage queue-to-start P99 rose from 0.105 to 0.115 s. At the correctly selected 2385 win, 8,043 improved and 4,103 worsened, with a largest loss of 0.617 s. These results count the complete measured request cohort and illustrate why task-level relief is not a sufficient whole-workflow tail objective.

The eight sampled native-accepted decisions were all P99 ties under the registered threshold. Keep and convert had the same total number of conversions in each such matched pair; that count alone does not establish an identical later conversion, but is consistent with the previously observed fast replacement behavior. The [full per-state table](../../output/data-analysis/f7-conversion-simple-scorer-results.csv) includes scores, timings, donor waits, losses, cross-host traffic and conversion counts.

## Interpretation and limitations

The rule did not reliably rank the few material outcomes, so it is not yet a sufficient comparator for a transformer claim. Each action replay changes one decision and allows the gate to continue. If later actions quickly replace it, a tie measures a small timing change and does not prove that the entire conversion mechanism has no effect. Nor does a full-run P99 difference isolate which downstream workflow caused the result. The sample deliberately overrepresents accepted decisions; do not extrapolate its rates to all 51,681 recorded eligible hooks.

The timing multiplier is a design limitation: for a positive time to re-layout it rescales the score but does not change its sign, so it normally cannot change a binary action selected solely by sign. Only zero time can change that choice. Consequently this study did **not** test whether the amount of time remaining can improve ranking with a meaningful decision threshold. A new timing-sensitive rule needs a new preregistration and disjoint traces; do not tune it on these consumed results.

The initial metadata reservation attempt encountered an output-directory conflict created by the consumed-seed pilot before writing a manifest. A separate metadata-only scan reserved the four traces, after which the final manifest and sources were frozen before fresh outcomes. No fresh outcome preceded the freeze.

## Decision

Stop before transformer training on this score. The observable features are available, but this experiment does not show reliable action ranking or an advantage beyond a simple rule. A defensible follow-up must address fast action replacement or compare a frozen short sequence, and test a timing-sensitive rule explicitly on a separate development split; any claim still needs full-run P99 and donor harm checks.

## What stays open

Whether a different feasible action, an explicitly timed retention or short sequence can yield repeatable P99 improvements, and whether a graph/set model can beat a properly validated simple comparator, remain open.
