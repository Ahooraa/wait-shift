"""Distribute preregistered placement-outcome cells and assemble the dataset."""
import argparse
from concurrent.futures import ThreadPoolExecutor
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

import numpy as np
import scipy
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import fleet
from testbed.diag.host1_outcome_labels import APPS, SEEDS, LEVELS, INPUT_FIELDS
from testbed.diag.host1_joint_retention import check_layout

SNAPSHOT = Path("/tmp/dfps-outcome-labels-v2/source")
OUT = ROOT / "results/host-network/outcome-labels"
REMOTE_OUT = "/tmp/dfps-outcome-labels-v2/source/results/host-network/outcome-labels"
SLOTS = {"hub": 4, "edge-2": 2, "edge-3": 1, "edge-4": 2}
SSH_OPTIONS = fleet.SSH_OPTS + ["-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3"]
LOCK = threading.Lock()
STOP = threading.Event()


def job_id(job):
    app, seed, level = job
    return f"{app}.s{seed}.{level}"


def verify_cell(data, job):
    app, seed, level = job
    if (data["provenance"]["app"], data["provenance"]["seed"],
            data["provenance"]["demand"]) != job:
        raise ValueError("Condition provenance mismatch")
    if frozenset(data["observation"]) != INPUT_FIELDS:
        raise ValueError("Input whitelist mismatch")
    observation = data["observation"]
    if set(observation["network"]) != {"hops", "bandwidth_mb_s", "propagation_s"}:
        raise ValueError("Unexpected network input")
    if any(set(w) != {"functions", "edges", "input_mb", "rate"} for w in observation["workflows"]):
        raise ValueError("Unexpected workflow input")
    history = np.asarray(observation["arrival_history_4s"])
    if (observation["time"] != 12. or history.shape != (3, len(observation["capacity"]))
            or (history < 0).any() or not np.issubdtype(history.dtype, np.integer)):
        raise ValueError("Unexpected arrival-history input")
    if not np.isclose(history.sum(), 12. * sum(w["rate"] for w in observation["workflows"]), atol=1e-8):
        raise ValueError("Arrival history and past-only rate disagree")
    for node in observation["containers"]:
        for function, state, estimate, pending in node:
            if not 0 <= function < len(observation["functions"]) or state not in (0, 1, 2):
                raise ValueError("Unexpected container token")
            nominal = (observation["functions"][function][0] if state == 2 else
                       observation["functions"][function][1] if state == 1 else 0.)
            if not np.isclose(estimate, nominal, rtol=0, atol=1e-12):
                raise ValueError("Container token reveals a sampled future completion")
    if data["provenance"]["split"] != ("validation" if seed >= 424 else "train"):
        raise ValueError("Split mismatch")
    expected_rows = ({421: 199, 422: 116, 423: 147, 424: 96, 425: 29, 426: 153} if app == "680.excamera"
                     else {421: 199, 422: 116, 423: 107, 424: 96, 425: 29, 426: 153})
    if data["provenance"]["trace_span"] != "dev" or data["provenance"]["trace_row"] != expected_rows[seed]:
        raise ValueError("Unexpected trace or development split")
    ids = [candidate["id"] for candidate in data["candidates"]]
    if ids != list(range(len(ids))) or not ids or len(ids) > 4:
        raise ValueError("Candidate IDs invalid")
    if sorted(row["candidate_id"] for row in data["outcomes"]) != ids:
        raise ValueError("Candidate outcomes incomplete")
    if data["candidates"][0]["layout"] != data["observation"]["target_layout"]:
        raise ValueError("F7 proposal missing from bank")
    current = np.asarray(observation["current_layout"])
    target = np.asarray(observation["target_layout"])
    weights = np.asarray([f[2] for f in observation["functions"]])
    capacity = np.asarray(observation["capacity"])
    for candidate in data["candidates"]:
        check_layout(np.asarray(candidate["layout"]), target, current, weights, capacity)
    if len({r["metrics"]["n_arrived"] for r in data["outcomes"]}) != 1:
        raise ValueError("Candidate measured-arrival counts differ")
    for result in data["outcomes"]:
        m = result["metrics"]
        should_be_usable = (m["n_arrived"] > 0 and m["n_unfinished"] == 0 and
                            m["n_arrived"] == m["n_completed"] and
                            m["avg_makespan"] is not None and m["p99_makespan"] is not None)
        if bool(result["eligible_for_training"]) != should_be_usable:
            raise ValueError("Censoring eligibility mismatch")
        res = result["resources"]
        if not np.isclose(res["state_mb"], res["same_host_mb"] + res["cross_host_mb"], atol=1e-6, rtol=1e-8):
            raise ValueError("Outcome transfer accounting mismatch")
    return data


def run_job(host, lap, job):
    ident = job_id(job)
    final = OUT / "cells" / (ident + ".json")
    if final.exists():
        verify_cell(json.loads(final.read_text()), job)
        return True
    app, seed, level = job
    deadline = time.monotonic() + 2700
    for attempt in (1, 2):
        remaining = int(deadline - time.monotonic())
        if remaining <= 0:
            break
        if host == "hub":
            output = str(OUT / "cells")
            argv = ["/usr/bin/timeout", str(remaining), str(Path.home() / "venv-dfps/bin/python"),
                    "testbed/diag/host1_outcome_labels.py", "--app", app,
                    "--seed", str(seed), "--level", level, "--out", output]
            cwd = SNAPSHOT
        else:
            lock = f"/tmp/dfps-outcome-labels-v2/{ident}.lock"
            argv_remote = ["env", "OPENBLAS_NUM_THREADS=1", "OMP_NUM_THREADS=1",
                           "/usr/bin/timeout", str(remaining), "flock", "-w", str(remaining), lock,
                           "~/venv-dfps/bin/python", "testbed/diag/host1_outcome_labels.py",
                           "--app", app, "--seed", str(seed), "--level", level, "--out", REMOTE_OUT]
            # Preserve shell expansion for the home-relative Python path only.
            command = "cd " + shlex.quote(str(SNAPSHOT)) + " && " + " ".join(
                token if token == "~/venv-dfps/bin/python" else shlex.quote(token) for token in argv_remote)
            address = f"{lap['user']}@{lap['ssh']}"
            argv = ["ssh", *SSH_OPTIONS, address, command]
            cwd = None
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1")
        print(f"START {host} {ident} attempt={attempt}", flush=True)
        try:
            proc = subprocess.Popen(argv, cwd=cwd, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, bufsize=1)
            transcript = []
            for line in proc.stdout:
                line = line.rstrip()
                transcript.append(line)
                if " candidate " in line or line.startswith("finished "):
                    print(f"{host} {line}", flush=True)
            rc = proc.wait()
        except OSError as exc:
            print(f"ERROR {host} {ident} process error {type(exc).__name__}", flush=True)
            rc, transcript = 1, []
        if rc == 0 and host != "hub":
            temp = final.with_suffix(".download")
            remote = f"{lap['user']}@{lap['ssh']}:{REMOTE_OUT}/{ident}.json"
            try:
                copy = subprocess.run(["scp", "-q", *SSH_OPTIONS, remote, str(temp)],
                                      capture_output=True, timeout=120)
                if copy.returncode:
                    rc = copy.returncode
                else:
                    verify_cell(json.loads(temp.read_text()), job)
                    temp.replace(final)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                rc = 1
        if rc == 0:
            try:
                verify_cell(json.loads(final.read_text()), job)
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                print(f"INTEGRITY {host} {ident} {type(exc).__name__}: {exc}", flush=True)
                STOP.set()
                return False
            print(f"DONE {host} {ident}", flush=True)
            return True
        # Avoid echoing transport errors, which can contain private addresses.
        traceback = any("Traceback (most recent call last)" in line for line in transcript)
        value_error = any("ValueError:" in line for line in transcript)
        if traceback and value_error:
            print(f"INTEGRITY {host} {ident} simulation validation failed", flush=True)
            STOP.set()
            return False
        if rc in (124, 142):
            print(f"TIMEOUT {host} {ident}", flush=True)
            break
        print(f"RETRY {host} {ident} exit={rc}", flush=True)
    print(f"FAILED {host} {ident}", flush=True)
    return False


def worker(host, lap, jobs, failures):
    while not STOP.is_set():
        try:
            job = jobs.get_nowait()
        except Empty:
            return
        try:
            ok = run_job(host, lap, job)
            if not ok:
                with LOCK:
                    failures.append({"host": host, "job": job_id(job)})
        finally:
            jobs.task_done()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assemble():
    cells = OUT / "cells"
    jobs = [(app, seed, level) for app in APPS for seed in SEEDS for level in LEVELS]
    for name in ("inputs", "labels", "provenance"):
        (OUT / name).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SNAPSHOT / "MANIFEST.sha256", OUT / "source-manifest-v2.sha256")
    source_archive = Path("/tmp/dfps-outcome-labels-v2.tar")
    if source_archive.exists():
        shutil.copyfile(source_archive, OUT / "source-snapshot-v2.tar")
    manifest = {
        "schema": 1, "status": "complete", "conditions_expected": len(jobs),
        "input_fields": sorted(INPUT_FIELDS),
        "candidate_input_fields": ["id", "layout"],
        "training_input_rule": "Read only inputs/*.json; provenance and labels contain future information.",
        "splits": {"train_seeds": [421, 422, 423], "validation_seeds": [424, 425, 426],
                   "validation_adaptive": True},
        "trace_rows": {"16_bins": {"421": 199, "422": 116, "423": 107, "424": 96, "425": 29, "426": 153},
                       "18_bins": {"421": 199, "422": 116, "423": 147, "424": 96, "425": 29, "426": 153}},
        "sources": {
            "initial_421_424": {"manifest_sha256": sha(OUT / "source-manifest.sha256"),
                                "snapshot_sha256": sha(OUT / "source-snapshot.tar")},
            "expanded_425_426": {"manifest_sha256": sha(OUT / "source-manifest-v2.sha256"),
                                 "snapshot_sha256": sha(OUT / "source-snapshot-v2.tar") if (OUT / "source-snapshot-v2.tar").exists() else None}},
        "conditions": [], "missing": [], "failure_records": [],
        "network": "HOST-1", "capacity_model": "CAP-W2",
        "runtime_versions": {"python": sys.version.split()[0], "numpy": np.__version__,
                             "scipy": scipy.__version__, "torch": torch.__version__},
        "cross_machine_check": {"condition": "650.vid.s421.low", "machines": ["hub", "edge-2", "edge-3", "edge-4"],
                                "candidates": 4, "result": "all deterministic outcome fields matched"},
        "formal_evaluation": False, "training_performed": False,
    }
    rows = []
    for job in jobs:
        ident = job_id(job)
        path = cells / (ident + ".json")
        if not path.exists():
            manifest["missing"].append(ident)
            continue
        data = verify_cell(json.loads(path.read_text()), job)
        inputs = {"schema": 1, "observation": data["observation"],
                  "candidates": [{"id": c["id"], "layout": c["layout"]} for c in data["candidates"]]}
        outcomes_by_id = {result["candidate_id"]: result for result in data["outcomes"]}
        base = outcomes_by_id[0]
        paired = []
        for candidate in data["candidates"]:
            outcome = outcomes_by_id[candidate["id"]]
            usable_pair = bool(base["eligible_for_training"] and outcome["eligible_for_training"])
            candidate_metrics, base_metrics = outcome["metrics"], base["metrics"]
            candidate_resources, base_resources = outcome["resources"], base["resources"]
            paired.append({
                "candidate_id": candidate["id"], "usable_pair": usable_pair,
                "mean_delta_s": candidate_metrics["avg_makespan"] - base_metrics["avg_makespan"] if usable_pair else None,
                "p50_delta_s": candidate_metrics["p50_makespan"] - base_metrics["p50_makespan"] if usable_pair else None,
                "p99_delta_s": candidate_metrics["p99_makespan"] - base_metrics["p99_makespan"] if usable_pair else None,
                "cross_host_delta_mb": candidate_resources["cross_host_mb"] - base_resources["cross_host_mb"] if usable_pair else None,
                "cross_host_delta_mb_per_arrival": (candidate_resources["cross_host_mb"] - base_resources["cross_host_mb"]) / base_metrics["n_arrived"] if usable_pair else None,
                "relocation_delta_mb": candidate_resources["relocated_mb"] - base_resources["relocated_mb"] if usable_pair else None,
            })
        labels = {"schema": 1, "outcomes": data["outcomes"], "paired_against_f7": paired}
        provenance = {"schema": 1, **data["provenance"], "arrival_hash": data["arrival_hash"],
                      "decision_hash": data["decision_hash"], "candidate_sources": data["candidates"],
                      "solver": data["solver"]}
        files = {}
        for directory, content in (("inputs", inputs), ("labels", labels), ("provenance", provenance)):
            destination = OUT / directory / (ident + ".json")
            temp = destination.with_suffix(".tmp")
            temp.write_text(json.dumps(content, allow_nan=False))
            temp.replace(destination)
            files[directory] = {"path": str(destination.relative_to(OUT)), "sha256": sha(destination)}
        usable = sum(result["eligible_for_training"] for result in data["outcomes"])
        manifest["conditions"].append({"id": ident, "split": data["provenance"]["split"],
                                        "app": job[0], "seed": job[1], "level": job[2],
                                        "source_version": "initial_421_424" if job[1] <= 424 else "expanded_425_426",
                                        "rho_effective": data["provenance"]["rho_effective"],
                                        "rho_peak": data["provenance"]["rho_peak"],
                                        "peak_tasks_per_s": data["provenance"]["peak_tasks_per_s"],
                                        "candidates": len(data["candidates"]),
                                        "usable_outcomes": usable, "files": files})
        outcomes = outcomes_by_id
        for candidate in data["candidates"]:
            outcome = outcomes[candidate["id"]]
            m, res = outcome["metrics"], outcome["resources"]
            rows.append({"condition": ident, "split": data["provenance"]["split"], "app": job[0],
                         "seed": job[1], "level": job[2], "candidate_id": candidate["id"],
                         "sources": ",".join(candidate["sources"]), "complete": outcome["eligible_for_training"],
                         "arrived": m["n_arrived"], "completed": m["n_completed"],
                         "unfinished": m["n_unfinished"], "mean_s": m["avg_makespan"],
                         "p50_s": m["p50_makespan"], "p99_s": m["p99_makespan"],
                         "cross_host_mb": res["cross_host_mb"],
                         "cross_host_mb_per_arrival": res["cross_host_mb"] / m["n_arrived"] if m["n_arrived"] else None,
                         "f7_cross_host_mb": base["resources"]["cross_host_mb"],
                         "f7_mean_s": base["metrics"]["avg_makespan"],
                         "f7_p99_s": base["metrics"]["p99_makespan"],
                         "paired_eligible": bool(outcome["eligible_for_training"] and base["eligible_for_training"])})
    if manifest["missing"]:
        manifest["status"] = "incomplete"
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False))
    (OUT / "outcome-summary.json").write_text(json.dumps(rows, indent=2, allow_nan=False))
    report = ["# Development placement-outcome dataset", "",
              f"Status **{manifest['status']}**. {len(manifest['conditions'])}/{len(jobs)} conditions, "
              f"{len(rows)} candidate outcomes, {sum(x['complete'] for x in rows)} complete outcomes.", "",
              "Training inputs are exclusively in inputs/. Labels and future-derived provenance are separate. "
              "Training seeds are 421–423; validation seeds are 424–426. The validation set was expanded after observing imbalance on seed 424, so it is adaptive and exploratory. These are development traces and do not constitute formal evaluation.", "",
              "| Workflow | Demand | Conditions | Outcomes | Complete | Mean offered load range | Peak tasks/s range |",
              "|---|---|---:|---:|---:|---|---|"]
    for app in APPS:
        for level in LEVELS:
            subset = [x for x in rows if x["app"] == app and x["level"] == level]
            conditions = [x for x in manifest["conditions"] if x["app"] == app and x["level"] == level]
            load = [x["rho_effective"] for x in conditions]
            peak = [x["peak_tasks_per_s"] for x in conditions]
            load_range = f"{min(load):.3f}–{max(load):.3f}" if load else "—"
            peak_range = f"{min(peak):.1f}–{max(peak):.1f}" if peak else "—"
            report.append(f"| {app} | {level} | {len(conditions)}/{len(SEEDS)} | {len(subset)} | {sum(x['complete'] for x in subset)} | {load_range} | {peak_range} |")
    report += ["", "## Candidate outcome balance", "",
               "Counts exclude F7 itself and include only complete candidate/F7 pairs. "
               "Candidates from the same condition share a trace and are not independent observations.", "",
               "| Split | Alternative layouts | Cross-host lower / tied / higher | P99 lower / tied / higher |",
               "|---|---:|---|---|"]
    for split in ("train", "validation"):
        subset = [x for x in rows if x["split"] == split and x["candidate_id"] != 0 and x["paired_eligible"]]
        def counts(key, base_key, tolerance):
            differences = [x[key] - x[base_key] for x in subset]
            return (sum(x < -tolerance for x in differences),
                    sum(abs(x) <= tolerance for x in differences),
                    sum(x > tolerance for x in differences))
        cross = counts("cross_host_mb", "f7_cross_host_mb", 1e-6)
        tail = counts("p99_s", "f7_p99_s", 1e-9)
        report.append(f"| {split} | {len(subset)} | {cross[0]} / {cross[1]} / {cross[2]} | {tail[0]} / {tail[1]} / {tail[2]} |")
    report += ["", "| Split | Workflow | Alternatives with lower cross-host MB | Total alternatives |",
               "|---|---|---:|---:|"]
    for split in ("train", "validation"):
        for app in APPS:
            subset = [x for x in rows if x["split"] == split and x["app"] == app
                      and x["candidate_id"] != 0 and x["paired_eligible"]]
            savings = sum(x["cross_host_mb"] < x["f7_cross_host_mb"] - 1e-6 for x in subset)
            report.append(f"| {split} | {app} | {savings} | {len(subset)} |")
    report += ["", "## Using the files", "",
               "Each condition has the same filename in inputs/, labels/ and provenance/. "
               "Read observation and candidate layouts exclusively from inputs/, and join labels by candidate_id. "
               "Candidate 0 is F7's proposal. paired_against_f7 contains full-run differences and a usable_pair mask; "
               "outcomes preserves absolute metrics and incomplete-run flags. Use manifest.json for the group split and checksums. "
               "Do not feed provenance, future offered-load summaries or outcomes into the model input. "
               "Keep all candidates, workloads and load levels from one trace row in the same split."]
    report += ["", "The label describes a full measurement-window rollout after selecting a candidate "
               "at the first placement decision, with subsequent F7 decisions on that candidate's own state. "
               "It is conditional on the F7 router, mover, later controller and HOST-1 model.",
               "", "Decision inputs replace sampled future busy/cold completion times with nominal estimates. "
               "The graph and set transformers were not trained for this collection. "
               "Initial idle containers, modeled network rates and development traces retain the testbed-model assumptions.",
               "", "The recorded observation includes arrival_history_4s. The existing hsp_imitation.features adapter "
               "does not consume that field or the candidate layouts, so a candidate-scoring adapter is needed before training. "
               "Cross-host MB is recorded for transfers scheduled during the measurement window, rather than exact per-request attribution. "
               "Controller wall times are influenced by parallel execution and machine speed.",
               "", f"Missing conditions: {', '.join(manifest['missing']) if manifest['missing'] else 'none'}."]
    (OUT / "report.md").write_text("\n".join(report) + "\n")
    print("\n".join(report), flush=True)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assemble-only", action="store_true")
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "cells").mkdir(exist_ok=True)
    if args.assemble_only:
        assemble()
        return
    laps = {lap["name"]: lap for lap in fleet.load_cluster()}
    jobs = Queue()
    # Shorter Video/ExCamera jobs first, then MapReduce and ML.
    for app in ("650.vid", "680.excamera", "660.map-reduce", "690.ml"):
        for seed in SEEDS:
            for level in LEVELS:
                jobs.put((app, seed, level))
    failures = []
    slot_list = [(host, laps.get(host)) for host, count in SLOTS.items() for _ in range(count)]
    with ThreadPoolExecutor(max_workers=len(slot_list)) as pool:
        futures = [pool.submit(worker, host, lap, jobs, failures) for host, lap in slot_list]
        for future in futures:
            future.result()
    manifest = assemble()
    manifest["failure_records"] = failures
    if failures or STOP.is_set() or manifest["missing"]:
        manifest["status"] = "incomplete"
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2, allow_nan=False))
    print(f"CAMPAIGN {manifest['status']} failures={len(failures)} remaining={len(manifest['missing'])}", flush=True)
    if manifest["status"] != "complete":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
