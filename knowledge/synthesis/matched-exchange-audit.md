---
title: "Why the matched swaps had little effect"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Why the matched swaps had little effect

## Exploratory protocol

Use previously consumed MapReduce outcomes only. No new simulations or model fits. Audit [[matched-exchanges]] for intervention size, donor and recipient coverage, F7 and branch hashes, actual controller gates, history of exposure and the correct reference layout. Contrast with the three prior generators on those same six snapshots, requiring identical observations, F7 P99 and event hash, arrival, completed cohort and service hashes. Compare all saved alternatives and equal-budget first three per generator. Treat each state as one unit. Inspect the v1 busy-removal proxy against the actual running counts and idle/cold-first removal rule. Distinguish exposure relative to the proposal from incremental deployment cost. Retain the original results.

### Recovery check

Re-index the larger step 3 and step 4a training searches by exact state and change size. Require parity against the saved native reference, matching arrivals, draws, cohort, coverage, capacity, function totals and applied change count. Deduplicate identical layouts per state. Use full-run P99 ratios to F7. A useful candidate is at or below 0.98 and a catastrophe at or above 1.20. Compare distinct non-F7 candidates with identical absolute change from current, counting additions and removals separately. Report the stricter subset also matching distance from F7. Separate the first decision from later ones. Keep within-family results and source-row counts, as adaptive searches can produce many related pairs. Count the number of qualifying pairs and source rows, including ties. No claim of prospective validation.

Test simple fixed decision-time orderings, lower safer. Use total busy removals, worst fraction of busy replicas removed in a function, local queued service work exposed to removal, and the share of shuffle on nodes without any reduce replica. Test a function-specific donor and recipient score using the absolute mismatch between local parent output share and child capacity share on each DAG edge, weighted by edge MB, using node and physical host separately. Also report the original frozen Ridge in sample. No selected cutoff or hyperparameter search. Average comparisons within state, then states within source row, then rows equally. Ties earn half. A potential feature for a new independent test needs at least 70% ordering accuracy across at least five distinct source rows, at least 60% after removing any single contributing row, and support from at least three later rows with at least 60% later accuracy. Otherwise hold. A signal in consumed data cannot authorize training.

## Evidence base

[[placement-risk-diagnosis]], [[placement-exchange-ranking]] and archived simulator comparisons. Historical source provenance is limited.

## What stays open

A missing matched class prevents a test of discrimination. These single changes cannot estimate performance of a repeated placement policy.

## Additional descriptive check after pair ordering

The host mismatch score stood out among later pairs. To check selection bias, take the minimum host mismatch over every available option including F7, with ties going to F7 then original order. Compare against original Ridge and hindsight best on the same banks. Report first and later callbacks separately and each prior 15-row generator separately. Exclude row 24 as in the original validation. These are consumed outcomes. Search banks include adaptive proposals and can only support offline comparisons. Report wins, harms, catastrophes, worst loss and geometric P99 reduction with equal weight per source row. This check cannot turn a failed primary gate into a pass.

Check feasibility of generating broader sets without outcomes. On the six original snapshots sample a fixed number of seeded permutations of equal-weight individual replica slots across nodes from the F7 proposal. Preserve exact counts, node weights and coverage. Group on absolute running change and distance from F7 together, aiming to move half the replicas from F7. Select three distinct movements at the same distances spanning host mismatch. This is a feasibility demonstration with no replay or outcome claim.

### Scale and selection diagnostics

Describe how many reassignments the archived wins and catastrophes actually used. Summarize ≤4 versus >4 moved relative to F7 on the six states. Check whether the prior v1 ranking comparisons with at least two percentage points between alternatives are affected by the exposure correction. Check the original five fixed scores that were registered alongside the fitted rankers. These are exploratory breakdowns.

### Feasibility amendment before the second dry run

The equal-weight slot permutations only yielded 28–40 reassignments per state. In the archived later search, useful layouts moved 44–126 replicas from F7. Test a broader generator using the existing block search's global integer allocator with fixed random objectives, 128 proposals per state. Group by both distances as before. Aim for half the replicas, choose the group nearest the target with at least three distinct layouts, then take the three spanning host mismatch as before. This is a feasibility check, without outcomes. In the archive also count how many states contain any group of at least three options with both distances equal, selecting the first available group nearest half using no labels, then checking its three choices retrospectively. This is deliberately separate from counting outcome-selected pairs.

## Results and decision

**The sampling problem is fixable. Reliable selection remains unresolved.** All three local changes per state moved just four of 137–179 replicas relative to F7, or 2.2–2.9%. Each node participated in at most one swap. No candidate could merge several replicas at a single destination. Four of six callbacks had no queued tasks. Only two of 18 alternatives removed capacity where work was queued, and only one added capacity where work was queued. Sampling the extremes of donor exposure gave very little variation in recipient demand.

### Did the simulator ignore the exchanges?

Each of the six controls reproduced the saved event hash and P99. Each state had four distinct event hashes. The 15 alternatives in states where F7 would have retained the running layout produced exactly four more cold starts than F7 over their runs. Row 12 already changed 46 replicas in F7 and all branches logged 59 cold starts. The F7 configuration has no minimum-change threshold or change cap. The actual decision path calls the policy and applies a changed target in `dfps/o3s.py`. The archived v1 runner did not retain the per-callback applied layout, so direct confirmation of every assignment is unavailable. The evidence argues against a skipped intervention. F7's late binding, mover and subsequent decisions remain active. The archive cannot decompose their causal effects.

### Corrected donor accounting

The original busy-removal feature subtracted live idle counts from reductions relative to F7's proposed layout. When F7 itself changes the running layout, this confuses cancelling a proposed addition with removing a live replica. Compare both options to the same live layout and compute excess busy counts over each target after idle and cold removal. Report the difference from F7 separately. Reject unresolved pending swaps or additions in this check. On row 12 candidate 3 the estimate changed from one to zero, the only such change in the 18. The layout increased P99 by 0.008%. The correction cannot explain the missing wins. The v1 results and code remain frozen. The repair also counts queues losing all local replicas separately, since dividing by a denominator floored at one obscures the difference between one and zero replicas.

The five original warnings were also scored separately from the prior fitted rankers. Among three pairs with a gap of at least two percentage points in rows 14 and 15, busy removal and mover exposure ordered all three correctly. Queued donor work had 75% row-weighted accuracy and both queue pressure and additions near queues scored 50%. The correction affects none of these pairs. The small test still has zero strict win/catastrophe pairs.

### Same six snapshots

| Generator | Alternatives | ≥2% wins | ≥5% harms | ≥20% catastrophes | Best P99 reduction | Worst P99 rise |
|---|---:|---:|---:|---:|---:|---:|
| Two disjoint swaps | 18 | 0 | 1 | 0 | 0.53% | 5.69% |
| Balanced | 18 | 0 | 3 | 1 | 1.53% | 118.70% |
| Coordinated | 18 | 0 | 1 | 0 | 1.06% | 12.75% |
| Mover-history bank, first three | 18 | 1 | 5 | 2 | 2.80% | 159.05% |
| Mover-history bank, all five | 30 | 3 | 10 | 5 | 2.80% | 159.05% |

The final two rows overlap. The three wins came from rows 12 and 14, moving 74, 72 and 77 replicas relative to F7. The 159.05% regression on row 8 moved 62. These differences combine generator and size. They do not establish that increasing change causes improvement. The matched sizes apply across candidate options. F7 can itself change fewer replicas.

### Recovering missed comparisons

The prior comparison omitted the larger adaptive searches. Their 1,100 distinct non-F7 alternatives cover 27 states on 16 MapReduce training source rows. The saved native parity controls, complete cohorts, service draws, arrival hashes, function totals, capacities and number applied at the sampled callback were checked. There are 112 equal-current-change win/catastrophe pairs in 17 states on 12 rows, of which 79 pairs come from row 121. Requiring equal distance from F7 as well gives 85 pairs from five states on five rows. All of these stricter pairs are later decisions. Source-row weighting is essential.

| Lower score preferred | All 12 rows | First, 11 rows | Later, 6 rows | Both distances, 5 rows |
|---|---:|---:|---:|---:|
| Busy replicas removed | 42.6% | 49.6% | 26.0% | 11.3% |
| Worst function fraction exposed | 48.1% | 53.3% | 30.1% | 41.1% |
| Queue exposure | 55.2% | 59.1% | 41.7% | 40.0% |
| Shuffle without local reduce | 44.3% | 47.3% | 41.3% | 39.6% |
| Node mismatch | 45.3% | 51.2% | 51.5% | 41.8% |
| Physical-host mismatch | 59.2% | 59.9% | 75.5% | 70.6% |
| Original Ridge, in sample | 51.5% | 53.3% | 60.5% | 52.6% |

Physical-host mismatch sums the edge volumes multiplied by half the absolute difference in the two stages' replica shares across physical hosts. It measures placement balance along a DAG edge. Actual traffic depends on routing. The 75.5% later accuracy is conditional on being given a useful and a catastrophic layout. The 59.2% primary accuracy misses the 70% gate. Within the two search families separately it reached 60.4% and 38.5% on their respective eligible rows. In the later search banks, minimizing mismatch across all choices including F7 kept F7 ten times in 11 states, missed all eight available ≥2% wins and chose one 61.53% regression. The resulting row-weighted geometric P99 rose 4.91%. Hindsight could save 6.81% on the same banks. On the other 15 later snapshots the same score selected no material win in any of the three generators. Pair accuracy alone cannot justify a selector.

### What can be fixed now

Requiring matching distances both ways and at least three alternatives, ten archived states had a qualifying group. Selecting the group nearest half the replicas and taking low, middle and high host mismatch yielded a win and catastrophe in two states. On row 161, moving 44 replicas relative to F7 yielded a 12.89% improvement or a 20.99% regression. On row 121, moving 72 yielded a 9.27% improvement or a 93.31% regression. The underlying banks were built with outcome-guided search, so these are descriptive contrasts.

For the six original snapshots a dry run of the equal-weight generator moved 28–40 replicas. A broader integer allocator gave three feasible distinct candidates per state moving 70–95 replicas relative to F7, preserving coverage, capacity, function counts and both distances within each group. This demonstrates feasibility only. The new proposals have no measured P99. The implementation is separate from the frozen study. The next comparison would have to test choosing from the complete bank with the option to keep F7, measuring missed gains and severe losses across separate rows. Hold Graph–Set training.

### Reproduction and quality checks

Run `python -m testbed.diag.matched_exchange_audit` followed by `python -m testbed.diag.matched_exchange_repair`. Outputs are in `output/data-analysis/matched-exchange-audit/`. The initial protocol digest was `31a0173b55a6dda928005d75bc1d9c575aca96199cd5e72046af4590a02001db`. Subsequent descriptive analyses are identified above. The review checked the decision hook, actual cold and busy removal order, source grouping, threshold boundaries and candidate eligibility. No new outcomes, traces or learned parameters were generated.
