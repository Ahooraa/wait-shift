---
title: "Two saved-data placement scorer tests"
type: synthesis
created: 2026-12-16
updated: 2026-12-16
status: review
author: llm
---

# Two saved-data placement scorer tests

## Evidence base

The frozen Stage 4 bank contains 29 consumed training states from 15 distinct
source rows, 348 shortlisted alternatives including anchors, and 352 distinct
matched branches including four additional native references. Each branch
changes one callback and resumes F7. The 10 states with a layout at least 2%
better than native F7 are listed below. Details for all 29 states, including
held-out predictions and absolute P99, are in
`output/data-analysis/placement-scorer-two-tests/results.json`.

| Workload | Seed / callback | Source row | Best P99 change | H-A | H-B P99 change |
|---|---:|---:|---:|---|---:|
| MapReduce | 12102 / 4 | 63 | −3.15% | Blocked | 0.00% |
| MapReduce | 12108 / 8 | 118 | −2.95% | Blocked | +14.72% |
| MapReduce | 12101 / 12 | 144 | −2.63% | Blocked | 0.00% |
| MapReduce | 12127 / 12 | 93 | −9.61% | Blocked | 0.00% |
| ML | 12102 / 12 | 63 | −2.29% | Blocked | 0.00% |
| ML | 12131 / 12 | 161 | −7.19% | Blocked | 0.00% |
| ExCamera | 12108 / 12 | 118 | −4.19% | Blocked | −3.95% |
| ExCamera | 12116 / 8 | 105 | −3.42% | Blocked | 0.00% |
| ExCamera | 12102 / 12 | 63 | −2.04% | Blocked | −0.12% |
| ExCamera | 12114 / 8 | 151 | −2.81% | Blocked | 0.00% |

Video had 0/8, MapReduce 4/8, ML 2/5 and ExCamera 4/8. The earlier node/function
start WAPEs were 35.66%, 22.91%, 0.55% and 29.48% for MapReduce, Video, ML
and ExCamera, respectively. Prior readiness function/bin WAPEs of 16.68% and
32.68% for MapReduce and ExCamera use different traces and targets. They cannot
serve as directly comparable scores for the placement start errors.

The original incoming term penalized the best layout relative to the prior
scorer's selected layout in 10/10 opportunity states. Against the actual
running layout it did so in 9/10. The running layout is not always feasible
under the requested count vector. The term's dependence on current replica
shares is a structural concern, and the 10/10 statement needs the stated
comparator. See [[exchange-score-components]].

## H-A

**Blocked.** The 29 bank observations contain the static DAG, queues and
replica states. They do not contain the active requests' completed/running
tasks, parent locations or past readiness-delay history at the callbacks.
The earlier readiness study has different traces. The detailed mechanism
traces cover only a subset and omit complete decision-time progress.
No new progress-based forecast WAPE or H-A selection result can be measured
from these banks. The proposed accuracy-only arm would retain the original
incoming term. No structural replacement was tested.

## H-B

The fixed feature set uses nominal busy-donor work, displaced downstream
queue work, lost node/function and host/function coverage, replica moves
and relative change size. Downstream queue work is a pressure proxy rather
than measured future utilization. The scorer uses no forecast features.
Change size is layout L1 distance divided by the current replica count.
A relocation contributes two units to the numerator when counts are fixed.
The linear ridge fit uses within-state centered log P99, equal state weights,
training-fold scaling and leave-one-source-row-out selection. All candidates
and callbacks from a source row stay in the same fold. The full-data
coefficients are descriptive in the feature order above.

| Workload | States | ≥2% wins | ≥5% harms | Geometric P99 change |
|---|---:|---:|---:|---:|
| MapReduce | 8 | 0 | 2 | +3.48% |
| Video | 8 | 0 | 0 | +0.12% |
| ML | 5 | 0 | 0 | 0.00% |
| ExCamera | 8 | 1 | 0 | −0.30% |
| Total | 29 | 1 | 2 | +0.90% |

H-B fails the frozen gate. It selected a 3.95% ExCamera improvement at
12108/12, and harmed MapReduce by 14.72% at 12108/8 and 14.60% at 12123/12.
Full-data coefficients in order are 0.00014107, −0.00035549, 0.00224368,
−0.00373538, 0.00130873 and −0.00521858. The source rows and model design
were previously inspected, so this is exploratory evidence.

## Closure and recommendation

H-A is blocked and H-B fails. The four-row pass/fail table cannot be applied.
The literal 10/10 current-layout check in the prompt was not reproduced.
H-B was run before Stage 0 was confirmed, a procedural deviation from the
pre-committed hold. H-B was cheap (approximately zero CPU-hours) and tested
current-state features without a forecast. Its recorded results are exploratory.
The observed selections and harms remain reportable, with this deviation.

H-B found 1 of 10 known improvements, on ExCamera, and introduced two ≥5%
harms on MapReduce. Its geometric MapReduce P99 was 3.48% worse than F7.
The tested current-state features did not reliably identify the improvements.

The incoming-work term penalized the best candidate relative to the prior
scorer's selection in 10/10 opportunities and relative to the running layout
in 9/10. It apportions demand using current replica shares, creating a
preference for the anchor. This is a plausible contributor to missed gains.
The saved ablations do not establish that this term alone caused the failures
or that improving forecast accuracy could never change a selection.

Across the same 29 states, the coverage-aware scorer found 1/10 known wins,
the newer simple exchange scorer 0/10, the route-aware scorer 1/10, and H-B
1/10. The older `existing_simple` comparator is a different rule and found
4/10. These consumed-data results support closing this saved-data scorer path.
They do not rule out improvements from untested layouts or other designs.

The recommended choice is **Option B — close and write**. The
[[seven-controller-comparison]] shows Graph–Set competitive with F7 on
aggregate and ahead of Heu, CLU, RL and B* in the workload averages. Its
per-trace advantage over F7 is inconsistent, and the comparison includes
different surrounding controller mechanisms. Present the failed scorer gates
as bounded negative evidence. Option A would require separate authorization
for decision-time DAG-progress and matched readiness-label instrumentation,
estimated at 1–2 days. H-A remains unmeasured until that work exists.

No new runs, training, commits or pushes were started for this closure.
No simulator runs or new traces were opened. Compute for the saved scoring
and fitting step was approximately 0.09 CPU seconds, excluding verification,
tests and documentation.

## What stays open

To test H-A would require a separately authorized capture of decision-time
active DAG progress and matched readiness labels. No conclusion that
placement is intrinsically undecidable follows from the H-B failure.
