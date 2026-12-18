"""Verify and summarize the frozen one-decision pilot."""
from collections import Counter
import json
import numpy as np
from testbed.diag.independent_placement_pilot import OUT, SOURCE, APPS, SEEDS, ARMS, read, verify, digest, require, write


def main():
    spec = verify()
    records = []
    for case in spec["cases"]:
        app, seed = case["app"], case["seed"]
        archived = read(SOURCE / f"{app}.s{seed}.d1.json")["outcomes"][0]
        base = archived["metrics"]
        cells = {arm: read(OUT / f"{app}.s{seed}.{arm}.json") for arm in ARMS}
        if seed == SEEDS[0]:
            native = read(OUT / f"{app}.s{seed}.native.json")
            require(all(native["result"]["metrics"].get(k) == v for k,v in base.items()
                        if k != "adjust_ms_p95"), "Native metrics mismatch " + app)
            require(native["result"]["metrics"]["event_hash"] == base["event_hash"], "Native event mismatch")
        h = [c["hashes"] for c in cells.values()]
        require(all(v == h[0] for v in h), "Hash mismatch " + str(case))
        require(all(c["counts"] == cells["anchor"]["counts"] for c in cells.values()), "Counts differ")
        require(all(c["applied"]["counts"] == c["counts"] for c in cells.values()), "Applied count mismatch")
        require(all(c["result"]["metrics"]["n_completed"] == base["n_completed"] and
                    c["result"]["metrics"]["n_unfinished"] == 0 for c in cells.values()), "Cohort mismatch")
        require(all(c["freeze"] == digest(OUT / "freeze.json") for c in cells.values()), "Freeze mismatch")
        native_counts = np.asarray(read(SOURCE / f"{app}.s{seed}.d1.json")["bank"]["target"]).sum(0)
        record = dict(**case, native_counts=native_counts.tolist(), independent_counts=cells["anchor"]["counts"],
                      same_counts_as_native=bool(np.array_equal(native_counts, cells["anchor"]["counts"])),
                      native_p99=base["p99_makespan"], arms={})
        for arm,c in cells.items():
            m = c["result"]["metrics"]
            r = c["result"]["resources"]
            record["arms"][arm] = dict(p99=m["p99_makespan"], change_pct=100*(m["p99_makespan"]/base["p99_makespan"]-1),
                completed=m["n_completed"], moves=m["n_moved"], cross_host_mb=r.get("cross_host_mb"),
                choice=c["choice"], layouts=c["layouts"], cpu_s=c["cpu_s"], wall_s=c["wall_s"])
        records.append(record)
    summary = {}
    for app in APPS:
        rows = [r for r in records if r["app"] == app]
        summary[app] = {}
        for arm in ARMS:
            d = np.array([r["arms"][arm]["change_pct"] for r in rows])
            summary[app][arm] = dict(wins=int(sum(d <= -2)), harms=int(sum(d >= 2)),
                geometric_change_pct=float(100*(np.exp(np.log1p(d/100).mean())-1)),
                p99_s=[r["arms"][arm]["p99"] for r in rows])
    out = dict(freeze=digest(OUT / "freeze.json"), records=records, summary=summary,
               gate="advance" if any(v["wins"] >= 2 for d in summary.values() for v in d.values()) else "stop",
               cpu_s=sum(a["cpu_s"] for r in records for a in r["arms"].values()))
    write(OUT / "report.json", out)
    print(json.dumps(summary, indent=2))
    print("gate",out["gate"],"CPU seconds excluding native checks",out["cpu_s"])


if __name__ == "__main__":
    main()
