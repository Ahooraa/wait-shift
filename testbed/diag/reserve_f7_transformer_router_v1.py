"""Metadata-only reservation of fresh traces for the F7-router comparison."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario

OUT = ROOT / "results/host-network/transformer-router-f7-v1"
APPS = ("690.ml", "660.map-reduce")
SPAN_MIN = 16
MIN_GAP_MIN = 30
START_SEED = 1301


def get_field(prefix, field):
    match = re.search(rf'"{re.escape(field)}"\s*:\s*("([^"\\]*(?:\\.[^"\\]*)*)"|-?\d+(?:\.\d+)?)', prefix)
    if not match:
        return None
    token = match.group(1)
    if token.startswith('"'):
        return json.loads(token)
    return float(token) if "." in token else int(token)


def main():
    files = subprocess.run(["rg", "--no-ignore", "-l", '"trace_row"', "results",
                            "--glob", "*.json"], cwd=ROOT, capture_output=True,
                            text=True, check=True).stdout.splitlines()
    prior_windows, prior_seeds = set(), {app: set() for app in APPS}
    for relative in files:
        path = ROOT / relative
        try:
            prefix = path.open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        app = get_field(prefix, "app")
        seed = get_field(prefix, "seed")
        row = get_field(prefix, "trace_row")
        offset = get_field(prefix, "trace_offset_min")
        if app in prior_seeds and seed is not None:
            prior_seeds[app].add(int(seed))
        if row is not None and offset is not None:
            prior_windows.add((int(row), int(offset)))
    manifests = sorted((ROOT / "results").rglob("*seed-reservation.json"))
    for path in manifests:
        try:
            item = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        stack = [item.get("segments", {})] if isinstance(item, dict) else []
        while stack:
            current = stack.pop()
            if isinstance(current, dict):
                if "trace_row" in current and "trace_offset_min" in current:
                    prior_windows.add((int(current["trace_row"]), int(current["trace_offset_min"])))
                else:
                    stack.extend(current.values())
            elif isinstance(current, list):
                stack.extend(current)
        if isinstance(item, dict) and any(app in item.get("apps", []) for app in APPS):
            for app in APPS:
                if app in item.get("apps", []):
                    prior_seeds[app].update(map(int, item.get("seeds", [])))

    selected, seed = [], START_SEED
    while len(selected) < 2:
        if any(seed in prior_seeds[app] for app in APPS):
            seed += 1
            continue
        try:
            _, row, offset, ptm = sebs_scenario.azure_series(seed, SPAN_MIN)
        except RuntimeError:
            seed += 1
            continue
        if any(r == row and abs(offset - old) < MIN_GAP_MIN for r, old in prior_windows):
            seed += 1
            continue
        if any(r == row and abs(offset - old) < MIN_GAP_MIN
               for prior in selected for r, old in [(prior["trace_row"], prior["trace_offset_min"])]):
            seed += 1
            continue
        selected.append({"seed": seed, "trace_row": int(row),
                         "trace_offset_min": int(offset), "trace_span_min": SPAN_MIN,
                         "trace_peak_to_mean": float(ptm)})
        seed += 1

    OUT.mkdir(parents=True, exist_ok=True)
    reservation = {
        "study": "transformer-router-f7-v1",
        "status": "development-comparison-reserved-before-outcome-runs",
        "reserved_on": "2026-11-28", "metadata_only": True,
        "archived_result_rows_scanned": len(files),
        "reservation_manifests_scanned": len(manifests),
        "scan_method": "Read app/seed/trace-row/offset metadata only from archived JSON prefixes and reservation manifests; choose trace segments with Azure metadata only. No run outcomes are read for selection.",
        "minimum_same_row_start_gap_min": MIN_GAP_MIN,
        "apps": list(APPS), "seeds": [x["seed"] for x in selected],
        "segments": {str(x["seed"]): [{"app": app, **{k: x[k] for k in
                     ("trace_row", "trace_offset_min", "trace_span_min", "trace_peak_to_mean")}}
                     for app in APPS] for x in selected},
        "demand": "nominal rho=0.5, uncapped", "node_count": 10,
        "capacity_model": "CAP-W2 rounded", "network_model": "HOST-1",
        "comparison": "paired original F7 versus F7 with Graph-Set Transformer replacing root and single-parent late-binding route choice only; all non-router F7 components fixed",
        "role": "development comparison; not confirmatory evaluation"
    }
    (OUT / "seed-reservation.json").write_text(json.dumps(reservation, indent=2) + "\n")
    print(json.dumps(reservation, indent=2))


if __name__ == "__main__":
    main()
