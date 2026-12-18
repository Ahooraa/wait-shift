"""Integrity checks for the registered same-state conversion replays."""
from __future__ import annotations

import hashlib
import json


def signature(observed_state):
    """Hash the observable decision state saved before any forced action."""
    payload = json.dumps(observed_state, sort_keys=True, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def check_replay(capture, branch, *, parity=False):
    """Fail closed when a branch cannot support a matched comparison."""
    for key in ("trace_row", "trace_offset_min", "arrivals_hash", "initial_layout_hash"):
        if key not in capture["scenario"] or capture["scenario"][key] != branch["scenario"].get(key):
            raise ValueError(f"scenario mismatch: {key}")
    for key in ("state_id", "event_prefix_hash", "observable_state_hash"):
        if key not in capture["decision"] or capture["decision"][key] != branch["decision"].get(key):
            raise ValueError(f"decision mismatch: {key}")
    if signature(branch["decision"]["observable_state"]) != branch["decision"]["observable_state_hash"]:
        raise ValueError("observable state does not match its saved hash")
    if capture.get("service_draw_hash") is None or capture["service_draw_hash"] != branch.get("service_draw_hash"):
        raise ValueError("keyed service draws differ")
    if branch.get("n_unfinished") != 0:
        raise ValueError("branch has unfinished workflows")
    expected_ids = capture["completed_request_ids"]
    actual_ids = branch["completed_request_ids"]
    if len(set(expected_ids)) != len(expected_ids) or len(set(actual_ids)) != len(actual_ids):
        raise ValueError("duplicate completed request IDs")
    if set(expected_ids) != set(actual_ids):
        raise ValueError("completed request IDs differ")
    if not branch.get("invariants_passed"):
        raise ValueError("simulator invariants were not verified")
    if parity:
        if capture.get("event_hash") is None or capture["event_hash"] != branch.get("event_hash"):
            raise ValueError("parity event hash differs")
        if capture.get("metrics") is None or capture["metrics"] != branch.get("metrics"):
            raise ValueError("parity summary metrics differ")
    elif branch.get("forced_action_count") != 1 or not branch.get("forced_action_feasible"):
        raise ValueError("expected exactly one feasible forced action")
