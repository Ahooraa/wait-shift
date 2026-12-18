"""Metadata-only reservation for the frozen closed-loop route scorer evaluation."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed import sebs_scenario

OUT = ROOT / "results/host-network/transformer-router-f7-v2/eval-seed-reservation.json"
APPS = ("690.ml", "660.map-reduce")
SPAN_MIN, MIN_GAP_MIN, START_SEED = 16, 30, 1305


def field(prefix, name):
    match = re.search(rf'"{re.escape(name)}"\s*:\s*("([^"\\]*(?:\\.[^"\\]*)*)"|-?\d+(?:\.\d+)?)', prefix)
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
    used_windows, used_seeds = set(), {app: set() for app in APPS}
    for rel in files:
        try:
            prefix = (ROOT / rel).open("rb").read(8192).decode("utf-8", "replace")
        except OSError:
            continue
        app, seed = field(prefix, "app"), field(prefix, "seed")
        row, offset = field(prefix, "trace_row"), field(prefix, "trace_offset_min")
        if app in used_seeds and seed is not None:
            used_seeds[app].add(int(seed))
        if row is not None and offset is not None:
            used_windows.add((int(row), int(offset)))

    manifests = sorted((ROOT / "results").rglob("*reservation*.json"))
    for path in manifests:
        try:
            data = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        stack = [data]
        while stack:
            obj = stack.pop()
            if isinstance(obj, dict):
                if "trace_row" in obj and "trace_offset_min" in obj:
                    used_windows.add((int(obj["trace_row"]), int(obj["trace_offset_min"])))
                stack.extend(obj.values())
            elif isinstance(obj, list):
                stack.extend(obj)
        if isinstance(data, dict):
            apps = data.get("apps", [])
            seeds = data.get("seeds", [])
            if set(apps) & set(APPS):
                for app in set(apps) & set(APPS):
                    used_seeds[app].update(map(int, seeds))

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
        if any(row == prior["trace_row"] and abs(offset - prior["trace_offset_min"]) < MIN_GAP_MIN
               for prior in selected):
            seed += 1
            continue
        selected.append({"seed": seed, "trace_row": int(row), "trace_offset_min": int(offset),
                         "trace_span_min": SPAN_MIN, "trace_peak_to_mean": float(ptm)})
        seed += 1

    reservation = {
        "study": "transformer-router-f7-v2-fresh-matched-evaluation",
        "reserved_on": "2026-11-29", "metadata_only": True,
        "archived_metadata_rows_scanned": len(files), "reservation_manifests_scanned": len(manifests),
        "scan_method": "Only app/seed/trace-row/offset metadata from archived JSON prefixes and reservation manifests, plus Azure arrival-trace metadata; no performance outcomes read for seed selection.",
        "excluded_seeds": [1301, 1302, 1303, 1304], "minimum_same_row_start_gap_min": MIN_GAP_MIN,
        "apps": list(APPS), "seeds": [x["seed"] for x in selected],
        "segments": {str(x["seed"]): [{"app": a, **{k: x[k] for k in
                     ("trace_row", "trace_offset_min", "trace_span_min", "trace_peak_to_mean")}}
                     for a in APPS] for x in selected},
        "demand": "nominal rho=0.5, uncapped", "node_count": 10,
        "capacity_model": "CAP-W2 rounded", "network_model": "HOST-1",
        "arms": ["original F7", "F7 with frozen closed-loop Graph–Set router; latency ranking"],
        "router_checkpoint": "results/host-network/transformer-router-f7-v2/training/router_ranker_closed_loop.pt",
        "evaluation_seeds_opened": False, "role": "fresh-seed development comparison"
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(reservation, indent=2) + "\n")
    print(json.dumps(reservation, indent=2))


if __name__ == "__main__":
    main()
