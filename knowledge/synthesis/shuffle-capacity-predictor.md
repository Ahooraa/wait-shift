---
title: "Incoming shuffle work and capacity prediction"
type: synthesis
created: 2026-12-17
updated: 2026-12-17
status: review
author: llm
---

# Incoming shuffle work and capacity prediction

## Evidence base

[[congestion-branch-trace]] motivated a fixed score on archived MapReduce banks. Exclude the six recent study rows (2, 7, 8, 12, 14 and 15). Evaluate the union of each state's saved candidates and F7 separately within each search family. No new simulation or training was performed.

The score estimates incoming shuffle work at each physical host by assigning upstream map completion rates in proportion to candidate map replicas. It multiplies each edge's rate by mean shuffle execution time. It sums positive excess over shuffle replicas on each host. This assumes local delivery and steady rates. It omits node-level routing, transient arrivals and later re-layouts. Smaller scores are preferred, with ties going to F7. The saved Ridge scores are a descriptive comparator whose training overlap is unverified.

The archive contains 27 distinct states on 16 source rows and 30 family-specific banks. Three states occur in both families, so bank counts are not independent. There were 27 banks with a ≥2% win available. The score selected 3 wins, missed 24, selected 1 catastrophe (≥20% regression), and kept F7 24 times. Ridge selected 9 wins, missed 18 and selected 5 catastrophes. Row-weighted geometric P99 rose 1.44% for the pressure rule and 11.99% for Ridge relative to F7. These are selection results on adaptive, consumed search banks, with limited source provenance.

## What stays open

The fixed predictor does not generalize well enough to justify training Graph–Set. It avoids many Ridge harms by retaining F7, while missing most available wins. The estimated work assumes local delivery and cannot represent later routing changes. Use separate prospective source rows to establish any future selection gain. The comparison with Ridge is descriptive and may include training overlap.

Run `python -m testbed.diag.shuffle_capacity_predictor` to reproduce the tables in `output/data-analysis/shuffle-capacity-predictor/`.
