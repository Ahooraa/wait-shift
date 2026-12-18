"""Pair forecast and true-arrival scores on the same banks, then replay in full."""
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import signal
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from dfps.o3s import clone_score
from testbed.diag.d0_headroom import CONDS, REF
from testbed.diag.hsp_explore import forecast, repack, structured_candidates, swaps
from testbed.sim_sweep import one

CASES = (("690.ml", 3), ("660.map-reduce", 1))
HORIZON = 60


def timeout(signum, frame):
    raise TimeoutError("Forecast check exceeded 30 minutes")


def verify(target, f6, sim):
    if (target.shape != f6.shape or (target < 0).any()
            or not np.array_equal(target.sum(axis=0), f6.sum(axis=0))
            or (target @ sim.sc.fw > sim.sc.ecc + 1e-9).any()):
        raise ValueError("Candidate differs in counts or violates capacity")


def run_case(app, seed, output):
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(30 * 60)
    rng = np.random.default_rng(seed + 5800)
    bank = {}
    rho, cap = CONDS["live"]
    job = ("frozen6", app, seed, 10, "memory", rho, cap, None)

    def score(sim, current, f6, rates, function_rates, actions):
        weights, capacity = sim.sc.fw, sim.sc.ecc
        proposals = [("repack", repack(f6, weights, capacity, rng))]
        proposals.extend((f"swap{n}", swaps(f6, weights, capacity, n, rng)) for n in (2, 5, 10))
        proposals.append(next(structured_candidates(sim, f6, rng, rates)))
        options = [("f6", f6)]
        for label, candidate in proposals:
            if candidate is not None and not any(np.array_equal(candidate, x) for _, x in options):
                verify(candidate, f6, sim)
                options.append((label, candidate))
        past = forecast(sim)
        rows = [dict(kind=label, layout=x.tolist(), forecast=clone_score(sim, x, HORIZON, fc=past),
                     true=clone_score(sim, x, HORIZON, fc=None)) for label, x in options]
        if not all(np.isfinite([r["forecast"], r["true"]]).all() for r in rows):
            raise ValueError("Non-finite scores")
        bank[sim.now] = rows
        print(f"{app} re-layout {sim.now:g}: scored {len(rows)} layouts both ways", flush=True)

    ref = (Path.home() / "testbed-results" / "sim-event" / REF["live"]
           / f"{app}.s{seed}.frozen5_e0.json")
    expected = json.loads(ref.read_text())
    bank_path = output / f"{app}.s{seed}.bank.json"
    report_path = output / f"{app}.s{seed}.report.json"
    if report_path.exists():
        report = json.loads(report_path.read_text())
        signal.alarm(0)
        return report
    if bank_path.exists():
        # The bank is published only after the recorded trajectory matches F6.
        bank = {float(t): rows for t, rows in json.loads(bank_path.read_text()).items()}
        baseline = expected
    else:
        baseline = one(job, placement_recorder=score)
        if baseline["event_hash"] != expected["event_hash"]:
            raise ValueError("Candidate bank collection changed F6")
        pending = bank_path.with_suffix(".part")
        pending.write_text(json.dumps(bank, allow_nan=False, indent=2))
        pending.replace(bank_path)
    if len(bank) != expected["relayout"]["scheduled"]:
        raise ValueError("Incomplete F6 bank")
    winners = {t: {mode: min(range(len(rows)), key=lambda i: rows[i][mode])
                   for mode in ("forecast", "true")} for t, rows in bank.items()}

    def replay(mode):
        seen = set()

        def policy(sim, f6):
            if sim.now not in bank and sim.now >= sim.duration:
                return f6
            choice = np.asarray(bank[sim.now][winners[sim.now][mode]]["layout"])
            verify(choice, np.asarray(bank[sim.now][0]["layout"]), sim)
            seen.add(sim.now)
            return choice

        result = one(job, placement_policy=policy)
        if seen != bank.keys() or result["n_arrived"] != baseline["n_arrived"]:
            raise ValueError("Replay did not cover the same re-layouts and arrivals")
        return result

    def relative(values, references):
        return 100 * float(np.mean([(v - r) / max(1., r) for v, r in zip(values, references, strict=True)]))

    true_best = [rows[winners[t]["true"]]["true"] for t, rows in bank.items()]
    forecast_true = [rows[winners[t]["forecast"]]["true"] for t, rows in bank.items()]
    base_true = [rows[0]["true"] for rows in bank.values()]
    report = dict(
        app=app, seed=seed, snapshots=len(bank), candidates=sum(map(len, bank.values())),
        winner_agreement=sum(w["true"] == w["forecast"] for w in winners.values()),
        selected_alternatives={mode: sum(w[mode] != 0 for w in winners.values()) for mode in ("forecast", "true")},
        true_score_regret_pct=relative(forecast_true, true_best),
        forecast_choices_true_score_change_pct=relative(forecast_true, base_true),
        true_choices_true_score_change_pct=relative(true_best, base_true),
        full_runs=dict(f6=baseline, forecast=replay("forecast"), true=replay("true")),
    )
    report_path.write_text(json.dumps(report, indent=2, allow_nan=False))
    signal.alarm(0)
    return report


def main():
    output = Path(sys.argv[1])
    output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        work = [pool.submit(run_case, app, seed, output) for app, seed in CASES]
        for task in work:
            result = task.result()
            print({k: v for k, v in result.items() if k != "full_runs"}, flush=True)


if __name__ == "__main__":
    main()
