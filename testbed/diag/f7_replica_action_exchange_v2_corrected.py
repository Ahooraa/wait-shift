"""Corrected task-to-node capture runner for the F7 exchange study."""
from __future__ import annotations

import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "results/host-network/f7-replica-exchange-v2-corrected"
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_OUT", str(OUT))
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_PROTOCOL",
                       str(ROOT / "knowledge/synthesis/f7-replica-exchange-study-v2-corrected.md"))
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_RESERVER",
                       str(ROOT / "testbed/diag/reserve_f7_replica_exchange_v2_corrected.py"))
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_RUNNER", str(Path(__file__).resolve()))

from testbed.diag import f7_replica_action_exchange_v2 as runner


if __name__ == "__main__":
    runner.main()
