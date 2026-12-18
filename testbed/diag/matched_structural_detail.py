"""Descriptive per-function and DAG-edge measurements for the completed replay."""
import numpy as np
import pandas as pd

from testbed.diag import matched_structural_replay as study


def main():
    reg = study.verify()
    functions, edges = [], []
    for state in reg["states"]:
        w = state["window"]
        obs = study.source.read(study.source.SOURCE/f"banks/s{w['seed']}.json")["bank"]["observation"]
        results = study.source.read(study.OUT/f"s{w['seed']}.json")["records"]
        hosts = np.asarray(obs["node_to_machine"])
        q = np.asarray(obs["queues"])
        fn = np.asarray(obs["functions"])
        wf = obs["workflows"][0]
        for i, (layout, result) in enumerate(zip(state["layouts"], results, strict=True)):
            x = np.asarray(layout)
            host = np.stack([x[hosts == h].sum(0) for h in np.unique(hosts)])
            base = dict(row=w["row"], candidate=i, ratio=result["p99_s"]/results[0]["p99_s"])
            for f in range(x.shape[1]):
                shares = x[:, f]/x[:, f].sum()
                hs = host[:, f]/host[:, f].sum()
                functions.append(dict(**base, function=f, replicas=int(x[:, f].sum()),
                    queued=int(q[:, f].sum()), work_per_replica=float((q[:, f]*fn[f, 0]/np.maximum(x[:, f], 1)).sum()),
                    effective_nodes=float(1/(shares@shares)), effective_hosts=float(1/(hs@hs)),
                    queue_without_local=int(q[x[:, f] == 0, f].sum())))
            for u, v, mb in wf["edges"]:
                f, g = wf["functions"][u], wf["functions"][v]
                a, b = host[:, f]/host[:, f].sum(), host[:, g]/host[:, g].sum()
                edges.append(dict(**base, parent=u, child=v, parent_function=f, child_function=g,
                    edge_mb=mb, host_share_mismatch=float(mb*.5*abs(a-b).sum()),
                    independent_host_cross_mb=float(mb*(1-a@b))))
    pd.DataFrame(functions).to_csv(study.OUT/"function-detail.csv",index=False)
    pd.DataFrame(edges).to_csv(study.OUT/"edge-detail.csv",index=False)
    print(f"Recorded {len(functions)} function and {len(edges)} edge measurements")


if __name__ == "__main__":
    main()
