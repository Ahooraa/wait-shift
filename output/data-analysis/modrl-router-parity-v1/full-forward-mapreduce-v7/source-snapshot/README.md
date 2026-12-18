# MapReduce full-neural parity v7

This snapshot records the exact Graph–Set scorer, D3QN model and parity runner used for the full zero-head MapReduce run on edge-2. The authoritative source checksums for the run, including simulator and input files, are in `../parity-summary.json` under `source_sha256`.

The run used MapReduce seed 1307 and the full neural forward path (`zero_head_fastpath: false`). It completed 313,857 root and late-bind decisions and 34,409 workflows. The Graph–Set and completion-time arms matched every route, the task-keyed draw stream, reported metrics and final event hash. A direct same-state audit checked 50 decisions; the live-feature audit checked 100 observations.

The recorded full scorer wall time was 2,511.589 s (41.9 min), versus 130.954 s for completion-time routing. Mean scorer time was 7.510 ms and P95 was 18.502 ms. The parity run is an implementation check only; it is not evidence that a trained router improves performance.
