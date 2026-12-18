"""Reserve two new training traces for closed-loop F7-router data collection."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario

OUT = ROOT / "results/host-network/transformer-router-f7-v2"
APPS = ("690.ml", "660.map-reduce")
SPAN_MIN, MIN_GAP_MIN, START_SEED = 16, 30, 1303


def field(prefix, name):
    m = re.search(rf'"{re.escape(name)}"\s*:\s*("([^"\\]*(?:\\.[^"\\]*)*)"|-?\d+(?:\.\d+)?)', prefix)
    if not m:
        return None
    value = m.group(1)
    if value.startswith('"'):
        return json.loads(value)
    return float(value) if "." in value else int(value)


def main():
    result_files = subprocess.run(
        ["rg", "--no-ignore", "-l", '"trace_row"', "results", "--glob", "*.json"],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    used_seeds = {app: set() for app in APPS}
    used_windows = set()
    for rel in result_files:
        path = ROOT / rel
        try:
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        app, seed = field(prefix, "app"), field(prefix, "seed")
        row, offset = field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if app in used_seeds and seed is not None:
            used_seeds[app].add(int(seed))
        if row is not None and offset is not None:
            used_windows.add((int(row), int(offset)))
    manifests = sorted((ROOT / "results").rglob("*seed-reservation.json"))
    for path in manifests:
        try:
            obj = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(obj, dict) and any(app in obj.get("apps", []) for app in APPS):
            for app in APPS:
                if app in obj.get("apps", []):
                    used_seeds[app].update(int(x) for x in obj.get("seeds", [])
                                           if str(x).isdigit())
        stack = [obj.get("segments", {})] if isinstance(obj, dict) else []
        while stack:
            value = stack.pop()
            if isinstance(value, dict):
                if "trace_row" in value and "trace_offset_min" in value:
                    used_windows.add((int(value["trace_row"]), int(value["trace_offset_min"])))
                else:
                    stack.extend(value.values())
            elif isinstance(value, list):
                stack.extend(value)

    selected, seed = [], START_SEED
    while len(selected) < 2:
        if any(seed in used_seeds[a] for a in APPS):
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(r == row and abs(offset - old) < MIN_GAP_MIN for r, old in used_windows):
            seed += 1
            continue
        selected.append({"seed": seed, "trace_row": int(row),
                         "trace_offset_min": int(offset), "trace_span_min": SPAN_MIN,
                         "trace_peak_to_mean": float(ptm)})
        seed += 1

    OUT.mkdir(parents=True, exist_ok=True)
    obj = {
        "study": "transformer-router-f7-v2-closed-loop-training",
        "status": "training-only-metadata-reservation",
        "reserved_on": "2026-11-28", "metadata_only": True,
        "archived_result_rows_scanned": len(result_files),
        "reservation_manifests_scanned": len(manifests),
        "scan_method": "Read only app/seed/trace-row/offset prefixes and reservation metadata; generated candidate trace windows from Azure trace metadata. No performance outcomes used.",
        "minimum_same_row_start_gap_min": MIN_GAP_MIN,
        "apps": list(APPS), "seeds": [x["seed"] for x in selected],
        "segments": {str(x["seed"]): [{"app": a, **{k: x[k] for k in
                      ("trace_row", "trace_offset_min", "trace_span_min", "trace_peak_to_mean")}}
                      for a in APPS] for x in selected},
        "demand": "nominal rho=0.5, uncapped", "node_count": 10,
        "capacity_model": "CAP-W2 rounded", "network_model": "HOST-1",
        "only_training": True,
        "note": "These seeds are for on-policy state collection and same-seed route counterfactual training labels only; they are not evaluation seeds."
    }
    (OUT / "seed-reservation.json").write_text(json.dumps(obj, indent=2) + "\n")
    print(json.dumps(obj, indent=2))


if __name__ == "__main__":
    main()
