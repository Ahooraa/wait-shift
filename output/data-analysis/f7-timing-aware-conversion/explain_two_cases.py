"""Stream saved task records for the two contrasting MapReduce replays."""
from __future__ import annotations

import csv
import gzip
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
STAGE = ROOT / "results/host-network/f7-timing-aware-conversion-v1/stage1"
OUT = Path(__file__).resolve().parent
CASES = ((2388, "half1:accept:long"), (2390, "half1:reject:long"))
FILTER = (
    'fromstream(2|truncate_stream(inputs | select(.[0][0]=="request_log"))) '
    '| select(type=="array" and length==4 and (.[3]|type)=="boolean")'
)
TASK_FILTER = (
    'fromstream(2|truncate_stream(inputs | select(.[0][0]=="task_trace" '
    'or .[0][0]=="task_moves"))) '
    '| select((type=="array" and length==9) or '
    '(type=="array" and length==5 and (.[0]|type)=="number"))'
)


def stream_rows(path: Path, jq_filter: str):
    gz = subprocess.Popen(["gzip", "-cd", str(path)], stdout=subprocess.PIPE)
    jq = subprocess.Popen(
        ["jq", "--stream", "-c", jq_filter],
        stdin=gz.stdout,
        stdout=subprocess.PIPE,
        text=True,
    )
    gz.stdout.close()
    assert jq.stdout is not None
    for line in jq.stdout:
        yield json.loads(line)
    code = jq.wait()
    gz_code = gz.wait()
    if code or gz_code:
        raise RuntimeError(f"stream reader failed for {path}: jq={code}, gzip={gz_code}")


def main() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location("stream_compare", "/tmp/f7_stream_compare.py")
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load the saved-state estimator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    summary_rows = []
    workflow_rows = []
    for seed, stratum in CASES:
        folder = STAGE / f"s{seed}" / "pairs"
        stem = stratum.replace(":", "-")
        meta = json.loads((folder / f"{stem}.summary.json").read_text())
        with gzip.open(STAGE / f"s{seed}" / "timing-policy-capture.json.gz", "rt") as stream:
            capture = json.load(stream)
        sample = capture["study_samples"][stratum]
        state = sample["observable_state"]
        estimate, jobs_rec, _, _, _ = module.estimate(state, capture, meta)
        recipient_ids = {int(rid) for rid, task, _node in jobs_rec}
        keep_path = folder / f"{stem}.keep.json.gz"
        convert_path = folder / f"{stem}.convert.json.gz"

        request_logs = {}
        for arm, path in (("keep", keep_path), ("convert", convert_path)):
            request_logs[arm] = {
                int(row[0]): (float(row[1]), float(row[2]))
                for row in stream_rows(path, FILTER)
            }
        if request_logs["keep"].keys() != request_logs["convert"].keys():
            raise RuntimeError(f"request cohort mismatch for seed {seed} {stratum}")

        cutoff = float(meta["keep_p99_s"])
        keep_tail = {rid for rid, (_arrival, makespan) in request_logs["keep"].items() if makespan > cutoff}
        convert_tail = {rid for rid, (_arrival, makespan) in request_logs["convert"].items() if makespan > cutoff}
        entrants = convert_tail - keep_tail
        exits = keep_tail - convert_tail
        selected = recipient_ids | entrants | exits

        records = {arm: {"tasks": {}, "moves": {}} for arm in ("keep", "convert")}
        for arm, path in (("keep", keep_path), ("convert", convert_path)):
            for row in stream_rows(path, TASK_FILTER):
                rid, task = int(row[0]), int(row[2])
                if rid not in selected:
                    continue
                if len(row) == 9:
                    records[arm]["tasks"].setdefault(rid, {})[task] = {
                        "node": int(row[4]), "first": float(row[5]),
                        "start": float(row[6]), "done": float(row[7]),
                    }
                elif len(row) == 5:
                    records[arm]["moves"].setdefault((rid, task), []).append(
                        (float(row[2]), float(row[3]))
                    )

        for rid in sorted(selected):
            arms = {}
            for arm in ("keep", "convert"):
                log = request_logs[arm][rid]
                tasks = records[arm]["tasks"].get(rid, {})
                maps = [tasks[t] for t in (1, 2, 3) if t in tasks]
                shuffle = tasks.get(4, {})
                reduces = [tasks[t] for t in range(5, 10) if t in tasks]
                if len(maps) != 3 or not shuffle or len(reduces) != 5:
                    raise RuntimeError(f"incomplete task path for {seed}/{rid}/{arm}")
                arms[arm] = {
                    "arrival": log[0], "makespan": log[1],
                    "last_map_finish": max(t["done"] for t in maps),
                    "shuffle_input_ready": shuffle["first"],
                    "shuffle_node": shuffle["node"], "shuffle_start": shuffle["start"],
                    "shuffle_finish": shuffle["done"],
                    "reduce_ready_min": min(t["first"] for t in reduces),
                    "reduce_start_min": min(t["start"] for t in reduces),
                    "reduce_start_max": max(t["start"] for t in reduces),
                    "reduce_finish_max": max(t["done"] for t in reduces),
                    "reduce_nodes": ";".join(str(t["node"]) for t in reduces),
                }
            k, c = arms["keep"], arms["convert"]
            workflow_rows.append({
                "seed": seed, "stratum": stratum, "request_id": rid,
                "is_recipient_task_state": rid in recipient_ids,
                "tail_membership": "entrant" if rid in entrants else "exit" if rid in exits else "unchanged",
                **{f"{arm}_{name}": value for arm, vals in arms.items() for name, value in vals.items()},
                "shuffle_start_earlier_s": k["shuffle_start"] - c["shuffle_start"],
                "shuffle_finish_earlier_s": k["shuffle_finish"] - c["shuffle_finish"],
                "reduce_ready_earlier_s": k["reduce_ready_min"] - c["reduce_ready_min"],
                "reduce_start_earlier_s": k["reduce_start_min"] - c["reduce_start_min"],
                "workflow_finish_earlier_s": k["makespan"] - c["makespan"],
            })

        joined = [r for r in workflow_rows if r["seed"] == seed and r["stratum"] == stratum]
        recipient = [r for r in joined if r["is_recipient_task_state"]]
        earlier = [r for r in recipient if r["shuffle_start_earlier_s"] > 1e-9]
        summary_rows.append({
            "seed": seed, "stratum": stratum, "decision_time_s": meta["decision_time_s"],
            "recipient_workflows": len(recipient),
            "recipient_shuffle_started_earlier": len(earlier),
            "recipient_also_finished_earlier": sum(r["workflow_finish_earlier_s"] > 1e-9 for r in earlier),
            "recipient_shuffle_gain_absorbed_before_reduce_start": sum(
                r["shuffle_start_earlier_s"] > 1e-9 and r["reduce_start_earlier_s"] <= 1e-9 for r in recipient
            ),
            "keep_p99_s": meta["keep_p99_s"], "convert_p99_s": meta["convert_p99_s"],
            "tail_entrants": len(entrants), "tail_exits": len(exits),
            "selected_workflows_traced": len(selected),
        })
        print(f"finished {seed} {stratum}: recipient={len(recipient)}, earlier={len(earlier)}, "
              f"tail enter/exit={len(entrants)}/{len(exits)}", flush=True)

    for name, rows in (("two-case-stage-summary.csv", summary_rows), ("two-case-workflow-timelines.csv", workflow_rows)):
        path = OUT / name
        with path.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader(); writer.writerows(rows)
        print(f"wrote {path} ({len(rows)} rows)", flush=True)


if __name__ == "__main__":
    main()
