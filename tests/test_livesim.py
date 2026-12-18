"""Tests for testbed/livesim.py: the simulator's logic on a real clock with agents (separate processes on loopback)."""
import time

import numpy as np
import pytest

from dfps.heu import HeuPolicy
from dfps.nsga2 import PlacementProblem
from dfps.sa import SimulatedAnnealing
from dfps.sim import Sim
from dfps.ondemand import OnDemandSim
from dfps.workload import build_scenario
from testbed.agentclient import AgentClient
from testbed.livesim import LiveLink, LiveOnDemandSim, LiveSim
from tests.live_helpers import TOKEN, start_agent_processes, stop

SPEED = 25.0


@pytest.fixture(scope="module")
def agents():
    procs, ports = start_agent_processes(3, SPEED)
    yield ports
    stop(procs)


def make_link(ports, ne):
    clients = {f"a{i}": AgentClient("127.0.0.1", p, TOKEN) for i, p in enumerate(ports)}
    return LiveLink(clients, LiveLink.blocks(ne, list(clients)), speed=SPEED, payload_scale=100)


def scenario(seed=2, scale=0.2, ne=10, duration=30.0):
    return build_scenario(seed, "uniform", scale, ne=ne, n_workflows=4, pool_size=8, duration_s=duration)


def placement(sc, seed=0):
    pr = PlacementProblem(sc.network, sc.ecc, np.array([f.exec_time for f in sc.functions]))
    return pr.random(np.random.default_rng(seed))


def test_static_placement_conserves_requests_and_cleans_up(agents):
    sc = scenario()
    sim = LiveSim(sc, placement(sc), seed=1, warmup=0.0, duration=30.0, link=make_link(agents, sc.network.ne), drain_s=400.0)
    r = sim.run()
    # the controller's planning time is real wall time, so at 25x speed some late arrivals fall after the measurement window:
    # every counted request must complete, and every request (counted or not) must have been processed
    assert r["n_unfinished"] == 0 and r["n_completed"] == r["n_arrived"] >= 0.5 * len(sc.arrivals)
    assert (sim.storage_used < 1e-6).all()
    assert r["cold_starts"] == 0 and r["live"]["warm"] == 0                      # static: nothing cold starts
    assert r["live"]["runs"] == sum(sc.workflows[w].n for _, w, _ in sc.arrivals)  # every task of every arrival ran once on an agent
    assert r["live"]["transfers"] > 0 and r["live"]["relocation_transfers"] == 0
    assert all(a["lateness_s"]["max"] < 0.1 for a in r["live"]["agents"].values())  # timers fire within 100 ms of their target
    from testbed import runmark                                                  # a finished run stamps its end for the guard's cooldown
    assert runmark.last_run_end() is not None and -0.01 <= time.time() - runmark.last_run_end() < 120   # the stamp is rounded to the millisecond


def test_dfps_style_reconfiguration_reaches_the_agents(agents):
    sc = scenario(scale=0.3)
    sim = LiveSim(sc, placement(sc), adjuster=SimulatedAnnealing(seed=5, iterations=40), seed=1, warmup=0.0, duration=30.0,
                  link=make_link(agents, sc.network.ne), drain_s=400.0)
    r = sim.run()
    assert r["n_unfinished"] == 0 and r["n_completed"] == r["n_arrived"] >= 0.5 * len(sc.arrivals)
    assert (sim.storage_used < 1e-6).all()
    assert r["live"]["runs"] == sum(sc.workflows[w].n for _, w, _ in sc.arrivals)
    assert r["n_adjust"] >= 3 and r["cold_starts"] > 0 and r["live"]["warm"] >= r["cold_starts"]
    assert r["live"]["relocation_transfers"] >= 0
    sim._gc_agents()                                                              # containers the simulator dropped leave the agents
    time.sleep(0.5)
    on_agents = sum(s["instances"] for s in sim.link.statuses().values())
    assert on_agents == sum(len(lst) for row in sim.inst for lst in row)


def test_on_demand_baseline_runs_on_agents(agents):
    sc = scenario(scale=0.2)
    sim = LiveOnDemandSim(sc, HeuPolicy(seed=0), seed=0, warmup=0.0, duration=30.0, link=make_link(agents, sc.network.ne), drain_s=400.0)
    r = sim.run()
    assert r["n_unfinished"] == 0 and r["n_completed"] == r["n_arrived"] > 0
    assert r["live"]["runs"] == sum(sc.workflows[w].n for _, w, _ in sc.arrivals)
    assert r["cold_starts"] > 0 and r["live"]["warm"] >= r["cold_starts"] and (sim.storage_used < 1e-6).all()


def test_agent_refusal_is_fatal_not_silent(agents):
    sc = scenario()
    link = make_link(agents, sc.network.ne)
    sim = LiveSim(sc, placement(sc), seed=1, warmup=0.0, duration=30.0, link=link, drain_s=400.0)
    sim._fatal = None
    link.clients["a0"].close()                                                   # the connection to an agent breaks
    with pytest.raises(Exception):
        sim.run()


@pytest.mark.slow
def test_live_matches_the_simulator_in_distribution(agents):
    """Same scenarios, several seeds: mean makespan of the live system close to the simulator's (not identical: the order of
    events differs a little, so the sampled durations pair up differently)."""
    ref, live = [], []
    for seed in (1, 2, 3, 4, 5, 6):
        sc = scenario(seed=seed, scale=0.15, duration=40.0)
        X = placement(sc, seed)
        ref.append(Sim(sc, X, seed=1, warmup=0.0, duration=40.0).run()["p50_makespan"])
        link = make_link(agents, sc.network.ne)
        live.append(LiveSim(sc, X, seed=1, warmup=0.0, duration=40.0, link=link, drain_s=500.0).run()["p50_makespan"])
    ref, live = np.array(ref), np.array(live)
    assert abs(live.mean() / ref.mean() - 1) < 0.15, (ref, live)


def test_resources_are_measured_by_the_agents_for_every_system(agents):
    """13 Nov 2026 (user): container-seconds provisioned, warm idle seconds and MB relocated, read from the agents, the same way for every system."""
    sc = scenario()
    X0 = placement(sc)
    sim = LiveSim(sc, X0, seed=1, warmup=0.0, duration=30.0, link=make_link(agents, sc.network.ne), drain_s=400.0)
    r = sim.run()
    res = r["resources"]
    assert res["window_s"] == 30.0
    assert res["provisioned_container_s"] == pytest.approx(int(X0.sum()) * 30.0, rel=0.08)          # a static layout: every container exists for the whole window
    assert res["provisioned_capacity_s"] == pytest.approx(float((X0 @ sc.fw).sum()) * 30.0, rel=0.08)
    assert res["busy_container_s"] == pytest.approx(sim.busy_time, rel=0.15)                         # the agents' busy time equals the hub's accounting
    parts = res["busy_container_s"] + res["warm_idle_container_s"] + res["cold_container_s"]
    assert parts == pytest.approx(res["provisioned_container_s"], rel=1e-6) and res["warm_idle_container_s"] > 0 and res["cold_container_s"] == pytest.approx(0.0, abs=1e-6)
    assert res["relocated_mb"] == 0.0 and res["state_mb"] > 0
    ref = Sim(sc, X0, seed=1, warmup=0.0, duration=30.0)                                              # the simulator's own count of the same quantities
    ref.track_res = True
    rr = ref.run()["resources"]
    assert res["state_mb"] == pytest.approx(rr["state_mb"], rel=0.25)
    assert res["provisioned_container_s"] == pytest.approx(rr["provisioned_container_s"], rel=0.08)
    # an elastic run: provisioned time follows the containers that exist, cold time appears, relocations are counted in MB
    sim = LiveSim(sc, placement(sc), adjuster=SimulatedAnnealing(seed=5, iterations=40), seed=1, warmup=0.0, duration=30.0, link=make_link(agents, sc.network.ne), drain_s=400.0)
    r = sim.run()
    res = r["resources"]
    assert res["cold_container_s"] > 0 and res["relocated_mb"] <= sim.mb_relocated_total + 1e-6 <= res["state_mb"] + sim.mb_relocated_total
    assert res["relocated_mb"] <= res["state_mb"]
    # an on-demand baseline starts empty: its provisioned time is what it created
    sc = scenario(scale=0.2)
    sim = LiveOnDemandSim(sc, HeuPolicy(seed=0), seed=0, warmup=0.0, duration=30.0, link=make_link(agents, sc.network.ne), drain_s=400.0)
    res = sim.run()["resources"]
    assert 0 < res["provisioned_container_s"] < int(sc.ecc.sum()) * 30.0 and res["busy_container_s"] > 0 and res["relocated_mb"] == 0.0
    # churn: a busy on-demand run recycles many containers; their twins on the agents must go away at once (13 Nov 2026: the sweep ran only on idle iterations, so an RL run left
    # thousands of removed containers on the agents and the measured container-seconds were 6x the simulator's)
    sc = scenario(scale=0.6, duration=40.0)
    sim = LiveOnDemandSim(sc, HeuPolicy(seed=0), seed=0, warmup=0.0, duration=40.0, link=make_link(agents, sc.network.ne), drain_s=400.0)
    res = sim.run()["resources"]
    ref = OnDemandSim(sc, HeuPolicy(seed=0), seed=0, warmup=0.0, duration=40.0)
    ref.track_res = True
    rr = ref.run()["resources"]
    assert res["provisioned_container_s"] == pytest.approx(rr["provisioned_container_s"], rel=0.2)
    on_agents = sum(s_["instances"] for s_ in sim.link.statuses().values())
    assert on_agents <= 1.3 * sum(len(lst) for row in sim.inst for lst in row) + 5


def test_live_makespan_starts_at_the_scheduled_arrival_time(agents):
    """13 Nov 2026 (user): a request's makespan is measured from its arrival time, not from when the hub processed the arrival event."""
    sc = scenario()
    sim = LiveSim(sc, placement(sc), seed=1, warmup=0.0, duration=30.0, link=make_link(agents, sc.network.ne), drain_s=400.0, record_requests=True)
    r = sim.run()
    sched = sorted(t for t, _, _ in sc.arrivals if t < 30.0)
    got = sorted(t for _, t, _, _ in sim.request_log)
    assert len(got) == r["n_completed"] > 0
    assert set(got) <= set(sched)                                                  # exactly the scheduled times, not the (later) times the hub handled them


def test_host_aware_live_transfers_record_both_physical_paths(agents):
    sc = scenario(scale=0.2)
    link = make_link(agents, sc.network.ne)
    hosts = [int(link.node_agent[n][1:]) for n in range(sc.network.ne)]
    sc.network.use_hosts(hosts, local_bw=1000, remote_bw=10)
    sim = LiveSim(sc, placement(sc), seed=1, warmup=0.0, duration=30.0, link=link, drain_s=400.0)
    result = sim.run()
    assert result["n_unfinished"] == 0
    resources = result["resources"]
    assert resources["same_host_mb"] > 0
    assert resources["cross_host_mb"] > 0
    assert resources["state_mb"] == pytest.approx(resources["same_host_mb"] + resources["cross_host_mb"])
