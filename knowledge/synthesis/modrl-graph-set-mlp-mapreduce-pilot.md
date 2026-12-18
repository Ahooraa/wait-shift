---
title: "Bounded MapReduce Graph–Set versus MLP D3QN pilot"
type: synthesis
created: 2026-12-14
updated: 2026-12-15
status: review
author: llm
methodology: quantitative
tags: [registration, online-routing, graph-transformer, set-transformer, d3qn, mapreduce]
---

# Bounded MapReduce Graph–Set versus MLP D3QN pilot

## Purpose and claim

This is a small, exploratory test of whether the Graph–Set representation improves online task-to-node routing over an information-matched MLP when both use the same D3QN algorithm and reward. The main claim is **representation value over the MLP**, not imitation of F7 and not a claim that the learned router is already a replacement for F7. Native F7 and deterministic completion-time routing are performance references. F7 continues to control sizing, scheduled re-layout, lifecycle and the request mover; the learned policy chooses destinations at the existing root and single-parent late-binding callbacks, with no F7 router fallback.

The exact full-neural zero-head same-state and MapReduce parity gate passed before the study split was opened. See [[modrl-zero-head-parity-results]]. It establishes implementation equivalence to deterministic completion-time routing at initialization; it does not establish a performance gain.

## Data and provenance

The metadata-only reservation selected six MapReduce windows from the Azure F1 trace cache. The deterministic selection rule scans unused integer seeds from 20,000 upward and keeps the first six whose 16-minute windows map to source rows not identifiable in the repository metadata index, with six distinct source rows. The first three are training rows and the next three are development rows:

| Split | Seed | Source row | Offset (min) | Peak/mean arrival ratio |
|---|---:|---:|---:|---:|
| Training | 20031 | 79 | 12031 | 1.672 |
| Training | 20087 | 112 | 896 | 1.732 |
| Training | 20136 | 178 | 10928 | 1.509 |
| Development | 20246 | 184 | 11822 | 2.031 |
| Development | 20325 | 43 | 1186 | 1.704 |
| Development | 20355 | 141 | 520 | 1.500 |

Training and development rows are disjoint from one another and from the identifiable rows, windows and seeds in the metadata index. This is **limited-provenance development evidence**, not globally certified independent data: the historical audit certified 0/200 Azure rows as conservatively clean because outcome-marked files without source-row identity remain unresolved. The registration does not describe these windows as globally clean, confirmatory, or formal evaluation data. Formal evaluation data stay closed.

The scenario is one MapReduce workflow, Azure F1 arrivals with nominal \(\rho=0.5\), 10 nodes, rounded CAP-W2, HOST-1, a 60-second warm-up, a 960-second measurement interval and up to 600 seconds of drain. Each matched set uses identical arrival streams, initial layouts and task-keyed service draws. Every arm must complete the same request cohort.

## Frozen comparison

The Graph–Set and MLP receive the same decision-time observation schema, eligible-action mask, normalization, reward, optimizer, training rows and update budget. The MLP sees the same raw observation fields in a fixed MapReduce-sized representation; it does not receive fewer inputs. The comparison is **information-matched, not parameter-count matched**. Raw node IDs are excluded from learned features and used only for deterministic ties.

| Component | Frozen setting |
|---|---|
| Graph–Set | width 32, 4 attention heads, 2 graph layers |
| MLP | width 32, maximum 10 tasks, 9 functions and 10 nodes |
| Shared D3QN | masked Double DQN, prioritized replay, Adam at 1e-4, batch 32, 256 updates per training row, target Polyak 0.005, gradient clip 10, elapsed-time discount \(\lambda=0\) |
| Exploration | \(\epsilon=0.10\); one fixed initialization per architecture; no checkpoint or seed selection |
| Replay | retain a uniform Algorithm-R sample of 4,096 transitions from each complete training episode, then use prioritized replay with capacity 12,288, \(\alpha=0.6\), priority floor 0.001 and probability floor \(10^{-6}\) |
| Reward | existing `TailExcessReward`; \(\tau\) and scale are the median of native-F7 training-row P99 values, computed before training; no development outcome enters reward or normalization |
| Normalization | one shared normalizer fit from deterministic every-100th completion-time callback observations on training rows only; that capture scorer returns the exact completion-time choice at every callback |

Each architecture trains once, from scratch, on the same three training windows in the registered order. It receives 256 updates after each row (768 updates total). There is no hyperparameter search, early stopping, checkpoint selection or retraining after viewing development outcomes. A training episode is invalid if it exceeds 400,000 transitions, fails to complete all requests, or does not yield the registered 4,096 retained transitions.

The 24-cell budget is frozen as follows: 3 native-F7 training references; 3 completion-time training captures for feature normalization; 3 Graph–Set training episodes; 3 MLP training episodes; and 12 development runs (F7, completion-time, Graph–Set and MLP on each of three rows). The development stage runs once after both checkpoints are frozen. Any missing, unmatched or incomplete cell is reported as such, with no replacement seed. For elapsed-time efficiency, each development row's four matched arms may run on one helper computer, and the three rows may run in parallel on different helpers. The four arms within a row stay on the same host so their decision-overhead measurements are paired on the same hardware; runtime environment is recorded per cell.

## Outcomes and decision rules

The primary metric is arrival-to-completion workflow P99 in absolute seconds. The primary comparison is paired Graph–Set versus MLP on the three development source rows, summarized by their geometric-mean P99 ratio and per-row direction. The Graph–Set representation gate passes only if:

1. Graph–Set/MLP geometric-mean P99 ratio is at most **0.98**; and
2. Graph–Set P99 is lower on at least **2 of the 3** development rows.

The **2% threshold applies to the geometric mean across all three row-level ratios**; it does not require a 2% improvement on each of two rows. The second condition is a separate direction check: Graph–Set must have lower P99 on at least two rows, by any positive amount. The F7 performance guard is assessed separately: Graph–Set geometric-mean P99 ratio to F7 must be at most **1.05**, and no individual row may exceed **1.10**. A Graph–Set win over the MLP with a failed F7 guard supports only a relative representation result; it does not establish competitive performance with F7. Completion-time results are reported as a third reference, not as the parity target for the learned claim.

Report every row's P99, completed workflows, moves and cross-host MB where available; matched input/cohort hashes; per-decision scorer mean and P95; total scorer CPU and end-to-end wall time; and the source-row paired bootstrap interval (10,000 resamples, fixed seed 20261214) as **descriptive only**. With \(n=3\), no confirmatory significance or workload-generalization claim is made. Do not choose a better-looking metric after outcomes.

The practical interpretation is fixed:

- **Representation and F7 guard both pass:** this is a **suggestive pilot result**, not a confirmatory or generalization claim. Only then consider a separately preregistered, adequately powered confirmatory study using additional independent source rows and multiple initialization seeds.
- **Representation passes, F7 guard fails:** Graph–Set beats the MLP on this pilot, but is not sufficiently close to F7 under the frozen guard.
- **Representation gate fails:** this is weak evidence against this particular training setup, not evidence that Graph–Set cannot help in general. Do not tune on these development rows or claim the model failed for all workloads.
- **Parity or matching fails / a cell is incomplete:** report a measurement or execution failure; do not interpret it as a model result and do not substitute another seed.

This pilot has only three development rows and one fixed network initialization per architecture. Its three training episodes are one episode per training row, not three independent initialization replicates. Consequently, either outcome is limited: a pass is suggestive, while a fail is weak evidence. No powered confirmatory study is authorized unless **both** the representation gate and the F7 performance guard pass.

## Training stop and heartbeat diagnosis

The jobs are now inactive, before any development run. MLP had already completed all three registered episodes and saved its final checkpoint; all three runs completed their full request cohorts. Graph–Set completed only seed 20031 (32,268/32,268 requests, 256 updates) and saved its progress checkpoint. Its seed-20087 episode was interrupted at the last heartbeat, simulated time 700.56/1,560 s; this in-progress episode was not checkpointed. The saved Graph–Set checkpoint therefore contains only seed 20031, and no final Graph–Set model exists. No development outcomes were opened.

The apparent shared stall was a **stale-heartbeat monitoring error**, not a simulator hang or a shared limit at 956 s. The simulator writes a heartbeat only when both the 20-second wall interval has elapsed and the popped-event count reaches a multiple of 1,024; it does not force a final heartbeat. Each episode also uses a seed-specific heartbeat filename. The last lines for the three completed MLP episodes were near 951–959 simulated seconds, but their saved records confirm completion. Graph–Set likewise completed its first episode after its seed-20031 heartbeat stopped near 956 s, then moved to seed 20087, whose latest heartbeat was at 700.56 s. The simulator heartbeat exposes aggregate active, waiting and queued-event counts only; it did not save per-function queues, active-workflow count, or event kinds, so those state details cannot be reconstructed from these runs.

The MLP per-decision scorer profile across its completed episodes was 2.98–3.16 ms mean and 3.66–4.05 ms P95. The completed Graph–Set episode was slower: 7.26 ms mean and 8.92 ms P95, with feature construction at 3.81 ms mean and graph encoding at 1.56 ms mean. A stop traceback from Graph–Set shows interruption inside the neural forward pass at the PyTorch linear layer in the function encoder, reached through late binding and `rank_state`; this is evidence of CPU-bound scoring cost, not a simulator livelock. A live MLP stack could not be collected because MLP had already exited; debugger attachment was also denied by the helper’s ptrace restriction.

The saved training metadata has two different frozen-file hashes: MLP records `0ea6ba1a4e55cb50ed5740d99320a47639387d1f90634073e2b763050c3b8ca0`; the Graph–Set recovery checkpoint records `a1bc83aac89fbf0e45d3e186b09ddcc2999467bfd8312cbe6daae7f60a8037ed`. The exact manifests are preserved separately under `output/data-analysis/modrl-graph-set-mlp-pilot-v1/`. Their comparison shows only the registration source hash, a wording clarification of the already-frozen 0.98-geometric-mean plus 2-of-3-direction gate, and the added pilot-interpretation text differ; the seeds, numeric thresholds, reward, model settings and training budget match. Thus the run-manifest hashes are not identical, and this is disclosed; the differences do not change the training actions or numeric decision rules. No development outcomes were opened.

If Graph–Set is continued from its saved checkpoint, seed 20087 must be rerun from its beginning. Its partial run reached 700.56 s in about 25.8 minutes, giving a rough 55–58 minute episode estimate if the pace is similar. Allow roughly another 40–55 minutes for seed 20136 based on the completed seed-20031 episode (39.9 minutes); therefore, the remaining Graph–Set training is approximately **1.5–1.9 hours**, with uncertainty from the unfinished row. This is a projection for review, not authorization to resume. The comparison remains paused pending a decision on whether to continue as registered or optimize the slow scoring path under a separately reviewed change.

## Evidence base and limits

- [[modrl-paper-adaptation-plan]] records the system design and researcher-selected scope.
- [[modrl-zero-head-parity-results]] records direct same-state and full-run parity, plus the measured scoring overhead.
- `results/host-network/modrl-graph-set-mlp-pilot-v1/` contains the metadata-only training and development reservation manifests.
- `output/data-analysis/modrl-graph-set-mlp-pilot-v1/frozen-study-inputs.json` will record the code, cache, workload and manifest hashes before any reference outcomes are opened.

The experiment is MapReduce-only and has three development source rows. It cannot establish cross-workflow generality, performance on formal evaluation traces, or superiority to F7 on untested workloads. The source-row metadata split reduces known overlap but does not resolve historical rowless outcome provenance. A pass authorizes a separately registered broader study; it does not authorize it automatically.
