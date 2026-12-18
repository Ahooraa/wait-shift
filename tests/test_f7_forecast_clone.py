import heapq
from unittest.mock import patch

import numpy as np

from dfps import o3s
from dfps.root_routing import queue_aware_roots
from dfps.sim import Sim
from testbed.diag.host1_outcome_labels import init_sim


def test_f7_clone_hides_future_and_runs_controller_and_late_binding():
    sim, adj = init_sim('650.vid', 427, 'high')
    assert sim.dispatcher is queue_aware_roots and sim.late_bind
    while sim.events and sim.events[0][0] < 16:
        t, _, kind, a, b, c = heapq.heappop(sim.events)
        sim.now = t
        getattr(sim, '_ev_' + kind)(a, b, c)
    now = sim.now
    past = [a for a in sim.sc.arrivals if now - 12 <= a[0] < now]
    assert past
    fc = [(t + shift, w, k) for shift in (12, 24, 36, 48, 60, 72)
          for t, w, k in past if now <= t + shift < now + 65]
    original_score = o3s._score_clone
    original_late = Sim._late_bind
    observations = []

    def late(s, *args):
        if s is not sim:
            observations[-1]['late'] += 1
        return original_late(s, *args)

    def capture(c, *args, **kwargs):
        row = {'arrivals': list(c.sc.arrivals), 'late': 0, 'adjust_before': len(c.adjust_ms),
               'log_before': len(c.adjuster.log)}
        observations.append(row)
        assert c.sc is not sim.sc and c.adjuster is not adj
        value = original_score(c, *args, **kwargs)
        row['adjust'] = len(c.adjust_ms) - row['adjust_before']
        row['relayout'] = len(c.adjuster.log) - row['log_before']
        return value

    expected = sorted([a for a in sim.sc.arrivals if a[0] < now] + fc)
    original_arrivals = sim.sc.arrivals
    original_events = sim.events
    with patch.object(o3s, '_score_clone', capture), patch.object(Sim, '_late_bind', late):
        score1 = o3s.clone_score(sim, sim.cnt.T.copy(), 65, fc=fc, run_adjuster=True)
        sim.sc.arrivals = [a for a in original_arrivals if a[0] < now] + [(now + 0.01, 0, 0)]
        try:
            score2 = o3s.clone_score(sim, sim.cnt.T.copy(), 65, fc=fc, run_adjuster=True)
        finally:
            sim.sc.arrivals = original_arrivals
    assert sim.events is original_events
    assert all(x['arrivals'] == expected and x['adjust'] > 0 and x['relayout'] > 0 and x['late'] > 0 for x in observations)
    assert np.isclose(score1, score2, rtol=0, atol=1e-9)
