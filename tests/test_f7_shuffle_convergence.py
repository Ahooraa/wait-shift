from types import SimpleNamespace

from testbed.diag.f7_shuffle_convergence import (
    EarlyWarningObserver,
    estimate_remaining,
    measurement_quartile,
    queue_bucket,
)


def test_measurement_quartile_boundaries():
    assert measurement_quartile(59.999) is None
    assert measurement_quartile(60.0) == 0
    assert measurement_quartile(284.999) == 0
    assert measurement_quartile(285.0) == 1
    assert measurement_quartile(510.0) == 2
    assert measurement_quartile(735.0) == 3
    assert measurement_quartile(960.0) is None


def test_queue_bucket_counts_distinct_workflows_and_caps_at_three():
    assert queue_bucket(0) is None
    assert queue_bucket(1) == 1
    assert queue_bucket(2) == 2
    assert queue_bucket(3) == 3
    assert queue_bucket(20) == 3


def test_remaining_time_uses_only_past_completed_durations():
    estimate, source, n = estimate_remaining([1.0, 3.0, 5.0], 2.0, 4.0)
    assert estimate == 2.0
    assert source == "conditional_residual"
    assert n == 2

    estimate, source, n = estimate_remaining([1.0, 2.0], 4.0, 3.0)
    assert estimate == 1.5
    assert source == "past_mean_fallback"
    assert n == 2

    estimate, source, n = estimate_remaining([], 4.0, 3.0)
    assert estimate == 3.0
    assert source == "profile_mean_fallback"
    assert n == 0


def test_observer_always_returns_keep_outside_sampling_window():
    observer = EarlyWarningObserver()
    assert observer(SimpleNamespace(now=59.0), 0, 0, None, {}, []) == ([], False)
    assert observer.opportunities == 1
    assert observer.forced_action_count == 0
