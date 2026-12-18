"""Reserve 12 exploratory test rows from metadata, with documented provenance risk."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from dfps.traces import load_counts
from testbed.sebs_scenario import azure_series

OUT = ROOT / "output/data-analysis/feature-matched-fresh-ranking"
AUDIT = ROOT / "output/data-analysis/outcome-supervised-layout-v3/full-row-audit.json"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def reserve():
    audit = json.loads(AUDIT.read_text())
    eligible = {r["row"] for r in audit["rows"] if r["optimistic_clean"]}
    used, seeds, scanned = set(), set(range(1, 11)), {}
    for root in (ROOT / "output/data-analysis", ROOT / "results/host-network",
                 Path.home() / "testbed-results"):
        if not root.exists():
            continue
        for p in root.rglob("*.json"):
            if not any(t in p.name.lower() for t in ("manifest", "reservation")):
                continue
            if p.name == "full-row-audit.json" or p.stat().st_size > 30_000_000:
                continue
            try:
                obj = json.loads(p.read_text())
            except (OSError, ValueError):
                continue
            scanned[str(p)] = sha(p)
            stack = [obj]
            while stack:
                v = stack.pop()
                if isinstance(v, dict):
                    if isinstance(v.get("trace_row"), int):
                        used.add(v["trace_row"])
                    if isinstance(v.get("seed"), int):
                        seeds.add(v["seed"])
                    stack.extend(v.values())
                elif isinstance(v, list):
                    stack.extend(v)
    eligible -= used
    counts = load_counts("F1", "dev").astype(float)
    source_hash = sha(ROOT / "data/traces_cache/F1_dev_top200_devsel.npy")
    if counts.shape[0] != 200:
        raise ValueError("Unexpected source rows")
    candidates = []
    seed = 240000
    while len(candidates) < 12 and seed < 500000:
        if seed in seeds:
            seed += 1
            continue
        try:
            series, row, offset, _ = azure_series(seed, 16)
        except RuntimeError:
            seed += 1
            continue
        row, offset = int(row), int(offset)
        if row not in eligible or row in {x["trace_row"] for x in candidates}:
            seed += 1
            continue
        if not np.array_equal(series, counts[row, offset:offset+16]):
            raise ValueError("Source slice mismatch")
        index = len(candidates)
        demand = ("low", "medium", "high")[index % 3]
        candidates.append(dict(seed=seed, trace_row=row, trace_offset_min=offset,
            trace_span_min=16, demand=demand, split="test",
            source_slice_sha256=hashlib.sha256(series.astype("<f8").tobytes()).hexdigest()))
        seed += 1
    if len(candidates) != 12:
        raise ValueError(f"Only {len(candidates)} eligible rows")
    return dict(rows=candidates, source_cache_sha256=source_hash, audit_sha256=sha(AUDIT),
                script_sha256=sha(Path(__file__)), scanned_metadata_files=len(scanned),
                known_reserved_row_count=len(used), available_optimistic_rows=len(eligible),
                provenance="Optimistic row exclusion only. Unresolved rowless outcomes may overlap. "
                           "Global independence is unverified. Formal seeds 7–10 excluded.",
                checkpoint_freeze_sha256=sha(ROOT / "output/data-analysis/feature-matched-ranking/checkpoint-freeze.json"))


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / "reservation.json"
    if p.exists():
        raise FileExistsError(p)
    data = reserve()
    p.write_text(json.dumps(data, indent=2) + "\n")
    print("Reserved", len(data["rows"]), "rows, SHA256", sha(p))
    print("Rows", [r["trace_row"] for r in data["rows"]])
