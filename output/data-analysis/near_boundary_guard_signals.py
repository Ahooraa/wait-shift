"""Describe observable differences between saved Ridge wins and harms."""
from __future__ import annotations

import hashlib
import json
from statistics import median

from near_boundary_within_state_ranking import DATA, NEAR, layout_key

RANKING = NEAR / "within-state-ranking.json"
OUT = NEAR / "guard-signals.json"
HASH_KEYS = ("arrival_hash", "cohort_hash", "service_draw_hash")
# MapReduce unrolls as split, three maps, shuffle, and five reduces.
STAGE_TASK = {"split": 0, "map": 1, "shuffle": 4, "reduce": 5}


def read_json(path):
    return json.loads(path.read_text())


def transition_size(current, proposed):
    changes = [new - old for row, proposal in zip(current, proposed)
               for old, new in zip(row, proposal)]
    return max(sum(max(0, d) for d in changes), sum(max(0, -d) for d in changes))


def features(obs, target, candidate):
    current = obs["current_layout"]
    queues = obs["queues"]
    runtimes = [function[0] for function in obs["functions"]]
    hosts = obs["node_to_machine"]
    busy = [[0] * len(runtimes) for _ in current]
    for node, containers in enumerate(obs["containers"]):
        for function, state, *_ in containers:
            busy[node][function] += state == 2

    def pressure(layout, include_busy):
        return sum(
            runtimes[f] * (q + include_busy * busy[n][f]) / (1 + layout[n][f])
            for n, queue in enumerate(queues) for f, q in enumerate(queue)
        )

    def host_totals(layout, f):
        return [sum(row[f] for row, h in zip(layout, hosts) if h == host)
                for host in sorted(set(hosts))]

    f7_changes = transition_size(current, target)
    candidate_changes = transition_size(current, candidate)
    values = {
        "queued_tasks": sum(map(sum, queues)),
        "busy_replicas": sum(map(sum, busy)),
        "queued_work_pressure_delta": pressure(candidate, False) - pressure(target, False),
        "queued_busy_pressure_delta": pressure(candidate, True) - pressure(target, True),
        "f7_changes": f7_changes,
        "candidate_changes": candidate_changes,
        "extra_changes_vs_f7": candidate_changes - f7_changes,
    }
    by_stage = {}
    workflow = obs["workflows"][0]["functions"]
    for stage, task in STAGE_TASK.items():
        f = workflow[task]
        base, selected = host_totals(target, f), host_totals(candidate, f)
        if sum(base) != sum(selected) or not sum(base):
            raise ValueError(f"Unmatched or zero counts for {stage}")
        base_nodes = sum(row[f] > 0 for row in target)
        candidate_nodes = sum(row[f] > 0 for row in candidate)
        row = {
            "replicas": sum(base),
            "f7_nodes": base_nodes,
            "candidate_nodes": candidate_nodes,
            "f7_host_counts": base,
            "candidate_host_counts": selected,
            "queued_tasks": sum(q[f] for q in queues),
            "busy_replicas": sum(b[f] for b in busy),
        }
        for label, value in {
            "node_coverage_loss": base_nodes - candidate_nodes,
            "host_coverage_loss": sum(x > 0 for x in base) - sum(x > 0 for x in selected),
            "largest_host_share_delta_pp": 100 * (max(selected) - max(base)) / sum(base),
        }.items():
            values[f"{stage}_{label}"] = value
        by_stage[stage] = row
    def overlap(upstream, downstream, key):
        left = by_stage[upstream][key]
        right = by_stage[downstream][key]
        return sum(a * b for a, b in zip(left, right)) / (sum(left) * sum(right))

    for upstream, downstream in (("map", "shuffle"), ("shuffle", "reduce")):
        values[f"{upstream}_{downstream}_same_host_delta_pp"] = 100 * (
            overlap(upstream, downstream, "candidate_host_counts")
            - overlap(upstream, downstream, "f7_host_counts"))
    return values, by_stage


def capture(state):
    seed, decision = state["seed"], state["decision"]
    cell = f"{state['app']}.s{seed}.d{decision}"
    bank_file = read_json(DATA / "training" / f"{cell}.json")
    bank = bank_file["bank"]
    obs = bank["observation"]
    base = next(x for x in bank_file["outcomes"] if x["candidate_id"] == 0)
    parity = read_json(NEAR / "parity" / f"{cell}.json")
    pick = state["metrics"]["ridge_loro"]
    match = [rec for arm in ("f7_start", "one_random_start")
             for rec in read_json(NEAR / "step3" / f"{cell}.{arm}.json")["records"]
             if layout_key(rec["layout"]) == pick["chosen_layout_hash"]]
    if len(match) != 1:
        raise ValueError(f"Expected one saved layout match: {cell}")
    chosen = match[0]
    if (bank["provenance"]["split"] != "training"
            or bank["provenance"]["trace_row"] != state["trace_row"]
            or bank["decision_number"] != decision
            or parity["layout"] != bank["target"]
            or parity["metrics"]["event_hash"] != base["metrics"]["event_hash"]
            or parity["p99_s"] != state["baseline_p99_s"]
            or parity["p99_s"] != base["metrics"]["p99_makespan"]
            or chosen["p99_s"] != pick["chosen_p99_s"]
            or any(chosen["hashes"][key] != parity["hashes"][key]
                   or parity["hashes"][key] != state["matched_hashes"][key] for key in HASH_KEYS)):
        raise ValueError(f"Saved outcome or matched input differs: {cell}")
    delta = 100 * (chosen["p99_s"] / parity["p99_s"] - 1)
    if abs(delta - pick["chosen_delta_vs_f7_pct"]) > 1e-10:
        raise ValueError(f"Saved delta differs: {cell}")
    values, stages = features(obs, bank["target"], chosen["layout"])
    return {
        "seed": seed, "source_row": state["trace_row"], "decision": decision,
        "decision_s": obs["time"], "demand": state["demand"],
        "outcome": "win" if delta <= -2 else "harm", "p99_change_pct": delta,
        "f7_p99_s": parity["p99_s"], "selected_p99_s": chosen["p99_s"],
        "candidate_layout_hash": pick["chosen_layout_hash"],
        "features": values, "stages": stages,
    }


def describe(wins, harms, key):
    # Positive feature values are the putative direction of harm.
    left = [r["features"][key] for r in wins]
    right = [r["features"][key] for r in harms]
    tolerance = 1e-12
    auc = (sum(1 if h > w + tolerance else 0 if h < w - tolerance else .5
               for w in left for h in right) / (len(left) * len(right))) if left and right else None
    return {
        "win_median": median(left) if left else None, "harm_median": median(right) if right else None,
        "win_range": [min(left), max(left)] if left else None,
        "harm_range": [min(right), max(right)] if right else None,
        "harm_auc": auc,
    }


def summarize(rows):
    wins = [r for r in rows if r["outcome"] == "win"]
    harms = [r for r in rows if r["outcome"] == "harm"]
    sources = sorted({r["source_row"] for r in rows})
    statistics = {}
    for key in rows[0]["features"]:
        stats = describe(wins, harms, key)
        sensitivity = [
            describe([r for r in wins if r["source_row"] != source],
                     [r for r in harms if r["source_row"] != source], key)["harm_auc"]
            for source in sources
        ]
        defined = [x for x in sensitivity if x is not None]
        stats["omit_one_source_auc_range"] = [min(defined), max(defined)] if defined else None
        statistics[key] = stats
    return {
        "wins": len(wins), "harms": len(harms), "source_rows": len(sources),
        "win_rows": len({r["source_row"] for r in wins}),
        "harm_rows": len({r["source_row"] for r in harms}),
        "single_host_shuffle": {
            outcome: sum(sum(count > 0 for count in r["stages"]["shuffle"]["candidate_host_counts"]) == 1
                         for r in group)
            for outcome, group in (("wins", wins), ("harms", harms))
        },
        "features": statistics,
    }


def main():
    states = read_json(RANKING)["per_state"]
    rows = [capture(s) for s in states if abs(s["metrics"]["ridge_loro"]["chosen_delta_vs_f7_pct"]) >= 2]
    all_states = summarize(rows)
    if (all_states["wins"], all_states["harms"]) != (7, 8):
        raise ValueError("Expected the seven material wins and eight material harms")
    result = {
        "scope": "Saved MapReduce Ridge choices with |P99 change| >= 2%; retrospective only.",
        "ranking_sha256": hashlib.sha256(RANKING.read_bytes()).hexdigest(),
        "all_material_cases": all_states,
        "first_relayout_only": summarize([r for r in rows if r["decision"] == 1]),
        "first_relayout_by_demand": {
            demand: summarize([r for r in rows if r["decision"] == 1 and r["demand"] == demand])
            for demand in ("medium", "high")
        },
        "cases": rows,
    }
    OUT.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
