---
title: "HOST-1 corrected routing-aware layout comparison"
type: synthesis
created: 2026-12-08
updated: 2026-12-08
status: review
author: llm
---

# Corrected routing-aware layout comparison

## Registration before new outcomes

The v1 generator ranked recent routed traffic backwards. Its saved results on seeds 456–461 are descriptive results of the implemented bank and cannot establish the registered intended candidate-family gate. The audit used saved banks only: the function/host target changed in 23/24 states under correct ranking and the cross-host pair in 18/24. All 420 enumerated single-consumer moves toward the incorrectly selected target violated capacity; 383 violated capacity alone and 37 also exceeded the budget. The two consumer slots enumerated the same moves and differed in ranking only after feasibility. This describes the wrong selected targets and does not prove that correctly targeted moves are infeasible.

Reserve fresh development seeds 462–467 for Video and MapReduce, each medium and high demand; held-out seeds 7–10 remain closed. Reservation scans metadata only, including result filenames and manifest/reservation seed fields, under `results/` and `~/testbed-results/`. As with v1, seeds identify independent generated arrivals and service streams; independent Azure source windows are not established solely by distinct seed numbers and must be reported separately if trace metadata shows overlap.

Use HOST-1, CAP-W2 and F7's first scheduled re-layout. Each captured prefix supplies the same fixed five candidate slots, at most five distinct non-F7 layouts: node overlap, host overlap, producer-preserving consumer move to the function/host pair receiving the most routed MB, a move of the same consumer toward that host with minimum projected queue plus transfer time, and producer–consumer exchange ranked by the greatest cross-host routed MB. Rank descending by MB, break ties lexicographically. Capture only routed handoffs available in the prior 60 s; if the decision occurs at 12 s, the available interval is [0,12] s. Preserve exact F7 target function counts, node weighted capacity and stage coverage, with additions and removals individually no greater than the F7 proposal's counts relative to the pre-decision layout. Empty or duplicate slots are not substituted. Freeze generator and runner checksums before outcome branches.

Run F7 and every feasible candidate as a matched full-run replay with identical arrivals and keyed service draws. Keep F7 routing, mover, lifecycle, sizing and later re-layouts active. Require identical pre-decision event hash, arrival hash, initial layout, complete request-ID cohort and per-task service-draw hash. Verify the first actually applied layout equals the candidate; stop and report any failure. Limit each branch to 45 minutes. Keep outcomes from incomplete states; do not substitute seeds.

Primary objective: cross-physical-host MB per completed workflow. A cell qualifies if an alternative reduces it by at least 10% relative to F7 while full-run arrival-to-completion P99 is at most 1.05 times F7's. Report absolute MB/completion, P99 seconds and change, and the 1.02 guard secondarily. Require qualifying Video alternatives at both demand levels in at least 4 of 6 seed pairs; if this fails, close this tested corrected candidate family. MapReduce is descriptive replication and cannot rescue the Video gate. Stop expanding if fewer than four complete Video seeds remain possible. Report all candidates, slots, failures and frontier counts. Results use realized best choices and do not establish online scorer performance. No transformer training or formal held-out evaluation is authorized in this study.

## Evidence base

[[host1-routing-aware-locality-next-study]] and the saved v1 banks and implementation freeze. The new comparison corrects the reversed sort and uses new development seeds.

## What stays open

Whether the corrected candidate bank yields repeatable traffic savings within the P99 guard and whether any online scorer could identify those candidates.
