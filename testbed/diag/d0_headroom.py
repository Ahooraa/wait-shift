"""Headroom diagnosis D0 (registered 17 Nov 2026 in knowledge/synthesis/learned-placement-engine.md, section 3).

How much do F6's placement and F6's sizing leave on the table on the current cells? Each arm is F6 (`frozen6`, built by testbed/sim_sweep.py exactly as
the stored cells) with one change at every re-layout: the layout is chosen by a look-ahead search over 16 candidates, each scored by `clone_score` over the next
epoch (60 s) with the TRUE future arrivals.

  orc_place  F6's counts per function are kept; candidates = F6's layout, 5 random placements of the same counts, 10 local perturbations (2, 5 or 10 swaps)
  orc_size   candidates = F6's sizing need, and 15 variants that move 1, 2 or 4 containers' worth of weight from one function to another, each placed by F6's own rule
  orc_null   F6's layout is the only candidate (it is still scored): must reproduce F6's stored event hash (check that the hook changes nothing else)

Not an upper bound: 16 candidates, greedy over 60 s, and the clone runs without the request mover (late binding does run in it).

  ~/venv-dfps/bin/python testbed/diag/d0_headroom.py check                     # orc_null on one cell against the stored F6 event hash
  ~/venv-dfps/bin/python testbed/diag/d0_headroom.py run --arms orc_place --apps 690.ml --seeds 1 --conds live [--workers N]
Output: ~/testbed-results/sim-d0/{live,rho0.7}/{app}.s{seed}.{arm}.json (with the search log under "d0").
"""
import argparse
import json
import signal
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "output" / "data-analysis"))

from dfps.controllers import queue_aware_placement      # noqa: E402
from dfps.o3s import O3SimAdjuster, clone_score, sizing_counts   # noqa: E402
from testbed import frozen_live as FL                    # noqa: E402
from testbed import sebs_scenario as S                   # noqa: E402
from testbed import sim_sweep as SW                      # noqa: E402

OUT = Path.home() / "testbed-results" / "sim-d0"
CONDS = {"live": (None, S.PEAK_TASKS_CAP), "rho0.7": (0.7, None)}         # (nominal load override, peak cap); live = the live cell (load 0.5, cap 300)
REF = {"live": "G1", "rho0.7": "G3"}                                       # stored F6 cells (frozen5_e0 = frozen6, same event hash)
APPS = ["690.ml", "660.map-reduce", "650.vid", "680.excamera"]


class D0Adjuster(O3SimAdjuster):
    MODE = None                    # "place" | "size" | "null"
    LAST = None                    # the adjuster of the current run (one run per process), so the driver can read its log

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.d0_rng = np.random.default_rng(int(k.get("seed", 0)) + 5000)
        self.d0_log, self.d0_checked = [], None
        D0Adjuster.LAST = self

    def _random_layout(self, counts, fw, ecc):
        """The same counts dropped on random nodes where the container fits (heaviest containers first, ties in random order)."""
        F = len(counts)
        for _ in range(30):
            X = np.zeros((len(ecc), F), dtype=int)
            free = ecc.astype(float).copy()
            items = np.repeat(np.arange(F), counts)
            items = items[np.lexsort((self.d0_rng.random(len(items)), -fw[items]))]
            ok = True
            for f in items:
                c = np.flatnonzero(free >= fw[f] - 1e-9)
                if not len(c):
                    ok = False
                    break
                k = int(self.d0_rng.choice(c))
                X[k, f] += 1
                free[k] -= fw[f]
            if ok:
                return X
        return None

    def _perturb(self, X0, m, fw, ecc):
        """m successful swaps (two containers of different functions on different nodes)."""
        X = X0.copy()
        N = len(X)
        done = tries = 0
        while done < m and tries < 60 * m:
            tries += 1
            k = int(self.d0_rng.integers(N))
            fs = np.flatnonzero(X[k] > 0)
            if not len(fs):
                continue
            f = int(self.d0_rng.choice(fs))
            l = int(self.d0_rng.integers(N))
            if l == k:
                continue
            load = X @ fw
            gs = [g for g in np.flatnonzero(X[l] > 0) if g != f]
            if not gs:
                continue
            g = int(self.d0_rng.choice(gs))
            if load[k] - fw[f] + fw[g] > ecc[k] + 1e-9 or load[l] - fw[g] + fw[f] > ecc[l] + 1e-9:
                continue
            X[k, f] -= 1
            X[l, f] += 1
            X[l, g] -= 1
            X[k, g] += 1
            done += 1
        return X

    def _alts_place(self, sim, bot):
        sc = sim.sc
        fw, ecc = np.asarray(sc.fw, dtype=float), np.asarray(sc.ecc, dtype=float)
        counts = bot.sum(axis=0).astype(int)
        out = []
        for _ in range(5):
            X = self._random_layout(counts, fw, ecc)
            if X is not None:
                out.append(("random", X))
        for m in (2, 2, 2, 5, 5, 5, 10, 10, 10, 10):
            out.append((f"swap{m}", self._perturb(bot, m, fw, ecc)))
        return out

    def _alts_size(self, sim, bot, lam_f):
        sc = sim.sc
        fw = np.asarray(sc.fw, dtype=float)
        mu = np.array([f.exec_time for f in sc.functions])
        demand = lam_f * mu
        need = sizing_counts(sc, demand, self.util_cap, bool(self.churn.get("elastic")))
        rates = np.maximum(self.forecast(sim)[1], 1e-9)

        def place(n):
            kw = self.place_kwargs(sim)
            kw.pop("qaware", None)
            kw.pop("elastic_qaware", None)
            return queue_aware_placement(sc, rates=rates, counts=np.asarray(n, dtype=int), cur=sim.cnt.T, busy=demand, **kw)

        if not np.array_equal(place(need), bot):
            raise RuntimeError('Size search does not reproduce the F6 proposal')
        self.d0_checked = True
        S_ = float(sc.ecc.sum())
        F = len(need)
        out = []
        for i in range(15):
            c = (1, 2, 4)[i % 3]
            src = [a for a in range(F) if need[a] - c >= 1]
            if not src:
                continue
            a = int(self.d0_rng.choice(src))
            if i % 2 == 0:
                per = np.where(np.arange(F) == a, -np.inf, demand / np.maximum(need, 1))
                b = int(np.argmax(per))
            else:
                b = int(self.d0_rng.choice([x for x in range(F) if x != a]))
            n = need.copy()
            n[a] -= c
            n[b] += int(np.floor(c * fw[a] / fw[b] + 1e-9))
            if n[b] == need[b]:
                continue
            if float(n @ fw) > S_ + 1e-9:
                continue
            out.append((f"size{c}", place(n)))
        return out

    # ------------------------------------------------------------------ the hook: F6's candidate step, then the search
    def candidates(self, sim):
        names, cands, lam_f, n_local = super().candidates(sim)
        if self.MODE is None or self.cand_mode != "nosim":
            return names, cands, lam_f, n_local
        t0 = time.perf_counter()
        cur, bot = cands[0], cands[1]
        alts = [] if self.MODE == "null" else self._alts_place(sim, bot) if self.MODE == "place" else self._alts_size(sim, bot, lam_f)
        uniq, kinds = [bot], ["f6"]
        for kind, X in alts:
            if not any((X == U).all() for U in uniq):
                uniq.append(X)
                kinds.append(kind)
        scores = [clone_score(sim, X, self.epoch, fc=None) for X in uniq]       # fc=None: the clone keeps the TRUE upcoming arrivals
        b = int(np.argmin(scores))
        if self.MODE == 'place' and not np.array_equal(uniq[b].sum(axis=0), bot.sum(axis=0)):
            raise RuntimeError('Placement search changed the F6 container counts')
        self.d0_log.append(dict(t=round(sim.now, 3), n=len(uniq), best=kinds[b], f6_score=scores[0], best_score=scores[b],
                                counts_changed=int(np.abs(uniq[b].sum(axis=0) - bot.sum(axis=0)).sum()), wall_s=time.perf_counter() - t0))
        return names, [cur, uniq[b]], lam_f, n_local


def adjuster_class(mode):
    return type(f"D0_{mode}", (D0Adjuster,), {"MODE": mode})


def cell_timeout(signum, frame):
    raise TimeoutError('D0 cell exceeded the registered three-hour wall-time limit')


def one(job):
    arm, app, seed, cond = job
    signal.signal(signal.SIGALRM, cell_timeout)
    signal.alarm(3 * 60 * 60)
    original = FL.O3SimAdjuster
    FL.O3SimAdjuster = adjuster_class({"orc_place": "place", "orc_size": "size", "orc_null": "null"}[arm])
    rho, cap = CONDS[cond]
    try:
        out = SW.one(("frozen6", app, seed, 10, "memory", rho, cap, None, 1.0))
        adj = D0Adjuster.LAST
    finally:
        signal.alarm(0)
        FL.O3SimAdjuster = original
        D0Adjuster.LAST = None
    out["arm"], out["d0_cond"] = arm, cond
    out["d0"] = dict(mode=adj.MODE, f6_reproduced=adj.d0_checked, log=adj.d0_log)
    return out


def path(root, cond, app, seed, arm):
    return root / cond / f"{app}.s{seed}.{arm}.json"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["check", "run"])
    ap.add_argument("--arms", default="orc_place,orc_size")
    ap.add_argument("--apps", default=",".join(APPS))
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--conds", default="live,rho0.7")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument('--out', type=Path, default=OUT)
    ap.add_argument('--reference-root', type=Path, default=Path.home() / 'testbed-results' / 'sim-event')
    a = ap.parse_args()
    if any(seed not in {'1', '2', '3'} for seed in a.seeds.split(',')):
        ap.error('D0 uses development seeds 1–3 only')
    if a.cmd == "check":
        jobs = [("orc_null", "690.ml", 1, "live"), ("orc_null", "650.vid", 1, "rho0.7")]
    else:
        jobs = [(arm, app, int(s), c) for c in a.conds.split(",") for app in a.apps.split(",") for s in a.seeds.split(",") for arm in a.arms.split(",")]
        jobs = [j for j in jobs if not path(a.out, j[3], j[1], j[2], j[0]).exists()]
    print(f"{len(jobs)} runs, {a.workers} workers", flush=True)
    failed = False
    with ProcessPoolExecutor(a.workers) as ex:
        futs = {ex.submit(one, j): j for j in jobs}
        for fu in as_completed(futs):
            arm, app, seed, cond = j = futs[fu]
            try:
                r = fu.result()
            except Exception as e:                       # noqa: BLE001
                print(f"FAILED {j}: {e}", flush=True)
                failed = True
                continue
            ref = json.loads((a.reference_root / REF[cond] / f"{app}.s{seed}.frozen5_e0.json").read_text())
            for key in ("rho_nominal", "rho_effective", "peak_tasks_cap", "n_nodes", "n_arrived"):
                if key in ref and ref[key] != r[key]:
                    raise ValueError(f"Reference cell differs on {key}: {j}")
            lg = r["d0"]["log"]
            msg = (f"{cond} {app} s{seed} {arm}: P99 {r['p99_makespan']:.3f} (F6 {ref['p99_makespan']:.3f}, ratio {r['p99_makespan'] / ref['p99_makespan']:.3f}), "
                   f"avg {r['avg_makespan']:.3f} (F6 {ref['avg_makespan']:.3f}), {len(lg)} searches, F6 kept {sum(x['best'] == 'f6' for x in lg)}, "
                   f"search {sum(x['wall_s'] for x in lg):.0f} s, run {r['wall_s']} s")
            if a.cmd == "check":
                same = r["event_hash"] == ref["event_hash"] and bool(lg)
                failed |= not same
                print(("SAME " if same else "DIFFERENT ") + f"event hash: {r['event_hash']} vs stored {ref['event_hash']}; " + msg, flush=True)
                continue
            p = path(a.out, cond, app, seed, arm)
            p.parent.mkdir(parents=True, exist_ok=True)
            tmp = p.with_suffix(".tmp")
            tmp.write_text(json.dumps(r, indent=1))
            tmp.replace(p)
            print("done " + msg + f"; F6 layout reproduced by the size search: {r['d0']['f6_reproduced']}", flush=True)

    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
