"""Run plain/instrumented native-F7 parity only for a reserved readiness manifest."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from testbed.diag.capture_readiness_forecast import (  # noqa: E402
    _f7_execution_hashes, _implementation_hashes, _run_native, _runtime_info,
    _scenario_input_hashes, load_manifest,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest, manifest_hash = load_manifest(args.manifest)
    freeze = {"manifest_sha256": manifest_hash, "f7_sha256": _f7_execution_hashes(),
              "capture_sha256": _implementation_hashes(),
              "input_sha256": _scenario_input_hashes(), "runtime": _runtime_info()}
    args.output.mkdir(parents=True, exist_ok=True)
    keys = ("arrival_hash", "initial_layout_sha256", "keyed_draw_sha256", "event_hash",
            "metrics", "request_makespans_s", "complete_request_ids", "complete_request_ids_sha256")
    for entry in manifest["entries"]:
        path = args.output / f"{entry['app']}.s{entry['seed']}.json"
        if path.exists():
            prior = json.loads(path.read_text())
            if prior["freeze"] != freeze:
                raise ValueError(f"Existing parity record has a different freeze: {path}")
            continue
        plain = _run_native(entry, False)
        observed = _run_native(entry, True)
        checks = {key: plain[key] == observed[key] for key in keys}
        checks["readiness_coverage"] = (observed["n_expected_readiness_events"] ==
                                        observed["n_observed_readiness_events"])
        checks["complete_horizon"] = bool(observed["decisions"])
        row = {"entry": entry, "freeze": freeze, "checks": checks,
               "plain_wall_s": plain["wall_s"], "observed_wall_s": observed["wall_s"],
               "decision_count": len(observed["decisions"]),
               "expected_readiness_events": observed["n_expected_readiness_events"],
               "observed_readiness_events": observed["n_observed_readiness_events"]}
        tmp = path.with_suffix(".part")
        tmp.write_text(json.dumps(row, indent=2) + "\n")
        tmp.replace(path)
        print(f"{entry['app']} {entry['seed']}: {'PASS' if all(checks.values()) else 'FAIL'} {checks}", flush=True)
        if not all(checks.values()):
            raise RuntimeError(f"Parity failed: {path}")


if __name__ == "__main__":
    main()
