"""Summarize paired critical paths and pre-placement information."""
import gzip
import json
from collections import Counter

import numpy as np
import pandas as pd

from testbed.diag import congestion_branch_trace as study


def load(row, candidate):
    with gzip.open(study.OUT/"critical"/f"row{row}-c{candidate}.jsonl.gz", "rt") as f:
        return {r["request"]: r for r in map(json.loads, f)}


def main():
    study.verify()
    summaries, bins = [], []
    for row, ids in study.CHOICES.items():
        _, win, harm = ids
        data = {i:load(row,i) for i in ids}
        assert all(data[i].keys() == data[win].keys() for i in ids)
        cutoff = np.quantile([r["latency"] for r in data[win].values()], .99)
        for i in ids:
            d = data[i]
            events = study.study.source.read(study.OUT/f"row{row}-c{i}.json")
            samples = events["samples"]
            q = np.array([s["queues"] for s in samples])
            busy = np.array([s["busy"] for s in samples])
            reps = np.array([s["replicas"] for s in samples])
            cutoff_own = np.quantile([r["latency"] for r in d.values()], .99)
            tail = [r for r in d.values() if r["latency"] >= cutoff_own]
            path = np.zeros((4, 3))
            for r in tail:
                for task in r["path"]:
                    path[task["function"]] += [task["before_start"], task["queue_wait"], task["execution"]]
            entrants = [r for k,r in d.items() if r["latency"] > cutoff and data[win][k]["latency"] <= cutoff]
            summaries.append(dict(row=row, candidate=i, role="F7" if i==0 else "win" if i==win else "harm",
                p99=events["p99_s"], tail_count=len(tail), tail_queue_by_function=(path[:,1]/len(tail)).tolist(),
                tail_before_start_by_function=(path[:,0]/len(tail)).tolist(),
                tail_execution_by_function=(path[:,2]/len(tail)).tolist(),
                new_tail_vs_win=len(entrants), peak_sampled_queue=int(q.sum((1,2)).max()),
                sampled_busy_fraction=float(busy.sum()/reps.sum()),
                events=dict(Counter(e["kind"] for e in events["events"]))))
            for lo in range(0, 1000, 60):
                group = [r for r in d.values() if lo <= r["arrival"] < lo+60]
                if group:
                    bins.append(dict(row=row,candidate=i,arrival_bin=lo,n=len(group),
                        p99=float(np.quantile([r["latency"] for r in group],.99)),
                        mean_shuffle_wait=float(np.mean([sum(t["queue_wait"] for t in r["path"]
                            if t["function"]==2) for r in group]))))
    study.study.source.save(study.OUT/"critical-summary.json",summaries)
    pd.DataFrame(bins).to_csv(study.OUT/"arrival-bins.csv",index=False)
    print(pd.DataFrame([{k:v for k,v in x.items() if not isinstance(v,(list,dict))} for x in summaries]).to_string(index=False))


if __name__ == "__main__":
    main()
