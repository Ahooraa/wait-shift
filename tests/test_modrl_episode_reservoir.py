from types import SimpleNamespace

import numpy as np

from dfps.modrl_router import ModRLGraphSetScorer


def _collector(*, seed=7, limit=100, sample_size=10):
    scorer = ModRLGraphSetScorer.__new__(ModRLGraphSetScorer)
    scorer.episode_usable = True
    scorer.max_episode_transitions = limit
    scorer.episode_transition_count = 0
    scorer.episode_replay_sample_size = sample_size
    scorer.episode_replay_rng = np.random.default_rng(seed)
    scorer.rng = np.random.default_rng(seed + 100)
    scorer.episode_transitions = []
    scorer.episode_discard_reason = None
    scorer.transition_limit_failures = 0
    scorer.active_transition = None
    return scorer


def test_episode_reservoir_is_bounded_and_reproducible():
    kept = []
    for _ in range(2):
        scorer = _collector()
        action_rng_before = scorer.rng.bit_generator.state
        for value in range(100):
            scorer._store_transition(SimpleNamespace(action_node=value))
        assert scorer.rng.bit_generator.state == action_rng_before
        assert scorer.episode_usable
        assert scorer.episode_transition_count == 100
        assert len(scorer.episode_transitions) == 10
        kept.append([row.action_node for row in scorer.episode_transitions])
    assert kept[0] == kept[1]
    assert min(kept[0]) < 30
    assert max(kept[0]) > 70


def test_episode_limit_counts_seen_transitions_not_sample_size():
    scorer = _collector(limit=3, sample_size=2)
    for value in range(3):
        scorer._store_transition(SimpleNamespace(action_node=value))
    assert scorer.episode_usable
    assert scorer.episode_transition_count == 3
    scorer._store_transition(SimpleNamespace(action_node=3))
    assert not scorer.episode_usable
    assert scorer.episode_discard_reason == "episode-transition-limit"
    assert scorer.transition_limit_failures == 1
    assert scorer.episode_transitions == []
