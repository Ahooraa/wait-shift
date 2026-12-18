"""Descriptive reconstruction on the four consumed MapReduce traces."""
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag import f7_timing_conversion_study as study

def compare(seed):
    folder = study.OUT / "stage1" / f"s{seed}"
    capture = study._read_gz(folder / "timing-policy-capture.json.gz")
    reference = study._limited(study._run_reference_f7, seed)
    stored = json.loads((folder / "full-run-summary.json").read_text())["original_F7"]
    for key in ("service_draw_count", "service_draw_hash", "scenario"):
        assert stored[key] == reference["result"][key], key
    for key in ("event_hash", "n_arrived", "n_completed", "n_unfinished",
                "avg_makespan", "p50_makespan", "p99_makespan"):
        assert stored["metrics"][key] == reference["result"]["metrics"][key], key

    maps = [study._request_map(v) for v in (reference, capture)]
    assert maps[0].keys() == maps[1].keys()
    ids = sorted(maps[0])
    rows = [np.array([m[i] for i in ids]) for m in maps]
    assert np.array_equal(rows[0][:, 0], rows[1][:, 0])
    arr = rows[0][:, 0]
    base, timing = (r[:, 1] for r in rows)
    tail = base >= np.percentile(base, 99)
    delta = base - timing
    # Compare stages on exactly the same high-latency F7 requests. Stage
    # milestone is the last finish of any parallel task in that function.
    workflow = study.donor.scenario(seed)[0].workflows[0]
    stage_order = list(dict.fromkeys(map(int, workflow.ft)))
    id_idx = {i:j for j,i in enumerate(ids)}
    finish = np.zeros((2, len(ids), 4))
    waits = np.zeros_like(finish)
    nodes = [{}, {}]
    for arm, v in enumerate((reference, capture)):
        for rid, _, task, _, node, ready, start, end, _ in v["task_trace"]:
            if rid not in id_idx:
                continue
            j, f = id_idx[rid], int(workflow.ft[task])
            if end > finish[arm,j,f]:
                finish[arm,j,f] = end
                waits[arm,j,f] = start-ready
                nodes[arm][j,f] = node
    spans = np.diff(np.concatenate((np.broadcast_to(arr[None,:,None],(2,len(arr),1)),finish[:,:,stage_order]),axis=2),axis=2)
    assert np.allclose(spans.sum(axis=2), np.stack([base,timing]))
    print(seed, 'F7-tail n',sum(tail),'stage order',stage_order,'F7-tail mean span F7 vs policy',spans[:,tail,:].mean(axis=1).round(3).tolist(),'mean shuffle wait',waits[:,tail,2].mean(axis=1).round(3).tolist(),'shuffle nodes in F7 tail', [int(sum(nodes[arm][j,2]==2 for j in np.flatnonzero(tail))) for arm in (0,1)],flush=True)
    threshold = np.percentile(base,99)
    for lower in sorted(set((arr[tail]//60).astype(int))):
        mask=(arr//60==lower)
        print('minute',seed,lower*60,int(mask.sum()),int((mask&tail).sum()),int((mask&(timing>=threshold)).sum()),round(float(delta[mask].mean()),3),flush=True)
    print('tail threshold',seed,threshold,'leave',sum(tail & (timing<threshold)),'enter',sum(~tail & (timing>=threshold)),flush=True)

if __name__ == '__main__':
    for value in sys.argv[1:]:
        compare(int(value))
