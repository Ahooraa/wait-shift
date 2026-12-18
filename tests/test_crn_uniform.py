"""testbed.sebs_scenario.crn_uniform must equal numpy's default_rng([seed, req, task]).random() bit for bit (15 Nov 2026)."""
import random

import numpy as np

from testbed.sebs_scenario import crn_uniform


def test_crn_uniform_matches_numpy():
    r = random.Random(7)
    keys = [(r.randrange(0, 5000), r.randrange(0, 5_000_000), r.randrange(0, 400)) for _ in range(5000)]
    keys += [(0, 0, 0), (1, 0, 1), (7, 1, 0), (2**32 - 1,) * 3, (5, 2**32, 3), (5, 3, 2**32), (2**40, 1, 1)]
    for k in keys:
        assert crn_uniform(*k) == np.random.default_rng(list(k)).random(), k


def test_forecast_sampler_reuses_exact_task_durations():
    from testbed.sebs_scenario import CrnSampler

    sampler = CrnSampler([np.linspace(0.1, 0.9, 101), np.linspace(2., 3., 101)], 9)
    forecast = sampler.forecast_bank_sampler()
    keys = [(0, 8, 2), (1, 8, 2), (1, 9, 2), (1, 9, 3)]
    for _ in range(2):
        for key in keys:
            assert forecast.for_run(*key) == sampler.for_run(*key)
    assert forecast.for_run.cache_info().hits == len(keys)
