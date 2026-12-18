# Independent placement pilot results

All 40 replays completed in 247.5 s elapsed on four workers. Independent arms had identical applied counts and matching arrival, cohort and keyed service-draw hashes. Native parity was checked on one row per workload. The independent count vector differed from native F7 for all nine non-MapReduce cases, so those comparisons mix sizing and placement changes. All three selectors had at most one ≥2% win per workload. The recurrence gate did not pass. ExCamera had one ≥2% harm for both Graph–Set and the analytical selector. No outcome training was started.

Geometric mean paired P99 changes relative to native F7, with negative values indicating improvement

| Workload | Anchor | Graph–Set | Analytical |
|---|---:|---:|---:|
| MapReduce | −0.42% | −0.85% | −1.78% |
| Video | −1.44% | −1.54% | −1.52% |
| ML | −2.51% | −2.59% | −2.64% |
| ExCamera | +0.20% | −0.32% | +0.61% |

The pilot evaluates one changed callback and then native F7 continuation. It does not evaluate an always-on independent controller. Graph–Set used the existing MapReduce-only ensemble. Only three previously consumed source rows were tested. The best layout across the complete neighborhood was not replayed, so this gate measures the tested selectors and anchor, leaving unselected layouts unassessed. The comparison cannot isolate placement from sizing where counts differ. The analytical selector was competitive throughout. Hold training under the registered gate.
