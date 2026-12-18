"""Post-hoc early node and timing splits on consumed seed 2211 only."""
from __future__ import annotations

import argparse
import signal

from testbed.diag import f7_accepted_conversion_groups as groups


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=("early_node1", "early_node7",
                                           "early_pre180", "early_post180"), required=True)
    args = parser.parse_args()
    groups.MODES.update({
        "early_node1": lambda t, k: 60 <= t < 300 and k == 1,
        "early_node7": lambda t, k: 60 <= t < 300 and k == 7,
        "early_pre180": lambda t, k: 60 <= t < 180,
        "early_post180": lambda t, k: 180 <= t < 300,
    })
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError("45-minute node-split limit")))
    signal.alarm(2700)
    try:
        groups.run(2211, args.mode)
    finally:
        signal.alarm(0)


if __name__ == "__main__":
    main()
