import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from dfps.network import Network
from dfps.sim import Sim
from testbed import sebs_scenario


def test_host_model_separates_local_and_remote_delays():
    net = Network(3, [(0, 1), (1, 2)], bw=50)
    net.use_hosts([0, 0, 1], local_bw=1000, remote_bw=10)
    assert net.model == "HOST-1"
    assert net.stt(100, 0, 0) == 0
    assert net.stt(100, 0, 1) == pytest.approx(.1)
    assert net.stt(100, 0, 2) == pytest.approx(20)
    assert net.stt_matrix(100)[0, 1] == pytest.approx(.1)
    assert net.topology_hops[0, 1] == 1


def test_state_transfer_accounting_separates_hosts():
    net = Network(3, [(0, 1), (1, 2)])
    net.use_hosts([0, 0, 1], 1000, 10)
    fake = SimpleNamespace(net=net, now=5., in_window=lambda t: True)
    fake._xl = [(0, 1, 3.), (1, 2, 5.), (0, 0, 7.)]
    run = SimpleNamespace(sizes=[3., 5., 7.])
    Sim._track_transfer(fake, "enqueue", run)
    assert fake._tr_state_mb == 8.
    assert fake._tr_same_host_mb == 3.
    assert fake._tr_cross_host_mb == 5.


def test_scenario_records_measured_profile_and_legacy_default(tmp_path):
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({"local_mb_s": 1000, "remote_mb_s": 10}))
    sc, _ = sebs_scenario.build(1, apps=["690.ml"], ne=10, duration_s=30, network_model="HOST-1", network_profile=profile)
    assert sc.meta["network_model"] == "HOST-1"
    assert sc.network.hosts.tolist() == [0, 0, 0, 1, 1, 2, 2, 2, 3, 3]
    legacy, _ = sebs_scenario.build(1, apps=["690.ml"], ne=10, duration_s=30)
    assert legacy.meta["network_model"] == "HOP-1"
    with pytest.raises(ValueError, match="requires a measured"):
        sebs_scenario.build(1, apps=["690.ml"], ne=10, duration_s=30, network_model="HOST-1")


def test_lan_profile_rates_and_hop_scaling():
    profile = Path(__file__).resolve().parents[1] / "testbed/network_profiles/host1-lan-120.json"
    sc, _ = sebs_scenario.build(1, apps=["690.ml"], ne=10, duration_s=30,
                                network_model="HOST-1", network_profile=profile)
    net = sc.network
    assert net.local_bw == 2000.0
    assert net.bw == 120.0
    assert net.stt(120, 0, 1) == pytest.approx(120 / 2000)
    assert net.stt(120, 0, 3) == pytest.approx(net.topology_hops[0, 3])
