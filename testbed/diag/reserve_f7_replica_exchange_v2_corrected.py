"""Metadata-only fresh trace reservation for the corrected F7 exchange run."""
from __future__ import annotations

import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_OUT",
                      str(ROOT / "results/host-network/f7-replica-exchange-v2-corrected"))
os.environ.setdefault("DFPS_F7_REPLICA_EXCHANGE_START_SEED", "2360")

from testbed.diag import reserve_f7_replica_exchange_v2 as reserver


if __name__ == "__main__":
    reserver.reserve()
