"""One-time frozen graph/set router counterfactual evaluation on reserved seeds."""
import json
import sys
import argparse
from pathlib import Path

import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from dfps.root_routing import queue_aware_roots
from dfps.solution import IDLE
from testbed import frozen_live
from testbed.diag.host1_outcome_labels import digest_arrivals
from testbed.diag.host1_routing_headroom import scenario
from testbed.diag.router_counterfactual_labels import run as run_counterfactual
from testbed.diag.train_transformer_router import RouterRanker

OUT = ROOT / "results/host-network/transformer-router-v1"
EVAL = OUT / "evaluation"
APPS = ("690.ml", "660.map-reduce")
KINDS = ("root", "single_parent_late_bind")
PER_STRATUM = 2
MIN_GAP_S = 30.0
THRESHOLD = 0.5


def capture_eval(app, seed, training_seeds, eval_seeds):
    if seed not in eval_seeds or seed in training_seeds:
        raise ValueError("capture is restricted to reserved evaluation seeds")
    dest = EVAL / "snapshots"
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / f"{app}.s{seed}.jsonl"
    meta_path = dest / f"{app}.s{seed}.meta.json"
    if target.exists() or meta_path.exists():
        raise RuntimeError(f"refusing to overwrite frozen-evaluation inputs: {app}/{seed}")

    class Capture:
        def __init__(self):
            self.rows = {"root": [], "late_bind": []}
            self.seen = {"root": 0, "late_bind": 0}

        def add(self, kind, row):
            self.seen[kind] += 1
            self.rows[kind].append(row)

    def features(sim, f, source, size, nodes, chosen):
        out = []
        for k in map(int, nodes):
            ins = sim.inst[k][f]
            idle = sum(i.state == IDLE and i.run is None for i in ins)
            busy = sum(i.state != IDLE for i in ins)
            out.append({"node": k, "is_f7_choice": k == chosen,
                        "queue": len(sim.queue[k][f]), "replicas": int(sim.cnt[f, k]),
                        "idle": idle, "busy_or_cold": busy,
                        "free_weight": float(sim.sc.ecc[k] - sim.weighted_used(k)),
                        "free_storage": float(sim.esc[k] - sim.storage_used[k]),
                        "transfer_s": float(sim.net.stt(size, source, k))})
        return out

    sc, sampler, x0 = scenario(app, seed)
    capture = Capture()
    original_roots = frozen_live.queue_aware_roots

    def roots(sim, req):
        plan = original_roots(sim, req)
        if plan is None:
            return None
        free = np.array(sim.esc - sim.storage_used, copy=True)
        for task, node in plan.items():
            free[node] -= req.wf.input_total(task)
        for task in req.wf.roots:
            f = req.wf.ft[task]
            size = req.wf.input_total(task)
            old = plan[task]
            free[old] += size
            nodes = np.flatnonzero((sim.cnt[f] > 0) & (free >= size - 1e-9))
            capture.add("root", {"app": app, "seed": seed, "kind": "root",
                "request": int(req.id), "task": int(task), "time_s": float(sim.now),
                "function": int(f), "source": int(req.origin), "input_mb": float(size),
                "chosen_node": int(old), "candidates": features(sim, f, req.origin, size, nodes, old)})
            free[old] -= size
        return plan

    frozen_live.queue_aware_roots = roots
    try:
        sim, _ = frozen_live.build(sc, x0, seed, arm="frozen7", warmup=60.0,
            duration=900.0, exec_sampler=sampler, drain_factor=600.0 / 900.0)
        original_late = sim._late_bind

        def late(req, wf, task, source):
            before = sim.storage_used.copy()
            old = {ch: int(req.plan[ch]) for ch in wf.children[task] if len(wf.parents[ch]) == 1}
            original_late(req, wf, task, source)
            free = np.array(sim.esc - before, copy=True)
            for child, old_node in old.items():
                f = wf.ft[child]
                size = wf.input_total(child)
                chosen = int(req.plan[child])
                free[old_node] += size
                nodes = np.flatnonzero((sim.cnt[f] > 0) & (free >= size - 1e-9))
                capture.add("late_bind", {"app": app, "seed": seed,
                    "kind": "single_parent_late_bind", "request": int(req.id),
                    "parent_task": int(task), "task": int(child), "time_s": float(sim.now),
                    "function": int(f), "source": int(source), "input_mb": float(size),
                    "chosen_node": chosen, "candidates": features(sim, f, source, size, nodes, chosen)})
                free[chosen] -= size

        sim._late_bind = late
        sim.track_res = True
        result = sim.run()
        sim.check_invariants()
    finally:
        frozen_live.queue_aware_roots = original_roots

    with target.open("w") as f:
        for kind in ("root", "late_bind"):
            for row in capture.rows[kind]:
                f.write(json.dumps(row, separators=(",", ":")) + "\n")
    meta = {"app": app, "seed": seed, "arrival_hash": digest_arrivals(type("ScenarioView", (), {"sc": sc})()),
        "f7_event_hash": result.get("event_hash"), "n_arrived": result.get("n_arrived"),
        "n_completed": result.get("n_completed"), "n_unfinished": result.get("n_unfinished"),
        "observed_decisions": capture.seen, "saved_examples": {k: len(v) for k, v in capture.rows.items()},
        "source_controller": "frozen7", "evaluation_seed": True}
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def select_states(manifest):
    selected = []
    for seed in manifest["evaluation_seeds"]:
        for app in APPS:
            sc, _, _ = scenario(app, int(seed))
            means = np.asarray([f.exec_time for f in sc.functions], float)
            path = EVAL / "snapshots" / f"{app}.s{seed}.jsonl"
            groups = {kind: [] for kind in KINDS}
            for line in path.open():
                row = json.loads(line)
                if row["kind"] not in groups or len(row["candidates"]) < 3:
                    continue
                scores = []
                for c in row["candidates"]:
                    wait = 0.0 if c["idle"] > c["queue"] else (c["queue"] + 1 - c["idle"]) * means[row["function"]] / max(c["replicas"], 1)
                    scores.append((c["transfer_s"] + wait, c["transfer_s"], wait, c["node"]))
                row["_predicted_scores"] = [{"node": z[3], "sum_s": z[0], "transfer_s": z[1], "wait_s": z[2]} for z in scores]
                row["_feature_spread"] = {"score_span_s": max(z[0] for z in scores)-min(z[0] for z in scores),
                    "transfer_span_s": max(z[1] for z in scores)-min(z[1] for z in scores),
                    "wait_span_s": max(z[2] for z in scores)-min(z[2] for z in scores)}
                groups[row["kind"]].append(row)
            for kind, rows in groups.items():
                rows.sort(key=lambda r: (r["_feature_spread"]["score_span_s"],
                    r["_feature_spread"]["transfer_span_s"], r["_feature_spread"]["wait_span_s"]), reverse=True)
                chosen, used = [], set()
                for row in rows:
                    ident = (row["request"], row["task"])
                    if ident in used or (chosen and min(abs(row["time_s"]-x["time_s"]) for x in chosen) < MIN_GAP_S):
                        continue
                    chosen.append(row); used.add(ident)
                    if len(chosen) == PER_STRATUM: break
                if len(chosen) != PER_STRATUM:
                    raise RuntimeError(f"insufficient registered evaluation states: {app}/{seed}/{kind}")
                for row in chosen:
                    scores = sorted(row["_predicted_scores"], key=lambda z: (z["sum_s"], z["transfer_s"], z["node"]))
                    f7 = int(row["chosen_node"])
                    order = [f7, scores[0]["node"], min(scores, key=lambda z:(z["transfer_s"],z["node"]))["node"],
                             max(scores, key=lambda z:(z["wait_s"],-z["node"]))["node"]]
                    panel = []
                    for node in order:
                        if node not in panel: panel.append(node)
                    for score in scores:
                        if score["node"] not in panel: panel.append(score["node"])
                        if len(panel) >= 4: break
                    row["outcome_candidate_nodes"] = panel
                    selected.append(row)
    if len(selected) != 16:
        raise RuntimeError(f"expected 16 held-out states, found {len(selected)}")
    path = EVAL / "selection.json"
    path.write_text(json.dumps({"selection_used_outcomes": False, "evaluation_seeds": manifest["evaluation_seeds"],
        "states": selected}, indent=2) + "\n")
    return selected


def main():
    torch.set_num_threads(1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", action="store_true", help="resume the same frozen evaluation and reuse saved panels")
    args = ap.parse_args()
    reservation = json.loads((OUT / "seed-reservation.json").read_text())
    frozen = json.loads((OUT / "prototype/frozen_manifest.json").read_text())
    if frozen["status"] != "frozen-training-prototype" or frozen["evaluation_data_opened"]:
        raise RuntimeError("checkpoint is not in the registered frozen state")
    if frozen["reserved_evaluation_seeds"] != reservation["evaluation_seeds"]:
        raise RuntimeError("reservation and frozen manifest disagree")
    if EVAL.exists() and not args.resume:
        raise RuntimeError("evaluation directory already exists; one-time evaluation will not be repeated")
    EVAL.mkdir(parents=True, exist_ok=True)
    ready = all((EVAL / "snapshots" / f"{app}.s{seed}.meta.json").exists()
                and (EVAL / "snapshots" / f"{app}.s{seed}.jsonl").exists()
                for seed in reservation["evaluation_seeds"] for app in APPS)
    if not ready:
        if (EVAL / "snapshots").exists() and any((EVAL / "snapshots").iterdir()):
            raise RuntimeError("partial F7 snapshots exist; refusing to overwrite or mix the evaluation inputs")
        for seed in reservation["evaluation_seeds"]:
            for app in APPS:
                meta = capture_eval(app, int(seed), set(reservation["training_seeds"]), set(reservation["evaluation_seeds"]))
                print(f"captured {app}.s{seed}: {meta['n_completed']}/{meta['n_arrived']} requests", flush=True)

    selection_path = EVAL / "selection.json"
    selections = json.loads(selection_path.read_text())["states"] if selection_path.exists() else select_states(reservation)
    model = RouterRanker()
    model.out[-1] = nn.Linear(model.out[-1].in_features, 3)
    model.load_state_dict(torch.load(OUT / "prototype/router_ranker.pt", map_location="cpu", weights_only=True))
    model.eval()
    reference_run = __import__("testbed.diag.host1_routing_headroom", fromlist=["scenario"]).scenario
    from testbed.diag.train_transformer_router import graph_for

    base_dir = EVAL / "baselines"
    panel_dir = EVAL / "panels"
    base_dir.mkdir(exist_ok=True); panel_dir.mkdir(exist_ok=True)
    panel_results = []
    for panel_index, row in enumerate(selections, start=1):
        panel_path = panel_dir / f"panel-{panel_index:02d}.json"
        if panel_path.exists():
            panel_results.append(json.loads(panel_path.read_text()))
            print(f"reused saved panel {panel_index}/16", flush=True)
            continue
        app, seed = row["app"], int(row["seed"])
        base_path = base_dir / f"{app}.s{seed}.json"
        if base_path.exists():
            base = json.loads(base_path.read_text())
        else:
            base = run_counterfactual(app, seed)
            meta = json.loads((EVAL / "snapshots" / f"{app}.s{seed}.meta.json").read_text())
            if base["event_hash"] != meta["f7_event_hash"] or base["arrival_hash"] != meta["arrival_hash"]:
                raise RuntimeError("held-out F7 reference mismatch; evaluation stopped")
            if base["n_unfinished"] != 0 or base["n_completed"] != base["n_arrived"]:
                raise RuntimeError("held-out reference did not complete")
            base_path.write_text(json.dumps(base, indent=2) + "\n")
        sc, _, _ = reference_run(app, seed)
        means = np.asarray([f.exec_time for f in sc.functions], float)
        features = []
        candidates_by_node = {int(c["node"]): c for c in row["candidates"]}
        nodes = [int(n) for n in row["outcome_candidate_nodes"]]
        if len(nodes) != 4 or len(set(nodes)) != 4:
            raise RuntimeError("registered evaluation panel must contain exactly four distinct nodes")
        for node in nodes:
            c = candidates_by_node[node]
            wait = 0.0 if c["idle"] > c["queue"] else (c["queue"]+1-c["idle"])*means[row["function"]]/max(c["replicas"],1)
            features.append([node/9.,np.log1p(c["queue"]),np.log1p(c["replicas"]),np.log1p(c["idle"]),
                np.log1p(c["busy_or_cold"]),np.log1p(max(0,c["free_weight"])),np.log1p(max(0,c["free_storage"])),
                np.log1p(c["transfer_s"]*1000.),float(node==row["chosen_node"])])
        funcs, edge = graph_for(app, seed)
        with torch.no_grad():
            pred = model(torch.tensor(funcs),torch.tensor(edge),int(row["function"]),torch.tensor(np.asarray(features,np.float32))).numpy()
        f7_index = nodes.index(int(row["chosen_node"]))
        prob = 1/(1+np.exp(-pred[:,2]))
        eligible = [j for j,n in enumerate(nodes) if n!=int(row["chosen_node"]) and prob[j]>=THRESHOLD]
        chosen_index = max(eligible,key=lambda j:float(prob[j])) if eligible else f7_index
        target = {k:row[k] for k in ("kind","request","task")}
        if target["kind"] == "single_parent_late_bind": target["parent_task"] = row["parent_task"]
        outcomes=[]
        candidate_dir=EVAL/"candidates"/f"panel-{panel_index:02d}"
        candidate_dir.mkdir(parents=True,exist_ok=True)
        for candidate_index,node in enumerate(nodes, start=1):
            candidate_path=candidate_dir/f"node-{node}.json"
            if candidate_path.exists():
                result=json.loads(candidate_path.read_text())
            else:
                result = base if node==int(row["chosen_node"]) else run_counterfactual(app,seed,target,node)
                if result["arrival_hash"]!=base["arrival_hash"] or result["n_completed"]!=base["n_completed"] or result["n_unfinished"]!=0:
                    raise RuntimeError("held-out paired outcome integrity failure")
                candidate_path.write_text(json.dumps(result,indent=2)+"\n")
            outcomes.append({'node':node,'mean':result['mean'],'p99':result['p99'],'event_hash':result['event_hash']})
            print(f"completed candidate {candidate_index}/{len(nodes)} for panel {panel_index}/16 ({app}.s{seed}, node {node})",flush=True)
        actual = []
        for out in outcomes:
            actual.append([float(np.log(max(out["mean"],1e-12)/max(base["mean"],1e-12))),
                           float(np.log(max(out["p99"],1e-12)/max(base["p99"],1e-12)))])
        winners=[j for j,y in enumerate(actual) if y[0]<0 and y[1]<0]
        actual_joint=[int(j in winners) for j in range(len(nodes))]
        pred_joint=[int(prob[j]>=THRESHOLD) for j in range(len(nodes))]
        chosen_result=outcomes[chosen_index]
        panel = {"app":app,"seed":seed,"decision":target,"f7_node":int(row["chosen_node"]),
            "candidate_nodes":nodes,"predicted_probabilities":prob.tolist(),"predicted_joint_class":pred_joint,
            "actual_joint_class":actual_joint,"joint_win_candidates":[nodes[j] for j in winners],
            "selected_node":nodes[chosen_index],"selected_outcome":chosen_result,"f7_outcome":base,
            "outcomes":outcomes,"selected_log_ratios":actual[chosen_index]}
        panel_path.write_text(json.dumps(panel, indent=2) + "\n")
        panel_results.append(panel)
        print(f"evaluated panel {len(panel_results)}/16: {app}.s{seed}.{target['kind']}.{target['request']}.{target['task']}", flush=True)

    labels=[x for p in panel_results for x in p["actual_joint_class"]]
    preds=[x for p in panel_results for x in p["predicted_joint_class"]]
    states_positive=[p for p in panel_results if p["joint_win_candidates"]]
    state_detect=sum(bool(p["selected_node"]!=p["f7_node"]) for p in states_positive)
    falsepos=sum(p["selected_node"]!=p["f7_node"] and not p["joint_win_candidates"] for p in panel_results)
    selected_wins=sum(p["selected_node"] in p["joint_win_candidates"] for p in panel_results)
    chosen=[p["selected_log_ratios"] for p in panel_results]
    summary={"protocol":"frozen one-time decision-state evaluation; no retraining or threshold changes",
        "evaluation_seeds":reservation["evaluation_seeds"],"states":len(panel_results),"candidate_outcomes":len(labels),
        "candidate_accuracy":float(np.mean(np.asarray(labels)==np.asarray(preds))),
        "states_with_any_joint_win":len(states_positive),"joint_win_state_detection":state_detect,
        "false_positive_state_selections":falsepos,"selected_joint_wins":selected_wins,
        "selected_alternative_count":sum(p["selected_node"]!=p["f7_node"] for p in panel_results),
        "mean_selected_to_f7_mean_ratio":float(np.mean(np.exp(np.asarray(chosen)[:,0]))),
        "mean_selected_to_f7_p99_ratio":float(np.mean(np.exp(np.asarray(chosen)[:,1]))),
        "evaluation_data_used_for_training_or_tuning":False,"closed_loop_end_to_end":False,
        "panels":panel_results}
    (EVAL/"frozen_evaluation.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps({k:v for k,v in summary.items() if k!="panels"},indent=2))


if __name__ == "__main__":
    main()
