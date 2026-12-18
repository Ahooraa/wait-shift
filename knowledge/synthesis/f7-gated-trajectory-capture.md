---
title: "F7 gated-policy trajectory capture"
type: synthesis
created: 2026-12-04
updated: 2026-12-04
status: draft
author: llm
---

# F7 gated-policy trajectory capture

## Question and frozen protocol

On fresh training-only MapReduce traces, can observable local upcoming demand, donor pressure, and time to the next re-layout distinguish intervals in which the existing gated conversion policy is followed by lower full-workflow tail latency? This is a descriptive matched trajectory study, not a causal estimate of an individual conversion or a trained decision rule.

Before outcomes, reserve four fresh trace windows using metadata alone, excluding all prior and held-out identifiers and same-row windows within 60 minutes. Use the existing Azure selector, HOST-1, rounded CAP-W2, 10 nodes, rho 0.5 uncapped, 60 s warm-up, 900 s measured window and 600 s maximum drain. Compare F7 with the frozen node-join bottleneck gate; preserve their router, mover, sizing and scheduled re-layout. A failed or incomplete trace is reported without replacement. Formal evaluation remains closed.

Capture task queue-to-start times, execution and workflow completion by request ID and node, moves, local function counts, conversion timestamps, donor identities, observable queue, incoming and unfinished-upstream work and scheduled re-layout times. Record decision-time signals separately from future outcomes; do not expose future arrivals or actual future service durations as features. Derive time to next scheduled re-layout from controller state. Whole-workflow arrival-to-completion P99 is primary; cross-host MB per completion and donor-stage waits are diagnostics.

Run an uninstrumented matched reference and an instrumented capture for each arm on every trace. Require equal trace row and offset, arrival hash, initial-layout hash, keyed service-draw hash, event hash, completed request IDs and workflow metrics within each arm; compare F7 and gate on matching arrivals, layout and service draws, and require complete equal request cohorts. Freeze source, configuration, reservation and protocol hashes before launch. A parity failure invalidates the affected comparison; never silently replace a trace.

Describe each trace's F7 tail workflows using the F7 99th-percentile threshold, paired by request ID in both arms. Report their arrival times relative to observable past 30-second demand, accepted conversions and re-layouts; list their queue locations and per-function queue-to-start waits, and compare donor-function waits for the full cohort. Report per-trace changes in absolute P99, cross-host MB/completion, moves, conversions and affected workflow counts. Count all accepted conversions and list decision-time feature distributions, separating action states from ordinary states where available. Treat post-decision burst labels and final-tail membership as retrospective outcomes, not prediction inputs. Multiple events within a trace are not independent traces.

Only claim that a signal is useful for ranking after a separately frozen, held-out development scorer comparison with matched action outcomes. This capture can support a hypothesis, but cannot demonstrate causal action value or train a transformer on full-run policy differences. Stop after the four trace pairs; do not tune on these consumed traces.

## Evidence base

[[f7-gated-twelve-trace-analysis]] identifies queue and move differences, but the original result summaries lack the per-request arrival and node histories needed to identify timing and donor effects. [[f7-conversion-replication-replays]] found a weaker fresh replication and warns that action sampling missed accepted decisions.

## What stays open

Whether node-level observable demand and donor pressure predict repeatable full-workflow P99 benefits and whether a graph/set model adds value over a simple scorer.
