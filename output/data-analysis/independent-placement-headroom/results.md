# Count-matched independent placement headroom results

**Registered decision: STOP this tested candidate family before transformer
training.** The extra-choice gate was met on 0/6 MapReduce rows, 1/6 Video
rows, 0/6 ML rows and 1/6 ExCamera rows. The frozen requirement was two
distinct source rows in the same workload, spanning two demand strata.
No workload passed. These are development results on consumed Azure source
rows, with one first re-layout changed per replay.

The protocol was frozen before the new branches ran. Its outcome-blind
preflight checked 24 feasible, count-matched states. All 144 replay cells
finished. Each F7 branch reproduced the archived event hash, P99 and
completion count. Every branch matched its state's arrival, completed-request
and keyed service-draw hashes, applied the intended layout and count vector,
and completed the same workflow cohort. The experiment used 4,723.9 CPU
seconds and 1,248.3 wall seconds on four local workers.

| Workload | Best of five independent picks ≥2% faster than F7 | Extra pick ≥2% faster than both F7 and simple | Simple allocator's geometric P99 change vs F7 | Largest single-arm harm vs F7 |
|---|---:|---:|---:|---:|
| MapReduce | 3/6 | 0/6 | −2.81% | +76.0% |
| Video | 2/6 | 1/6 | −0.40% | +2.10% |
| ML | 1/6 | 0/6 | −2.26% | +1.03% |
| ExCamera | 1/6 | 1/6 | −1.23% | +2.67% |

The "best" columns use the lowest observed P99 among the fixed choices
at each state. They measure hindsight opportunity. They are not an online
selector result. The simple allocator's geometric change is across six
rows, so an aggregate improvement can coexist with individual harms.

## Per-row P99

All P99 values are seconds from workflow arrival to completion. The
additional choice is the best observed among anchor, locality, pressure
and balanced picks with a layout different from the simple allocator's
pick. A negative margin means that choice improved on the simple rule.

| Workload | Seed | Demand | F7 | Simple | Best additional choice | Change vs simple | Beats both by ≥2% |
|---|---:|---|---:|---:|---|---:|---|
| MapReduce | 12104 | low | 1.174 | 1.178 | anchor 1.174 | −0.34% | no |
| MapReduce | 12111 | low | 1.178 | 1.235 | anchor 1.203 | −2.61% | no |
| MapReduce | 12108 | medium | 1.257 | 1.222 | anchor 1.218 | −0.29% | no |
| MapReduce | 12112 | medium | 1.199 | 1.183 | locality 1.182 | −0.09% | no |
| MapReduce | 12110 | high | 2.592 | 2.349 | locality 2.447 | +4.19% | no |
| MapReduce | 12114 | high | 1.276 | 1.176 | balanced 2.239 | +90.48% | no |
| Video | 12104 | low | 26.525 | 26.577 | locality 26.541 | −0.13% | no |
| Video | 12111 | low | 26.599 | 26.612 | anchor 26.574 | −0.14% | no |
| Video | 12108 | medium | 31.976 | 32.281 | anchor 31.854 | −1.32% | no |
| Video | 12112 | medium | 31.709 | 31.313 | pressure 30.566 | −2.38% | yes |
| Video | 12110 | high | 73.522 | 72.204 | anchor 71.892 | −0.43% | no |
| Video | 12114 | high | 47.585 | 47.324 | locality 47.561 | +0.50% | no |
| ML | 12104 | low | 0.767 | 0.767 | locality 0.767 | +0.00% | no |
| ML | 12111 | low | 0.764 | 0.764 | pressure 0.763 | −0.06% | no |
| ML | 12108 | medium | 0.767 | 0.767 | balanced 0.767 | +0.02% | no |
| ML | 12112 | medium | 0.779 | 0.783 | balanced 0.780 | −0.39% | no |
| ML | 12110 | high | 6.089 | 5.245 | locality 5.245 | +0.00% | no |
| ML | 12114 | high | 0.767 | 0.771 | balanced 0.772 | +0.05% | no |
| ExCamera | 12104 | low | 80.623 | 79.557 | locality 79.557 | +0.00% | no |
| ExCamera | 12111 | low | 80.305 | 81.194 | balanced 80.175 | −1.25% | no |
| ExCamera | 12108 | medium | 96.806 | 89.987 | pressure 87.032 | −3.28% | yes |
| ExCamera | 12112 | medium | 116.360 | 118.154 | pressure 116.781 | −1.16% | no |
| ExCamera | 12110 | high | 141.719 | 139.961 | balanced 140.291 | +0.24% | no |
| ExCamera | 12114 | high | 116.068 | 115.903 | pressure 114.694 | −1.04% | no |

## Diagnostic costs of the two qualifying choices

Video 12112's additional pressure choice reduced P99 from 31.709 s under
F7 and 31.313 s under the simple rule to 30.566 s. It increased request
moves from 107 under F7 and 157 under the simple rule to 253. Cross-host
traffic rose from 6.014 and 13.307 to 17.319 MB per completed workflow.
The P99 saving carried a substantial traffic and movement cost.

ExCamera 12108's pressure choice reduced P99 from 96.806 s under F7 and
89.987 s under the simple rule to 87.032 s. Its 232 request moves were
below F7's 243 and above the simple rule's 208. Cross-host traffic was
5.988 MB per completed workflow, below F7's 6.898 and the simple rule's
6.249. This is the cleaner joint improvement, observed on one source row.

MapReduce seed 12114 illustrates the risk of a weakly ranked alternative.
The simple rule achieved 1.176 s compared with F7's 1.276 s, while the
best additional choice was 2.239 s and produced 842 moves compared with
42 under the simple rule. A model trained on this bank would need strong
harm avoidance even if it identified occasional better placements.

## Scope and next decision

The simple rule captured the tested material MapReduce and ML gains.
Additional choices had one material joint win in Video and one in
ExCamera, both at medium demand, without recurrence. The registered gate
stops outcome training on this family. This says nothing about the many
unreplayed layouts in each feasible neighborhood, later re-layouts or a
broader search generator. The experiment used consumed rows and changed
one callback before F7 resumed. It cannot support a claim about a full
independent placement controller or a transformer contribution.

Full paired metrics, moves, traffic and file hashes are in `report.json`
and `freeze.json` in this directory. The run did not open formal evaluation
traces or fit a model.
