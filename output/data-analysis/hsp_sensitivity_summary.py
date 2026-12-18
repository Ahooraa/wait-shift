import csv, json, math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
BASE=ROOT/"results/host-network/transformer-sensitivity"
OUT=ROOT/"output/data-analysis/hsp-transformer-sensitivity"
OUT.mkdir(parents=True,exist_ok=True)
APPS=("690.ml","660.map-reduce","650.vid","680.excamera")
ARMS=("f7","graph_set")
LEVELS={
 "load":[("cap05","load","cap05"),("uncap05","load","uncap05"),("rho07","load","rho07"),("rho09","load","rho09")],
 "nodes":[("n10-ref","load","uncap05"),("n20","nodes","n20"),("n40","nodes","n40")],
 "cold":[("measured-ref","load","cap05"),("2 s","cold","cs2"),("5 s","cold","cs5"),("10 s","cold","cs10")],
}
LAT=("avg_makespan","p50_makespan","p99_makespan")
RES=("state_mb","same_host_mb","cross_host_mb","relocated_mb")
def read(p): return json.loads(p.read_text())
def mean(xs): return sum(xs)/len(xs)
def pct(a,b): return 100*(b-a)/a if a else float("nan")
def fmt(x,n=3): return f"{x:.{n}f}" if math.isfinite(x) else "n/a"

paired={}
total=0
seen_paths=set()
for factor,levels in LEVELS.items():
 for label,folder,cond in levels:
  for app in APPS:
   for seed in (447,448):
    pair={}
    for arm in ARMS:
     p=BASE/folder/cond/f"{app}.s{seed}.{arm}.json"
     if not p.is_file(): raise SystemExit(f"missing {p}")
     seen_paths.add(p.resolve())
     d=read(p);m=d["metrics"];total+=1
     if d["p99_is_lower_bound"] or m["n_unfinished"] or m["n_completed"]!=m["n_arrived"]:
      raise SystemExit(f"incomplete {p}")
     if d["scenario"]["capacity_model"]!="CAP-W2" or d["scenario"]["network_model"]!="HOST-1":
      raise SystemExit(f"wrong model {p}")
     pair[arm]=d
    a,b=pair["f7"],pair["graph_set"]
    for k in ("arrival_hash","initial_layout_sha256","checkpoint_sha256"):
     if a[k]!=b[k]: raise SystemExit(f"paired {k} mismatch {factor}/{cond}/{app}/{seed}")
    if a["scenario"]!=b["scenario"]: raise SystemExit(f"paired scenario mismatch {factor}/{cond}/{app}/{seed}")
    sa={k:v for k,v in a["sensitivity"].items() if k!="controller"}
    sb={k:v for k,v in b["sensitivity"].items() if k!="controller"}
    if sa!=sb: raise SystemExit(f"paired sensitivity metadata mismatch {factor}/{cond}/{app}/{seed}")
    for d in pair.values():
     r=d["metrics"]["resources"]
     if not math.isclose(r["state_mb"],r["same_host_mb"]+r["cross_host_mb"],rel_tol=1e-8,abs_tol=1e-5):
      raise SystemExit(f"transfer accounting mismatch {factor}/{cond}/{app}/{seed}/{d['arm']}")
    paired[(factor,label,app,seed)]=pair
if len(seen_paths)!=144: raise SystemExit(f"expected 144 unique valid run files, found {len(seen_paths)}")

def table(factor,levels,filename):
 rows=[]
 for label,folder,cond in levels:
  for app in APPS:
   runs=[paired[(factor,label,app,s)] for s in (447,448)]
   row={"factor":factor,"condition":label,"app":app,"seeds":"447,448"}
   for metric in LAT:
    f=[x["f7"]["metrics"][metric] for x in runs]
    g=[x["graph_set"]["metrics"][metric] for x in runs]
    ds=[pct(u,v) for u,v in zip(f,g)]
    row["f7_"+metric+"_s_mean_over_seeds"]=mean(f)
    row["graph_set_"+metric+"_s_mean_over_seeds"]=mean(g)
    row["paired_delta_"+metric+"_pct_mean"]=mean(ds)
    row["paired_delta_"+metric+"_pct_seed_min"]=min(ds)
    row["paired_delta_"+metric+"_pct_seed_max"]=max(ds)
   for metric in RES:
    f=[x["f7"]["metrics"]["resources"][metric]/x["f7"]["metrics"]["n_arrived"] for x in runs]
    g=[x["graph_set"]["metrics"]["resources"][metric]/x["graph_set"]["metrics"]["n_arrived"] for x in runs]
    ds=[pct(u,v) for u,v in zip(f,g)]
    row["f7_"+metric+"_mb_per_request_mean"]=mean(f)
    row["graph_set_"+metric+"_mb_per_request_mean"]=mean(g)
    row["paired_delta_"+metric+"_per_request_pct_mean"]=mean(ds)
    row["paired_delta_"+metric+"_per_request_pct_seed_min"]=min(ds)
    row["paired_delta_"+metric+"_per_request_pct_seed_max"]=max(ds)
   for arm in ARMS:
    row[arm+"_arrived_mean"]=mean([x[arm]["metrics"]["n_arrived"] for x in runs])
    row[arm+"_cold_starts_mean"]=mean([x[arm]["metrics"]["cold_starts"] for x in runs])
   gd=[x["graph_set"]["decisions"] for x in runs]
   row["graph_set_decisions"]=sum(map(len,gd))
   row["graph_set_count_reduced_decisions"]=sum(
    any(int(a)>int(b) for a,b in zip(d["allocator_detail"].get("requested",[]),
                                      d["allocator_detail"].get("feasible_counts",[])))
    for ds in gd for d in ds)
   row["graph_set_replicas_reduced_total"]=sum(
    sum(max(0,int(a)-int(b)) for a,b in zip(d["allocator_detail"].get("requested",[]),
                                             d["allocator_detail"].get("feasible_counts",[])))
    for ds in gd for d in ds)
   row["graph_set_fallback_decisions"]=sum(bool(d["allocator_detail"].get("fallback")) for ds in gd for d in ds)
   row["graph_set_repair_moves_accepted"]=sum(int(d["allocator_detail"].get("repair_moves",0)) for ds in gd for d in ds)
   times=[float(d["elapsed_s"]) for ds in gd for d in ds]
   row["graph_set_decision_ms_mean"]=mean(times)*1000 if times else 0.
   rows.append(row)
 with (OUT/filename).open("w",newline="") as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 return rows
tables={k:table(k,v,{"load":"load.csv","nodes":"nodes.csv","cold":"cold-start.csv"}[k]) for k,v in LEVELS.items()}

gs=[p["graph_set"] for p in paired.values()]
dec=[d for r in gs for d in r["decisions"]]
red=[sum(max(0,int(x)-int(y)) for x,y in zip(d["allocator_detail"].get("requested",[]),d["allocator_detail"].get("feasible_counts",[]))) for d in dec]
dt=[float(d["elapsed_s"]) for d in dec]
diag={"run_files":len(seen_paths),"paired_scenarios":len(seen_paths)//2,"all_complete":True,
 "graph_set_decisions":len(dec),"decisions_with_count_reduction":sum(x>0 for x in red),
 "replicas_reduced_total":sum(red),"fallback_decisions":sum(bool(d["allocator_detail"].get("fallback")) for d in dec),
 "repair_moves_accepted":sum(int(d["allocator_detail"].get("repair_moves",0)) for d in dec),
 "mean_decision_ms":mean(dt)*1000,"p95_decision_ms":sorted(dt)[math.ceil(.95*len(dt))-1]*1000,
 "checkpoint_sha256":gs[0]["checkpoint_sha256"]}
(OUT/"diagnostics.json").write_text(json.dumps(diag,indent=2)+"\n")

def mdtable(rows,traffic=False):
 out=[]
 for r in rows:
  if not traffic:
   out.append([r["condition"],r["app"]]+[fmt(r[f"{arm}_{m}_s_mean_over_seeds"]) for arm in ARMS for m in LAT]+
    [fmt(r["f7_cold_starts_mean"],1),fmt(r["graph_set_cold_starts_mean"],1),
     fmt(r["paired_delta_avg_makespan_pct_mean"],1),fmt(r["paired_delta_p99_makespan_pct_mean"],1),
     fmt(r["paired_delta_avg_makespan_pct_seed_min"],1)+" to "+fmt(r["paired_delta_avg_makespan_pct_seed_max"],1),
     fmt(r["paired_delta_p99_makespan_pct_seed_min"],1)+" to "+fmt(r["paired_delta_p99_makespan_pct_seed_max"],1)])
  else:
   out.append([r["condition"],r["app"]]+[fmt(r[f"{arm}_{m}_mb_per_request_mean"]) for arm in ARMS for m in RES]+
    [fmt(r["paired_delta_cross_host_mb_per_request_pct_mean"],1),fmt(r["paired_delta_state_mb_per_request_pct_mean"],1)])
 if traffic:
  h=["Condition","App","F7 state","F7 same-host","F7 cross-host","F7 relocated","G/S state","G/S same-host","G/S cross-host","G/S relocated","Δ cross-host %","Δ state %"]
 else:
  h=["Condition","App","F7 mean","F7 P50","F7 P99","G/S mean","G/S P50","G/S P99","F7 cold","G/S cold","Δ mean %","Δ P99 %","seed Δ mean range %","seed Δ P99 range %"]
 return "| "+" | ".join(h)+" |\n| "+" | ".join(["---"]*len(h))+" |\n"+" \n".join("| "+" | ".join(x)+" |" for x in out)

md=["# Graph/set placement sensitivity results","",
 f"Completed 25 Nov 2026: {len(seen_paths)} unique run files in 72 matched scenarios, on development seeds 447–448. Frozen F7 and frozen graph/set checkpoint; paired HOST-1 and CAP-W2 inputs. F7 sizing, routing, mover, initial layout, trace arrivals, service sampling and common leftover fill were held consistent within each pair. Descriptive development results only; two seeds per cell do not support confirmatory inference.","",
 "## Integrity and placement diagnostics","",
 f"- All {len(seen_paths)} unique result files passed completion and pairing checks. Each pair had matching arrivals, initial-layout hash, and checkpoint hash; no P99 was censored.",
 f"- Graph/set logged {len(dec)} placement decisions; {sum(red)} requested replicas were reduced across {sum(x>0 for x in red)} decisions. Feasible fallback was used {diag['fallback_decisions']} times; accepted packing-repair moves: {diag['repair_moves_accepted']}.",
 f"- Graph/set allocation time: mean {diag['mean_decision_ms']:.2f} ms, P95 {diag['p95_decision_ms']:.2f} ms. This simulator wall time is excluded from makespan.",
 "- Transfer accounting reconciled state MB to same-host plus cross-host MB for every run. Relocated MB is a subset. The study measures traffic outcomes; it does not scale state size. Same-node transfers have zero modeled network time and are not counted as transferred MB.","",
 "Latency columns are the arithmetic mean of the two seed-specific metrics (seconds). Paired percentage deltas are computed per seed as (graph/set − F7)/F7 × 100 and then averaged; negative means graph/set is lower. Seed ranges list the two observed paired changes, not confidence intervals.","",
 "## Load sensitivity","",""+mdtable(tables["load"]),"",
 "cap05 is nominal ρ=0.5 with peak cap 300 tasks/s; uncap05, rho07 and rho09 are uncapped nominal ρ=0.5, 0.7 and 0.9. Effective load can differ after trace shaping.","",
 "## Node-count sensitivity","",""+mdtable(tables["nodes"]),"",
 "n10-ref is the 10-node ρ=0.5 uncapped reference; n20 and n40 are uncapped at nominal ρ=0.5.","",
 "## Cold-start-duration sensitivity","",""+mdtable(tables["cold"]),"",
 "measured-ref uses measured per-function cold-start durations at the capped 10-node reference. The other rows set every function's cold-start duration to 2, 5 or 10 seconds.","",
 "## State-transfer outcomes","","MB per arrived request, averaged equally over seeds. Relocated MB is separately reported as a subset.","",
 "### Load conditions","",mdtable(tables["load"],True),"",
 "### Node counts","",mdtable(tables["nodes"],True),"",
 "### Cold-start durations","",mdtable(tables["cold"],True),"",
 "The complete per-condition CSVs include P50, per-seed paired deltas, transfer totals and per-request volumes, requests, and cold-start counts: load.csv, nodes.csv, cold-start.csv. The diagnostics are in diagnostics.json. Raw simulation outputs remain in the local results directory; analysis source is output/data-analysis/hsp_sensitivity_summary.py."]
(OUT/"results.md").write_text("\n".join(md)+"\n")
print(json.dumps(diag,indent=2))
print("wrote",OUT/"results.md")
