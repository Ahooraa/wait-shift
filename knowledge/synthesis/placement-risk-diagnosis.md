---
title: "Why the placement harm guard missed costly exchanges"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Placement risk diagnosis

## Exploratory protocol frozen before scoring

The outcomes have already informed hypotheses. This is a retrospective mechanism check. Use only saved MapReduce banks. No fitting, simulation, threshold sweep or outcome-based exclusions. Reproduce the frozen 5% classifier, its 0.5 veto and original Ridge first. Check how many rows account for earlier successes, sensitivity to removing row 86, support for change size in the fit, queue sparsity, and the score contributions of state and candidate. Check the effect of removing the change-size term from Ridge as an attribution diagnostic only.

Compare the early validation and development banks separately with the 15 separate later source rows of [[placement-risk-validation]]. On those same 15 states also compare balanced and coordinated exchanges, verifying matched inputs and reference outcomes. These are paired generator checks with no additional independent rows. Keep singletons in policy denominators. Exclude F7 from detection metrics.

The hypothesis is that removing service where work is already arriving exposes a donor to congestion before replacement capacity becomes usable. Freeze the following warning scores relative to F7. Flag strictly positive increases at tolerance 1e-9.

- Total absolute change from current counts as a control.
- Number of busy replicas exceeding target counts on their node and function, an exposure proxy.
- Worst function load divided by surviving replicas, using the observed arrival rate times nominal service and the sum of nodewise minima of current and proposed counts. Treat zero surviving capacity as half a replica to keep scores finite.
- Share of shuffle replicas without a local reduce replica, and maximum node share of shuffle as separate locality and concentration checks.
- Where past history is available, the sum of fractional losses of current function capacity on each node weighted separately by recorded queue samples and by prior mover arrivals. Use the preceding 60 seconds only.
- As a joint check, flag a rise in busy exposure OR in worst surviving load. All alternatives use the same decision-time observation.

Define useful as at least 2% lower full-run P99 than F7, harmful as at least 5% higher and catastrophic as at least 20% higher. Count detections, useful rejections, within-state harm versus useful ordering (ties half), and original Ridge choices vetoed back to F7. Report geometric P99 reduction, missed material opportunities and worst regression. A warning merits independent replication only if it catches at least 75% of catastrophes while retaining at least 80% of useful alternatives in each later bank with both classes, improves the mover-bank Ridge result and never worsens the other two. Missing classes prevent a pass. No transformer decision follows from reused outcomes alone.

## Evidence base

[[placement-risk-features]] and [[placement-risk-validation]] provide the frozen classifier, reference results and source-row exclusions.

## What stays open

The early and later comparisons differ in both timing and generator. Historical source provenance is limited.

## Diagnostic follow-up after the initial tables

The frozen vetoes rejected many useful alternatives. Check whether this trade-off is intrinsic to their ordering. For each recorded continuous warning on each later bank, give an optimistic count of catastrophic alternatives detectable by any one-sided threshold retaining at least 80% of useful choices. This uses labels and cannot supply a deployable cutoff. Check the original classifier's contribution from capacity added where ancestor tasks queue, the within-state support of Ridge's change term across its full training corpus and the two opposing outcomes at row 33. These checks do not change the decision rule.

## Results and decision

**Hold Graph–Set risk training.** Exposure to recent mover destinations and busy replicas identifies risky exchanges. Neither safely distinguishes useful from catastrophic changes. The main 15 states have seven useful alternatives across four rows and nine catastrophic alternatives across five rows. Only three states contain both a ≥5% harm and a ≥2% win. Reusing these rows across generators gives three views of 15 states.

### Why the earlier success disappeared

1. **One extreme observation produced every veto.** On the 12 early development rows, all three detections came from row 86. Removing that row descriptively lowers harm AUROC from 0.811 to 0.670, with no remaining vetoes. All three alternatives removed the same signal of capacity added near queued ancestors. The feature sums positive replica additions from the current layout times nominal queued ancestor work at the same node, then subtracts the corresponding F7 quantity. Only one of 121 MapReduce training alternatives had a nonzero difference (+0.057889). On row 86 all three differences were −3.020633. Extrapolation added 6.53 to each log odds score. Zeroing this one difference with weights fixed lowers the three risk scores from 99.1–99.3% to 14.0–17.0%. This explains the earlier classifier decisions, without establishing the cause of the P99 losses.
2. **The later layouts moved outside training support.** In the 192 s mover bank F7 kept the running layout in 11/15 states. Nine states had empty queues. The ancestor difference was zero for 66/75 alternatives and positive for nine. Its learned contribution could only lower or leave risk unchanged. Changing more node–function cells also lowered risk for every alternative. The highest classifier score was 20.67% on a useful candidate. The +123.32% Ridge loss received 3.98% risk. Harm AUROC was 0.469, so reducing the 50% veto threshold alone has little support.
3. **Ridge also extrapolated.** Across all four workloads in its original training corpus, none of 132 banks with choices (384 banks total) varied the absolute change from current within a decision. Ridge fitted a negative change weight across states. All 75 mover alternatives increased change over F7 by 8–208 absolute count units, counting removals and additions separately. The negative term reversed the preference against F7 for Ridge's +123.32% and +27.99% regressions. Removing just that term from ranking changes geometric P99 reduction from −7.89% to +0.21%, but returns F7 in 13/15 states and misses all four material opportunities. It still leaves a 53.40% regression in the coordinated bank. This is a diagnostic of model behavior.

### Warning trade-offs

| Later generator | Warning | Harm AUROC | Catastrophes caught | Useful rejected | Vetoed Ridge gain vs F7 |
|---|---|---:|---:|---:|---:|
| Mover history | Frozen classifier | 0.469 | 0/9 | 0/7 | −7.89% |
| Mover history | Busy exposure | 0.773 | 9/9 | 6/7 | +0.17% |
| Mover history | Recent mover destinations | 0.706 | 9/9 | 6/7 | +0.17% |
| Balanced | Frozen classifier | 0.299 | 0/6 | No wins available | −5.83% |
| Balanced | Busy exposure | 0.873 | 6/6 | No wins available | 0.00% |
| Balanced | Recent mover destinations | 0.710 | 5/6 | No wins available | 0.00% |
| Coordinated | Frozen classifier | 0.756 | 0/4 | 0/1 | −2.89% |
| Coordinated | Busy exposure | 0.767 | 4/4 | 1/1 | −0.03% |
| Coordinated | Recent mover destinations | 0.759 | 4/4 | 1/1 | −0.03% |

These are single-decision full-run outcomes, with an F7 continuation. The veto applies to the original Ridge pick only. Alternative detection counts cover every non-F7 option. Busy exposure flagged 69/75 mover alternatives. Recent mover exposure flagged 47/75, caught 14/17 harms and preserved the useful Ridge pick on row 12. Both guarded policies missed three of the four material opportunities. Even choosing a threshold with hindsight to preserve at least six of seven useful candidates, recent mover exposure could catch only six of nine catastrophes, busy exposure four, and the original classifier two. Across the tested scores none reaches the required seven of nine. Early development busy exposure caught just one of five catastrophes.

Row 33 shows the gap. Candidates 4 and 5 had identical aggregate recent queue and move exposure, maximum surviving load, shuffle concentration and fraction of shuffle without local reduce. P99 fell 7.87% for candidate 4 and rose 91.11% for candidate 5. Their layouts differ only at nodes 1 and 4. Candidate 5 moves two shuffle replicas from node 1 to node 4 and exchanges map, reduce and root capacity between those nodes. The scores discarded where the changes landed. The saved results do not isolate which change caused the difference.

### Implications and verification

Keep the simple warning as a diagnostic. For any subsequent test, compare alternatives matched on change budget and retain the donor and recipient node identities, surviving idle capacity by function and recent mover routes. Check ranking within the same state on unseen source rows before fitting a learned guard. A model trained on equal-change options has no direct contrast for the effect of increasing churn.

The specification review checked the decision-time recorder, prior-60-second timestamps, nominal service times, source-row exclusions and frozen thresholds. Quality checks reproduce archived risk scores, match the late banks on observations, F7 event hashes, arrivals, cohorts and keyed service draws, and verify fixed function totals. The original protocol before scoring has SHA-256 `c65297d9a6258976c5ee9cf45ee6ad0b6668d84b536e061cffcaa18053897095`. The retrospective threshold calculation is separate. The script `output/data-analysis/placement-risk-diagnosis.py` writes scores, warning tables and checks in the matching output directory. No simulations, new rows or model fits were used.
