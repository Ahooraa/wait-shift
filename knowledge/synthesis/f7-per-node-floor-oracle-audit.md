---
title: "Exploratory oracle audit of the F7 per-node release bank"
type: synthesis
created: 2026-12-10
updated: 2026-12-10
status: review
author: llm
---

# Exploratory oracle audit of the F7 per-node release bank

## Evidence base and scope

This saved-data-only audit follows [[f7-per-node-floor-selection-results]]. It reads the 493 already validated branches for the six reserved development traces in each of ML, MapReduce, Video and ExCamera. It adds no simulator outcomes and does not train a model. The analysis is exploratory because the oracle summary was not a registered primary endpoint.

The pasted prompt's 5.8–6.2% simple-rule figure refers to an earlier cumulative-release replication, not these v2 six-trace per-node results. In v2, the global rule's median full-run capacity saving is 6.99% on ML and 6.47% on MapReduce; see the matched results in [[f7-per-node-floor-selection-results]].

For each sampled callback state, the **bank oracle** is the branch with the greatest capacity saving among the recorded keep/global/structural/exchange bundles that passes the registered P99 guard against native F7. It is an outcome-informed ceiling over this fixed bank, not a practical decision rule and not an oracle over all feasible actions. The 1.0 percentage-point margin and 1.05× P99 guard are reused from the registered same-state selection-gap definition for descriptive comparison.

The sampled states are three points within each trace and their branches share the same request cohort and overlapping future. Their savings must **not be added together** to make a cumulative per-workload oracle policy. Each branch changes one callback decision, then native F7 continues without additional voluntary releases. The independent unit remains the source trace, not each state or branch.

## State-level headroom

The table reports median and maximum differences in percentage points of capacity saving for states where the compared rule bundle also meets the P99 guard. A positive `oracle − rule` means the best observed bundle saved more capacity than that rule's bundle at that state. `global − structural` is positive when the global bundle saved more.

| Workload | States / traces | Median oracle saving vs F7 for one callback | Oracle − global: median / max / SD (pp) | Oracle − structural: median / max / SD (pp) | Global − structural: median / min–max / SD (pp) | States / traces with ≥1 pp oracle gap vs either rule |
|---|---:|---:|---:|---:|---:|---:|
| ML | 18 / 6 | 0.604% | 0.000 / 0.023 / 0.005 | 0.149 / 0.487 / 0.122 | 0.149 / 0.000–0.487 / 0.123 | 0 / 0 |
| MapReduce | 18 / 6 | 0.562% | 0.018 / 0.104 / 0.038 | 0.005 / 0.356 / 0.081 | 0.004 / −0.102–0.356 / 0.096 | 0 / 0 |
| Video | 18 / 6 | 0.462% | 0.000 / 0.132 / 0.040 | 0.225 / 0.528 / 0.158 | 0.261 / 0.000–0.528 / 0.179 | 0 / 0 |
| ExCamera | 18 / 6 | 0.415% | 0.000 / 0.102 / 0.029 | 0.194 / 0.342 / 0.143 | 0.246 / −0.052–0.342 / 0.166 | 0 / 0 |

The bank oracle chose the global bundle in 17/18 ML states, 8/18 MapReduce states, 13/18 Video states and 11/18 ExCamera states; it chose an exchange bundle in most remaining states. The best observed bundle exceeded either rule by less than the registered 1.0 pp margin in every state. Thus this bank shows little additional measured capacity headroom beyond the existing rankings. It does **not** show whether an online model could predict the smaller differences; the oracle itself uses branch outcomes that are unavailable at decision time.

## Audit of the count-floor comparison proposal

The proposal describes a “count-floor” arm as distinct from the current “release-and-readd” policy. In the actual implementation, however, a release is already a temporary per-`(node,function)` target cap: it lowers that pair's allowed target by one, removes an eligible idle replica when the target is applied, and lets F7's ordinary target take effect after the hold expires or exits for observed pressure. This is the existing temporary count-floor mechanism, not a separate saved-data arm.

The 72 full-run rows and 493 replay branches contain native F7, global release, structural release, keep, and bounded exchange bundles. They contain no independent persistent-count-floor or alternative lifecycle arm, nor per-instance causal records that would let one reconstruct such an arm's cold-start savings. Therefore a “count-floor versus release-and-readd” performance comparison cannot be calculated from these saved outcomes. Treating the existing policy as one side and relabeling its outcome as the other would be a duplicate comparison, not evidence.

A genuinely different arm would first need an operational definition—for example, whether the target reduction persists across callbacks, how F7 re-layout updates interact with it, and how the removed capacity is restored. Evaluating it requires new matched simulation outcomes. Reusing these seeds would be development-only, not an independent replication; a confirmatory claim would need separately reserved traces and a new registration.

## Decision

**Do not train a transformer on this candidate bank.** Its outcome-informed upper bound adds less than 1.0 pp over the existing rules in every sampled state, so this study does not supply a material selection gap. The finding is bounded to one-action replay bundles at the sampled callbacks and to temporary count-floor release under the registered load; it does not prove that all structural selection or placement opportunities are exhausted.

No count-floor comparison was run, because the saved data do not contain a distinct count-floor arm. No new outcomes or fresh traces were opened, and transformer training remains stopped.

## Reproducible outputs

- State-level table: [`oracle_states.csv`](../../output/data-analysis/f7-per-node-floor/oracle_states.csv)
- Workload summary: [`oracle_summary.json`](../../output/data-analysis/f7-per-node-floor/oracle_summary.json)
- Analysis script: [`f7_per_node_floor_oracle.py`](../../output/data-analysis/f7_per_node_floor_oracle.py)
- Parent study: [[f7-per-node-floor-selection-results]]

## What stays open

Whether a separately defined persistent count target has lower lifecycle cost than temporary holds, and whether a different decision family within the dissertation's placement/re-placement scope has learnable structural headroom. The current evidence does not answer either question.
