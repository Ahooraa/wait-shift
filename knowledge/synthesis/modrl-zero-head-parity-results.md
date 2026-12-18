---
title: "MODRL Graph–Set zero-head parity results"
type: synthesis
created: 2026-12-14
updated: 2026-12-14
status: review
author: llm
methodology: quantitative
---

# MODRL Graph–Set zero-head parity results

## Finding

The initialized Graph–Set D3QN router reproduces deterministic completion-time routing on all four tested workflows. The exact parity gate matched the source row and trace offset, arrivals, initial layout, every route choice, task-keyed execution draws, all reported metrics and the simulator event hash. This is an implementation check, not a performance comparison with F7 and not evidence that a trained router improves P99.

## Full-run results

| Workload | Route decisions | Requests completed | P99 makespan (s), same in both arms | Full-run parity |
|---|---:|---:|---:|---|
| MapReduce | 313,857 | 34,409 | 9.422 | Pass |
| ML | 281,946 | 92,768 | 6.194 | Pass |
| Video | 5,832 | 1,914 | 32.751 | Pass |
| ExCamera | 6,480 | 401 | 107.062 | Pass |

Each pair used seed 1307, Azure F1 development arrivals, nominal \(\rho=0.5\), 10 logical nodes, rounded CAP-W2 and HOST-1. All requests completed. The per-workload files retain the full parity checks, hashes, metrics and timing records under `output/data-analysis/modrl-router-parity-v1/`.

The fast parity mode is an exact inference-only shortcut. It refuses to run during training and checks that the final layer of the advantage head is exactly zero. With zero advantage, the dueling value is common to all actions and cannot affect their order; the remaining score is the analytic projected-finish prior. The router therefore selects by projected finish time, then transfer time, then node ID—the same ordered candidate key as the completion-time reference. Focused tests for zero-head ordering and deterministic tie handling passed (2 passed, 10 deselected).

## Full neural-path runtime check

The unshortened model path also passed ExCamera parity over 6,480 decisions. On edge-4, its full run took 42.77 s versus 6.62 s for completion-time routing, or 6.46 times as long. Mean scorer time was 6.20 ms per decision and P95 was 8.48 ms; feature construction averaged 4.13 ms and P95 was 6.42 ms. This measures the untrained model's complete observation and neural-scoring path on one ExCamera trace. It is not a trained-router comparison.

The previously incomplete unshortened MapReduce path has now completed on edge-2. With the full Graph–Set forward pass active and its zero-initialized advantage head, it matched completion-time routing on all **313,857** root and late-bind choices; all **34,409** workflows completed, and arrivals, initial layout, keyed task draws, metrics and final event hash matched exactly. The live feature-cache audit matched **100/100** archived observations, and the direct same-state full-forward audit checked **50/50** decisions with no action mismatch (maximum within-state score spread (2.98\times10^{-8})). The event hash was `07ac86806f31013da94a4a904b3d1d025d` in both arms.

This exact full-path run took **2,511.59 s (41.9 min)**, compared with **130.95 s** for completion-time routing (19.2× wall time). Across 313,857 decisions, total scorer time averaged **7.51 ms** and P95 was **18.50 ms**; feature construction averaged 4.81 ms and P95 15.73 ms. This is a material implementation cost, not a simulator-time penalty, and will be reported in the pilot; no overhead cutoff was preregistered. The complete pair, parity summary, heartbeat, run log and exact `modrl_router.py`, `modrl_d3qn.py` and parity-runner snapshots are under `output/data-analysis/modrl-router-parity-v1/full-forward-mapreduce-v7/`.

The exact pre-fast-path versions of `dfps/modrl_router.py` and the ExCamera parity shard are preserved in `output/data-analysis/modrl-router-parity-v1/full-forward-source/`; their SHA-256 values match the ExCamera run manifest. All other code and input files in that manifest still match the project copies.

The earlier unshortened MapReduce attempt was stopped at simulated time 683.26/1,560 s and has no parity verdict; it is superseded by the completed v7 check above. The unshortened ML attempt was stopped at 663.68/1,560 s and remains incomplete. Their partial references and heartbeat records are preserved in `output/data-analysis/modrl-router-parity-v1/full-forward-incomplete/`.

## Scope and next gate

The four complete fast-path runs and the full-path MapReduce check use consumed development input seed 1307. No formal evaluation trace was opened and no model was trained. The exact shortcut establishes initialization parity; the full-path runs establish that the uncached scorer itself returns the same actions without changing its decision inputs. They do not measure trained-policy quality. MapReduce full-path overhead is high and will be reported rather than hidden in the bounded pilot.

The researcher selected Graph–Set versus an information-matched MLP as the primary claim and MapReduce as the first pilot. The corresponding preregistration and metadata-only split are recorded in [[modrl-graph-set-mlp-mapreduce-pilot]]. The documented Azure provenance limitation remains in force.

## Evidence base

- [[modrl-paper-adaptation-plan]] — design, scope and remaining registration decisions.
- [[modrl-paper-adaptation-review]] — independent review and implementation limits.
- `output/data-analysis/modrl-router-parity-v1/parity-summary-fastpath-v2.json` — combined summary and source hashes.
- Per-workload JSON records in `output/data-analysis/modrl-router-parity-v1/` — reference and zero-head runs, checks and event hashes.
