"""Distribute and audit the frozen joint-candidate pilot."""
import hashlib
import json
import os
from pathlib import Path
from queue import Empty, Queue
import shlex
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import fleet
from testbed.diag.host1_joint_candidate_pilot import APPS, SEEDS, LEVELS, OUT, BASE, BANKS, report
from testbed.diag.host1_joint_retention import check_layout
from testbed.diag.host1_outcome_labels import INPUT_FIELDS

SNAPSHOT = Path("/tmp/dfps-joint-candidate-v1/source")
REMOTE_OUT = "/tmp/dfps-joint-candidate-v1/source/results/host-network/joint-candidate-pilot"
SLOTS = {"hub": 4, "edge-2": 2, "edge-3": 1, "edge-4": 2}
SSH_OPTIONS = fleet.SSH_OPTS + ["-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3"]
STOP, LOCK = threading.Event(), threading.Lock()


def ident(job):
    return f"{job[0]}.s{job[1]}.{job[2]}"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(data, job):
    key = ident(job)
    original = json.loads((BASE / (key + ".json")).read_text())
    frozen = json.loads((BANKS / (key + ".json")).read_text())
    if (data["condition"] != key or data["observation"] != original["observation"]
            or frozenset(data["observation"]) != INPUT_FIELDS
            or data["arrival_hash"] != original["arrival_hash"]
            or data["decision_hash"] != original["decision_hash"]
            or data["candidates"] != frozen["candidates"]
            or data["attempts"] != frozen["attempts"]):
        raise ValueError("Candidate bank or observation mismatch")
    baseline = next(row for row in original["outcomes"] if row["candidate_id"] == 0)
    if data["f7_outcome"] != baseline:
        raise ValueError("F7 baseline mismatch")
    expected = [x["id"] for x in data["candidates"]]
    if sorted(x["candidate_id"] for x in data["outcomes"]) != expected:
        raise ValueError("Candidate outcomes incomplete")
    obs = data["observation"]
    current, target = np.asarray(obs["current_layout"]), np.asarray(obs["target_layout"])
    weights, capacity = np.asarray([f[2] for f in obs["functions"]]), np.asarray(obs["capacity"])
    for candidate in data["candidates"]:
        check_layout(np.asarray(candidate["layout"]), target, current, weights, capacity)
    for outcome in data["outcomes"]:
        metrics, resources = outcome["metrics"], outcome["resources"]
        if metrics["n_arrived"] != baseline["metrics"]["n_arrived"]:
            raise ValueError("Paired arrival count mismatch")
        if not np.isclose(resources["state_mb"], resources["same_host_mb"] + resources["cross_host_mb"],
                          atol=1e-6, rtol=1e-8):
            raise ValueError("Transfer accounting mismatch")
        usable = (metrics["n_arrived"] > 0 and metrics["n_unfinished"] == 0
                  and metrics["n_arrived"] == metrics["n_completed"]
                  and metrics["avg_makespan"] is not None and metrics["p99_makespan"] is not None)
        if outcome["eligible_for_training"] != usable:
            raise ValueError("Completion mask mismatch")
    return data


def job_run(host, lap, job):
    key = ident(job)
    destination = OUT / (key + ".json")
    if destination.exists():
        verify(json.loads(destination.read_text()), job)
        return True
    app, seed, level = job
    deadline = time.monotonic() + 2700
    for attempt in (1, 2):
        remaining = int(deadline - time.monotonic())
        if remaining <= 0:
            break
        if host == "hub":
            argv = ["/usr/bin/timeout", str(remaining), str(Path.home() / "venv-dfps/bin/python"),
                    "testbed/diag/host1_joint_candidate_pilot.py", "--app", app,
                    "--seed", str(seed), "--level", level, "--out", str(OUT)]
            cwd = SNAPSHOT
        else:
            lock = f"/tmp/dfps-joint-candidate-v1/{key}.lock"
            tokens = ["env", "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1",
                      "/usr/bin/timeout", str(remaining), "flock", "-w", str(remaining), lock,
                      "~/venv-dfps/bin/python", "testbed/diag/host1_joint_candidate_pilot.py",
                      "--app", app, "--seed", str(seed), "--level", level, "--out", REMOTE_OUT]
            command = "cd " + shlex.quote(str(SNAPSHOT)) + " && " + " ".join(
                token if token == "~/venv-dfps/bin/python" else shlex.quote(token) for token in tokens)
            address = f"{lap['user']}@{lap['ssh']}"
            argv, cwd = ["ssh", *SSH_OPTIONS, address, command], None
        print(f"START {host} {key} attempt={attempt}", flush=True)
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        transcript = []
        try:
            proc = subprocess.Popen(argv, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, bufsize=1)
            for line in proc.stdout:
                line = line.rstrip()
                transcript.append(line)
                if " candidate " in line:
                    print(f"{host} {line}", flush=True)
            rc = proc.wait()
        except OSError as exc:
            print(f"ERROR {host} {key}: {type(exc).__name__}", flush=True)
            rc = 1
        if rc == 0 and host != "hub":
            temp = OUT / (key + ".download")
            remote = f"{lap['user']}@{lap['ssh']}:{REMOTE_OUT}/{key}.json"
            try:
                p = subprocess.run(["scp", "-q", *SSH_OPTIONS, remote, str(temp)],
                                   capture_output=True, timeout=120)
                if p.returncode:
                    rc = p.returncode
                else:
                    verify(json.loads(temp.read_text()), job)
                    temp.replace(destination)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                rc = 1
        if rc == 0:
            try:
                verify(json.loads(destination.read_text()), job)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                print(f"INTEGRITY {host} {key}: {type(exc).__name__}: {exc}", flush=True)
                STOP.set()
                return False
            print(f"DONE {host} {key}", flush=True)
            return True
        if any("Traceback (most recent call last)" in x for x in transcript) and any("ValueError:" in x for x in transcript):
            print(f"INTEGRITY {host} {key}: simulation validation failed", flush=True)
            STOP.set()
            return False
        if rc in (124, 142):
            print(f"TIMEOUT {host} {key}", flush=True)
            break
        print(f"RETRY {host} {key} exit={rc}", flush=True)
    if host != "hub":
        partial = f"{lap['user']}@{lap['ssh']}:{REMOTE_OUT}/{key}.part.json"
        try:
            subprocess.run(["scp", "-q", *SSH_OPTIONS, partial, str(OUT / f"{key}.partial-{host}.json")],
                           capture_output=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired):
            pass
    print(f"FAILED {host} {key}", flush=True)
    return False


def worker(host, lap, jobs, failures):
    while not STOP.is_set():
        try:
            job = jobs.get_nowait()
        except Empty:
            return
        try:
            if not job_run(host, lap, job):
                with LOCK:
                    failures.append({"host": host, "condition": ident(job)})
        finally:
            jobs.task_done()


def assemble(failures):
    for name in ("inputs", "labels", "provenance"):
        (OUT / name).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SNAPSHOT / "MANIFEST.sha256", OUT / "source-manifest.sha256")
    shutil.copyfile("/tmp/dfps-joint-candidate-v1.tar", OUT / "source-snapshot.tar")
    conditions = []
    missing = []
    for app in APPS:
        for seed in SEEDS:
            for level in LEVELS:
                job = (app, seed, level)
                key = ident(job)
                path = OUT / (key + ".json")
                if not path.exists():
                    missing.append(key)
                    continue
                data = verify(json.loads(path.read_text()), job)
                input_data = {"schema": 1, "observation": data["observation"],
                              "candidates": [{"id": 0, "layout": data["observation"]["target_layout"]}]
                                            + [{"id": c["id"], "layout": c["layout"]} for c in data["candidates"]]}
                baseline = data["f7_outcome"]
                pairs = []
                for outcome in data["outcomes"]:
                    usable = bool(baseline["eligible_for_training"] and outcome["eligible_for_training"])
                    m, b = outcome["metrics"], baseline["metrics"]
                    res, br = outcome["resources"], baseline["resources"]
                    pairs.append({"candidate_id": outcome["candidate_id"], "usable_pair": usable,
                                  "mean_delta_s": m["avg_makespan"] - b["avg_makespan"] if usable else None,
                                  "p50_delta_s": m["p50_makespan"] - b["p50_makespan"] if usable else None,
                                  "p99_delta_s": m["p99_makespan"] - b["p99_makespan"] if usable else None,
                                  "cross_host_delta_mb": res["cross_host_mb"] - br["cross_host_mb"] if usable else None,
                                  "cross_host_delta_mb_per_arrival": (res["cross_host_mb"] - br["cross_host_mb"]) / b["n_arrived"] if usable else None,
                                  "relocation_delta_mb": res["relocated_mb"] - br["relocated_mb"] if usable else None})
                label_data = {"schema": 1, "f7_outcome": baseline,
                              "outcomes": data["outcomes"], "paired_against_f7": pairs}
                provenance = {"schema": 1, **data["provenance"], "arrival_hash": data["arrival_hash"],
                              "decision_hash": data["decision_hash"], "candidate_sources": data["candidates"],
                              "solver_attempts": data["attempts"]}
                files = {}
                for folder, content in (("inputs", input_data), ("labels", label_data), ("provenance", provenance)):
                    dest = OUT / folder / (key + ".json")
                    temp = dest.with_suffix(".tmp")
                    temp.write_text(json.dumps(content, allow_nan=False))
                    temp.replace(dest)
                    files[folder] = {"path": str(dest.relative_to(OUT)), "sha256": sha(dest)}
                conditions.append({"id": key, "app": app, "seed": seed, "demand": level,
                                   "split": "train", "candidates": len(data["candidates"]),
                                   "usable": sum(o["eligible_for_training"] for o in data["outcomes"]),
                                   "files": files})
    complete = not failures and not missing and not STOP.is_set()
    manifest = {"schema": 1, "status": "complete" if complete else "incomplete",
                "expected_conditions": 18, "conditions": conditions, "missing": missing,
                "failures": failures, "input_fields": sorted(INPUT_FIELDS),
                "training_input_rule": "Read only inputs/. Labels and provenance contain future information.",
                "source_manifest_sha256": sha(OUT / "source-manifest.sha256"),
                "source_snapshot_sha256": sha(OUT / "source-snapshot.tar"),
                "original_dataset_manifest_sha256": sha(ROOT / "results/host-network/outcome-labels/manifest.json"),
                "candidate_generator_sha256": sha(ROOT / "testbed/diag/host1_joint_candidates.py"),
                "pilot_reporter_sha256": sha(ROOT / "testbed/diag/host1_joint_candidate_pilot.py"),
                "dispatcher_sha256": sha(Path(__file__)),
                "candidate_scorer_sha256": sha(ROOT / "dfps/hsp.py"),
                "candidate_adapter_sha256": sha(ROOT / "testbed/diag/hsp_imitation.py"),
                "cross_machine_check": "Video seed 421 low, three candidates matched on all four machines",
                "formal_evaluation": False, "training_performed": False}
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False))
    report(OUT)
    print(f"PILOT {manifest['status']}: {len(conditions)}/18 conditions, failures={len(failures)}", flush=True)
    return complete


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    laps = {lap["name"]: lap for lap in fleet.load_cluster()}
    jobs, failures = Queue(), []
    for app in APPS:
        for seed in SEEDS:
            for level in LEVELS:
                jobs.put((app, seed, level))
    slots = [(host, laps.get(host)) for host, count in SLOTS.items() for _ in range(count)]
    with ThreadPoolExecutor(max_workers=len(slots)) as pool:
        futures = [pool.submit(worker, host, lap, jobs, failures) for host, lap in slots]
        for future in futures:
            future.result()
    if not assemble(failures):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
