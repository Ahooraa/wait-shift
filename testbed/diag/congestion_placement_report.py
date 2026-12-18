from testbed.diag.congestion_placement_headroom import *

def report():
    specification = verify()
    rows = []
    for case in specification["cases"]:
        app, seed = case["app"], case["seed"]
        results = {arm: read(OUT / f"{app}.s{seed}.d{case['decision']}.{arm}.json") for arm in ARMS}
        archived = read(bank_path(case))["outcomes"][0]
        native = results["native"]
        require(native["metrics"]["event_hash"] == archived["metrics"]["event_hash"] and
                native["metrics"]["p99_makespan"] == archived["metrics"]["p99_makespan"] and
                native["metrics"]["n_completed"] == archived["metrics"]["n_completed"],
                "F7 archive parity failed")
        require(all(r["hashes"] == native["hashes"] for r in results.values()),
                "Matched arrival, cohort or draw hashes failed")
        require(all(r["counts"] == native["counts"] and
                    r["metrics"]["n_completed"] == native["metrics"]["n_completed"] and
                    r["metrics"]["n_unfinished"] == 0 for r in results.values()),
                "Applied counts or completed cohorts differ")
        f7, simple = (results[name]["metrics"]["p99_makespan"]
                      for name in ("native", "simple"))
        different = {name: r for name, r in results.items()
                     if name in EXTRA and r["layout_sha256"] != results["simple"]["layout_sha256"]}
        best = min(different, key=lambda name: different[name]["metrics"]["p99_makespan"]) if different else None
        best_p99 = different[best]["metrics"]["p99_makespan"] if best else None
        qualifies = bool(best is not None and best_p99 <= .98 * min(f7, simple))
        rows.append(dict(**case, bank_size=native["bank_size"],
             distinct_independent_layouts=len({r["layout_sha256"] for name,r in results.items() if name != "native"}),
             p99_s={name: r["metrics"]["p99_makespan"] for name,r in results.items()},
             moves={name: r["metrics"]["n_moved"] for name,r in results.items()},
             cross_host_mb_per_completion={name: r["resources"]["cross_host_mb"] /
                    r["metrics"]["n_completed"] for name,r in results.items()},
             best_extra=best, best_extra_delta_vs_f7_pct=None if best is None else 100*(best_p99/f7-1),
             best_extra_delta_vs_simple_pct=None if best is None else 100*(best_p99/simple-1),
             qualifies=qualifies,
             harms_vs_f7=[name for name,r in results.items() if name != "native" and
                          r["metrics"]["p99_makespan"] >= 1.02*f7]))
    summary = {}
    for app in APPS:
        subset = [r for r in rows if r["app"] == app]
        wins = [r for r in subset if r["qualifies"] and r["congested"]]
        summary[app] = dict(qualifying_rows=len(wins),
                            demand_levels=sorted({r["demand"] for r in wins}),
                            qualifies=bool(len(wins) >= 2))
    decision = "advance_to_training_design" if any(v["qualifies"] for v in summary.values()) else "stop_candidate_family"
    output = dict(rows=rows, summary=summary, decision=decision,
                  execution=read(OUT / "execution.json"),
                  total_cpu_s=sum(read(OUT / f"{r['app']}.s{r['seed']}.d{r['decision']}.{arm}.json")["cpu_s"]
                                  for r in rows for arm in ARMS))
    write(OUT / "report.json", output)
    print("Decision", decision, "qualified", {app: v["qualifying_rows"] for app,v in summary.items()})


if __name__ == "__main__":
    report()
