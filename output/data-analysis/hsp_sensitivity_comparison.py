"""Join graph/set sensitivity runs to earlier baseline sensitivity results."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[2]
NEW=ROOT/"results/host-network/transformer-sensitivity"
OLD=Path.home()/"testbed-results"
OUT=ROOT/"output/data-analysis/hsp-transformer-sensitivity"
OUT.mkdir(parents=True,exist_ok=True)
rows=[]

def add(path,factor,condition,protocol):
    d=json.loads(path.read_text())
    if "metrics" in d:
        m=d["metrics"]; res=m.get("resources",{})
        get=lambda k:m.get(k)
        network=d.get("scenario",{}).get("network_model") or protocol
        arrivals=get("n_arrived")
        method={"f7":"F7","graph_set":"Graph/set"}.get(d.get("arm"),d.get("arm"))
    else:
        res=d.get("resources",{})
        get=lambda k:d.get(k)
        network=protocol; arrivals=d.get("n_arrived")
        method={"frozen5":"F5","frozen6":"F6","frozen4":"F4"}.get(d.get("arm"),d.get("arm"))
    rows.append({
      "factor":factor,"condition":condition,"app":d["app"],"method":method,
      "seed":d["seed"],"protocol":network,"capacity_model":d.get("capacity_model",""),
      "n_nodes":d.get("n_nodes",d.get("scenario",{}).get("ne")),
      "rho_nominal":d.get("rho_nominal",d.get("scenario",{}).get("rho")),
      "cold_start_s":d.get("cold_start_s",d.get("sensitivity",{}).get("cold_start_s")),
      "n_arrived":arrivals,"n_completed":get("n_completed"),"n_unfinished":get("n_unfinished"),
      "avg_makespan_s":get("avg_makespan"),"p50_makespan_s":get("p50_makespan"),
      "p99_makespan_s":get("p99_makespan"),"cold_starts":get("cold_starts"),
      "state_mb":res.get("state_mb"),"same_host_mb":res.get("same_host_mb"),
      "cross_host_mb":res.get("cross_host_mb"),"relocated_mb":res.get("relocated_mb",d.get("mb_relocated")),
      "event_hash":get("event_hash")
    })

apps={"690.ml","660.map-reduce","650.vid","680.excamera"}
# Current graph/set study and its matched F7 arm.
for p in NEW.rglob("*.json"):
    if p.name.endswith((".f7.json",".graph_set.json")):
        d=json.loads(p.read_text()); s=d["sensitivity"]
        label=s["condition"]
        if s["factor"]=="load": condition=label
        elif s["factor"]=="nodes": condition=label
        else: condition=label
        add(p,s["factor"],condition,"HOST-1")

# Earlier sensitivity suites: same factor levels, but HOP-1 and development seeds 1-3.
for factor,dirs in {
 "load":[("rho0.5-uncapped","rho0.5-uncapped"),("rho0.7","rho0.7"),("rho0.9","rho0.9")],
 "nodes":[("ne20","n20"),("ne40","n40")],
 "cold":[("cold2","2 s"),("cold5","5 s"),("cold10","10 s")],
}.items():
    base={"load":OLD/"sim-load-capw2","nodes":OLD/"sim-nodes","cold":OLD/"sim-cold"}[factor]
    for folder,label in dirs:
        for p in (base/folder).glob("*.json"):
            d=json.loads(p.read_text())
            if d.get("app") in apps and d.get("arm") in {"frozen5","frozen6","heu","bstar","rl"}:
                add(p,factor,label,"HOP-1 (legacy)")

# ClusterLess Stage 2 is an older HOP-1 comparison on seeds 1-3.
for folder,label in [("ne20","n20"),("ne40","n40"),("cold2","2 s"),("cold5","5 s"),("cold10","10 s")]:
    pdir=OLD/"sim-clu-s2"/folder
    if pdir.exists():
        factor="nodes" if folder.startswith("ne") else "cold"
        for p in pdir.glob("*.json"):
            d=json.loads(p.read_text())
            if d.get("app") in apps and d.get("arm")=="clu":
                add(p,factor,label,"HOP-1 (legacy)")
for folder,label in [("rho0.5-uncapped","rho0.5-uncapped"),("rho0.7","rho0.7"),("rho0.9","rho0.9")]:
    pdir=OLD/"sim-clu"/folder
    if pdir.exists():
        for p in pdir.glob("*.json"):
            d=json.loads(p.read_text())
            if d.get("app") in apps and d.get("arm")=="clu":
                add(p,"load",label,"HOP-1 (legacy)")

fields=list(rows[0])
rows.sort(key=lambda r:(r["factor"],r["condition"],r["app"],r["method"],r["seed"]))
with (OUT/"comparison_raw.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

groups=defaultdict(list)
for r in rows: groups[(r["factor"],r["condition"],r["app"],r["method"],r["protocol"])].append(r)
summary=[]
for (factor,condition,app,method,protocol),rs in sorted(groups.items()):
    z={"factor":factor,"condition":condition,"app":app,"method":method,"protocol":protocol,
       "seeds":",".join(str(x["seed"]) for x in rs),"n_seeds":len(rs)}
    for k in ("avg_makespan_s","p50_makespan_s","p99_makespan_s","cold_starts",
              "state_mb","same_host_mb","cross_host_mb","relocated_mb"):
        vals=[float(x[k]) for x in rs if x[k] is not None]
        z[k+"_mean_over_available_seeds"]=mean(vals) if vals else ""
    summary.append(z)
with (OUT/"comparison_summary.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(summary[0]));w.writeheader();w.writerows(summary)

# Compact comparison sheet in absolute seconds, no cross-protocol pooling.
out=["# Absolute sensitivity comparison: graph/set and prior methods","",
 "Graph/set rows use HOST-1 and seeds 447–448. Earlier F5/F6, Heu, B*, RL and CLU rows use HOP-1 and seeds 1–3. These are the same factor settings where available, but are not paired or directly causal comparisons; network model and seeds differ. Each value below is the arithmetic mean of available seed-specific run metrics. The run-level CSV retains every seed and all available transfer/cold-start fields.",""]
for factor in ("load","nodes","cold"):
 out += [f"## {factor.title()} sensitivity","",
         "| Setting | App | Method | Network | Seeds | Mean s | P50 s | P99 s |",
         "|---|---|---|---|---|---:|---:|---:|"]
 for r in summary:
  if r["factor"]==factor:
   out.append("| "+" | ".join(str(r[k]) for k in ("condition","app","method","protocol","seeds"))+
    " | "+ " | ".join(f'{float(r[k+"_mean_over_available_seeds"]):.3f}' if r[k+"_mean_over_available_seeds"]!="" else "n/a"
        for k in ("avg_makespan_s","p50_makespan_s","p99_makespan_s"))+" |")
 out.append("")
(OUT/"comparison_summary.md").write_text("\n".join(out)+"\n")
print(f"raw rows={len(rows)}; grouped rows={len(summary)}")
print(OUT/"comparison_summary.md")
