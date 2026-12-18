"""Stage frozen inputs and distribute complete traces across available machines."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(os.environ.get("DFPS_F7_REPLICA_EXCHANGE_OUT",
                          str(ROOT / "results/host-network/f7-replica-exchange-v2")))
OUT_REL = str(OUT.relative_to(ROOT))
FREEZE = OUT / "freeze.json"
RESERVATION = OUT / "trace-reservation.json"
DISTRIBUTION = OUT / os.environ.get("DFPS_F7_REPLICA_EXCHANGE_DISTRIBUTION", "distribution-v2.json")
RUNNER_SCRIPT = os.environ.get("DFPS_F7_REPLICA_EXCHANGE_RUNNER_SCRIPT",
                               "testbed/diag/f7_replica_action_exchange_v2.py")
sys.path.insert(0, str(ROOT))
from testbed import fleet


def freeze_hash():
    return hashlib.sha256(FREEZE.read_bytes()).hexdigest()


def workdir():
    return Path.home() / f"dfps-f7-replica-exchange-v2-{freeze_hash()[:12]}"


def bundle_members():
    frozen = json.loads(FREEZE.read_text())
    members = set(frozen["sources_sha256"])
    members.update((str(FREEZE.relative_to(ROOT)), str(RESERVATION.relative_to(ROOT))))
    # Keep a separate runnable tree; these imports are code dependencies, not machine config.
    for folder in (ROOT / "dfps", ROOT / "testbed"):
        for path in folder.rglob("*.py"):
            if path.name != "cluster.json":
                members.add(str(path.relative_to(ROOT)))
    members.update(("testbed/sebs_profiles.json", "config/assumptions.yaml",
                    "testbed/network_profiles/host1-lan-120.json",
                    "data/traces_cache/F1_dev_top200_devsel.npy",
                    "output/data-analysis/frozen2.py"))
    missing = [item for item in members if not (ROOT / item).is_file()]
    if missing:
        raise FileNotFoundError("bundle input missing: " + ", ".join(sorted(missing)))
    return sorted(members)


def make_bundle(path):
    with tarfile.open(path, "w:gz") as archive:
        for relative in bundle_members():
            archive.add(ROOT / relative, arcname=relative, recursive=False)


def remote_workdir():
    return f"dfps-f7-replica-exchange-v2-{freeze_hash()[:12]}"


def run_local(command, timeout=60):
    return fleet.sh({"name": "hub", "local": True}, command, timeout=timeout)


def remote(lap, command, timeout=60):
    return fleet.sh(lap, command, timeout=timeout)


def reachable_machines():
    found = []
    for lap in fleet.load_cluster():
        rc, output, _ = remote(lap, "hostname", timeout=12)
        if rc != 0 or not output.strip():
            print(f"unreachable: {lap['name']}")
            continue
        actual = output.strip().splitlines()[0].split()[0]
        if actual != lap["name"]:
            print(f"host-name mismatch: configured {lap['name']}, reached {actual}")
            continue
        check = "~/venv-dfps/bin/python -c 'import numpy, scipy, numba; print(\"ready\")'"
        rc, _, _ = remote(lap, check, timeout=30)
        if rc:
            print(f"missing simulator environment: {lap['name']}")
            continue
        found.append(lap)
    return found


def stage_machine(lap, bundle):
    digest = freeze_hash()[:12]
    if lap.get("local"):
        target = workdir()
        target.mkdir(parents=True, exist_ok=True)
        with tarfile.open(bundle, "r:gz") as archive:
            archive.extractall(target, filter="data")
        cmd = (f"cd {shlex.quote(str(target))} && "
               f"~/venv-dfps/bin/python {shlex.quote(RUNNER_SCRIPT)} verify >/dev/null && "
               "~/venv-dfps/bin/python -c 'import numpy, scipy, numba' ")
        rc, _, _ = run_local(cmd, timeout=60)
        return rc == 0

    target_file = f"/tmp/f7-replica-exchange-v2-{digest}.tar.gz"
    remote_target = f"{lap['user']}@{lap['ssh']}:{target_file}"
    copy = subprocess.run(["scp", "-q", *fleet.SSH_OPTS, str(bundle), remote_target],
                          capture_output=True, text=True, timeout=180)
    if copy.returncode:
        print(f"copy failed: {lap['name']}")
        return False
    cmd = (f"set -e; WORK=\"$HOME/dfps-f7-replica-exchange-v2-{digest}\"; "
           "mkdir -p \"$WORK\"; "
           f"tar -xzf {shlex.quote(target_file)} -C \"$WORK\"; "
           "cd \"$WORK\"; "
           f"~/venv-dfps/bin/python {shlex.quote(RUNNER_SCRIPT)} verify >/dev/null; "
           "~/venv-dfps/bin/python -c 'import numpy, scipy, numba'")
    rc, _, _ = remote(lap, cmd, timeout=120)
    if rc:
        print(f"verification failed: {lap['name']}")
        return False
    return True


def trace_rows():
    value = json.loads(RESERVATION.read_text())
    rows = value["training"]
    if len(rows) != 12 or any(seed in {7, 8, 9, 10} for seed in (int(x["seed"]) for x in rows)):
        raise RuntimeError("unexpected trace reservation")
    if len({int(x["seed"]) for x in rows}) != 12:
        raise RuntimeError("duplicate reserved seeds")
    return rows


def launch_worker(lap, rows):
    if lap.get("local"):
        work_assignment = f"WORK={shlex.quote(str(workdir()))}"
    else:
        work_assignment = f'WORK="$HOME/{remote_workdir()}"'
    seeds = " ".join(str(int(row["seed"])) for row in rows)
    cells_dir = f"{OUT_REL}/cells"
    worker = (
        "set -euo pipefail\n" + work_assignment + "\ncd \"$WORK\"\n" +
        f"mkdir -p {shlex.quote(cells_dir)}\n" +
        f"for seed in {seeds}; do ~/venv-dfps/bin/python {shlex.quote(RUNNER_SCRIPT)} run-seed --seed \"$seed\" >> {shlex.quote(cells_dir)}/worker.log 2>&1; done\n" +
        f"touch {shlex.quote(cells_dir)}/worker-{lap['name']}.done\n")
    log = f"/tmp/f7-replica-exchange-v2-{lap['name']}.log"
    launch_cmd = (f"nohup setsid bash -c {shlex.quote(worker)} "
                  f">{shlex.quote(log)} 2>&1 </dev/null & echo $!")
    rc, output, error = remote(lap, launch_cmd, timeout=20)
    if rc:
        print(f"launch failed: {lap['name']} {error.strip()[:120]}")
        return False
    cells = ", ".join(f"{row['app']} s{row['seed']}" for row in rows)
    print(f"started {lap['name']}: {cells}")
    return True


def launch():
    from testbed.diag.f7_replica_action_exchange_v2 import verify
    verify()
    rows = trace_rows()
    machines = reachable_machines()
    if len(machines) < 2:
        raise RuntimeError("fewer than two correctly identified simulator machines are reachable; no jobs launched")
    with tempfile.TemporaryDirectory(prefix="replica-exchange-v2-") as temp:
        bundle = Path(temp) / "inputs.tar.gz"
        make_bundle(bundle)
        staged = [lap for lap in machines if stage_machine(lap, bundle)]
    if not staged:
        raise RuntimeError("no machine passed frozen-input verification")
    assignments = {lap["name"]: [] for lap in staged}
    # Whole traces only; round robin by workflow so every machine gets a workload mix.
    for index, row in enumerate(rows):
        assignments[staged[index % len(staged)]["name"]].append(row)
    plan = {"study": "f7-replica-exchange-v2", "freeze_sha256": freeze_hash(),
            "training_only": True, "machines": {}}
    lookup = {lap["name"]: lap for lap in staged}
    for name, assigned in assignments.items():
        if not assigned:
            continue
        plan["machines"][name] = {
            "workdir": str(workdir()) if lookup[name].get("local") else remote_workdir(),
            "local": bool(lookup[name].get("local")),
            "traces": [{"app": row["app"], "seed": int(row["seed"])} for row in assigned]}
    OUT.mkdir(parents=True, exist_ok=True)
    plan_path = DISTRIBUTION
    if plan_path.exists():
        raise FileExistsError(plan_path)
    plan_path.write_text(json.dumps(plan, indent=2) + "\n")
    launched = []
    for name, assigned in assignments.items():
        if assigned and launch_worker(lookup[name], assigned):
            launched.append(name)
    if len(launched) != sum(bool(x) for x in assignments.values()):
        raise RuntimeError(f"only started {len(launched)} of {sum(bool(x) for x in assignments.values())} workers")
    print(json.dumps({"machines": {k: [f"{r['app']} s{r['seed']}" for r in v]
                                  for k, v in assignments.items() if v},
                      "freeze_sha256": freeze_hash()}, indent=2))


def status():
    plan = json.loads(DISTRIBUTION.read_text())
    report = []
    for name, machine in plan["machines"].items():
        lap = next(x for x in fleet.load_cluster() if x["name"] == name)
        wd = machine["workdir"]
        for trace in machine["traces"]:
            filename = f"{trace['app']}.s{trace['seed']}.status.json"
            if machine["local"]:
                status_path = Path(wd) / OUT_REL / "cells" / filename
                command = f"cat {shlex.quote(str(status_path))} 2>/dev/null || echo '{{\"state\":\"pending\"}}'"
            else:
                command = (f'WORK="$HOME/{wd}"; '
                           f'cat "$WORK/{OUT_REL}/cells/{filename}" '
                           "2>/dev/null || echo '{\"state\":\"pending\"}'")
            rc, output, _ = remote(lap, command, timeout=20)
            try:
                state = json.loads(output.strip()) if rc == 0 else {"state": "unreachable"}
            except json.JSONDecodeError:
                state = {"state": "status_error"}
            report.append({"machine": name, **trace, **state})
    print(json.dumps(report, indent=2))


def collect():
    plan = json.loads(DISTRIBUTION.read_text())
    local_results = OUT / "cells"
    for name, machine in plan["machines"].items():
        if machine["local"]:
            wd = Path(machine["workdir"])
            src = wd / OUT_REL / "cells"
            local_results.mkdir(parents=True, exist_ok=True)
            if src.exists():
                for item in src.iterdir():
                    if item.is_file():
                        shutil.copy2(item, local_results / item.name)
            continue
        lap = next(x for x in fleet.load_cluster() if x["name"] == name)
        patterns = [f"{r['app']}.s{r['seed']}.*" for r in machine["traces"]]
        tests = " -o ".join(f"-name {shlex.quote(p)}" for p in patterns)
        tar_path = f"/tmp/f7-replica-exchange-v2-results-{name}.tar.gz"
        wd = machine["workdir"]
        cmd = (f'WORK="$HOME/{wd}"; cd "$WORK" && '
               f"find {shlex.quote(OUT_REL + '/cells')} -maxdepth 1 -type f \\( {tests} \\) -print0 "
               f"| tar --null -T - -czf {shlex.quote(tar_path)}")
        rc, _, error = remote(lap, cmd, timeout=120)
        if rc:
            raise RuntimeError(f"could not bundle results from {name}: {error.strip()[:160]}")
        local_bundle = Path(tempfile.gettempdir()) / f"replica-exchange-v2-{name}.tar.gz"
        target = f"{lap['user']}@{lap['ssh']}:{tar_path}"
        copy = subprocess.run(["scp", "-q", *fleet.SSH_OPTS, target, str(local_bundle)],
                              capture_output=True, text=True, timeout=240)
        if copy.returncode:
            raise RuntimeError(f"could not copy results from {name}")
        with tarfile.open(local_bundle, "r:gz") as archive:
            archive.extractall(ROOT, filter="data")
        local_bundle.unlink()
        print(f"collected: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("launch", "status", "collect"))
    args = parser.parse_args()
    {"launch": launch, "status": status, "collect": collect}[args.command]()


if __name__ == "__main__":
    import sys
    main()
