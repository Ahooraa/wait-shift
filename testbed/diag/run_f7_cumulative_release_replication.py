"""Run the frozen six-cell fresh ML/MapReduce cumulative-release replication."""

import json
import os
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "results/host-network/f7-cumulative-release-v1/cells"
MANIFEST = ROOT / "results/host-network/f7-cumulative-release-v1/trace-reservation.json"
RUNNER = ROOT / "testbed/diag/f7_cumulative_release.py"
APP_SEEDS = [(app, int(seed)) for app in ("690.ml", "660.map-reduce")
             for seed in (5000, 5001, 5002)]


def run(job):
    app, seed = job
    result_path = OUT / f"{app}.s{seed}.json"
    cmd = [sys.executable, str(RUNNER), "--app", app, "--seed", str(seed),
           "--reservation", str(MANIFEST), "--out", str(result_path)]
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    p = subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=True, timeout=7200)
    (OUT / f"{app}.s{seed}.log").write_text(p.stdout + p.stderr)
    if p.returncode:
        raise RuntimeError(f"{app} s{seed} failed ({p.returncode}): {p.stderr[-1000:]}")
    row = json.loads(result_path.read_text())
    return app, seed, row["saving_fraction"], row["p99_ratio"], row["joint_pass"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if any(OUT.iterdir()):
        raise RuntimeError(f"output directory is not empty: {OUT}")
    pending = iter(APP_SEEDS)
    with ThreadPoolExecutor(max_workers=2) as pool:
        active = {}
        for _ in range(2):
            job = next(pending, None)
            if job:
                active[pool.submit(run, job)] = job
        while active:
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in done:
                job = active.pop(future)
                try:
                    print("DONE", *future.result(), flush=True)
                except Exception as exc:
                    print("FAILED", job, str(exc), flush=True)
                    for f in active:
                        f.cancel()
                    raise
                nxt = next(pending, None)
                if nxt:
                    active[pool.submit(run, nxt)] = nxt
    print("ALL_DONE", flush=True)


if __name__ == "__main__":
    main()
