"""Run the frozen cumulative-release cells or repeat them with an apply observer."""

import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "output/data-analysis/f7-cumulative-release"
RUNNER = ROOT / "testbed/diag/f7_cumulative_release.py"
JOBS = [(app, seed) for app in ("690.ml", "660.map-reduce", "650.vid", "680.excamera")
        for seed in (1, 2, 3)]


def one(job, output, check_previous):
    app, seed = job
    cmd = [sys.executable, str(RUNNER), "--app", app, "--seed", str(seed),
           "--out", str(output / f"{app}.s{seed}.json")]
    if check_previous:
        cmd += ["--check-previous", str(OUT / f"{app}.s{seed}.json")]
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    p = subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=True, timeout=7200)
    (output / f"{app}.s{seed}.log").write_text(p.stdout + p.stderr)
    if p.returncode:
        raise RuntimeError(f"{app} s{seed} exited {p.returncode}: {p.stderr[-500:]}")
    row = json.loads((output / f"{app}.s{seed}.json").read_text())
    return app, seed, row["saving_fraction"], row["p99_ratio"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instrumented", action="store_true")
    args = ap.parse_args()
    output = OUT / "instrumented" if args.instrumented else OUT
    output.mkdir(parents=True, exist_ok=True)
    jobs = JOBS if args.instrumented else [x for x in JOBS if x != ("650.vid", 1)]
    pending = iter(jobs)
    with ThreadPoolExecutor(max_workers=3) as pool:
        active = {}
        for _ in range(3):
            job = next(pending, None)
            if job is not None:
                active[pool.submit(one, job, output, args.instrumented)] = job
        while active:
            done, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in done:
                job = active.pop(future)
                try:
                    result = future.result()
                except Exception as exc:
                    print("FAILED", job, str(exc), flush=True)
                    for rest in active:
                        rest.cancel()
                    raise
                print("DONE", *result, flush=True)
                job = next(pending, None)
                if job is not None:
                    active[pool.submit(one, job, output, args.instrumented)] = job
    print("ALL_DONE", flush=True)


if __name__ == "__main__":
    main()
