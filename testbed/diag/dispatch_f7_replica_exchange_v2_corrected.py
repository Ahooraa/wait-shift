"""Distribute the corrected F7 exchange study across available laptops."""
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
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_RUNNER",
                       str(ROOT / "testbed/diag/f7_replica_action_exchange_v2_corrected.py"))
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_RUNNER_SCRIPT",
                       "testbed/diag/f7_replica_action_exchange_v2_corrected.py")
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_DISTRIBUTION", "distribution.json")

from testbed.diag import dispatch_f7_replica_exchange_v2 as dispatcher


if __name__ == "__main__":
    dispatcher.main()
