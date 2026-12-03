"""Congestion marks on hand-derived workloads."""

import random

from router_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.router_sim.changes import param_steps, telling_workload
from staminabench.benchmarks.router_sim.sampling import sample_initial_spec

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2 ecn=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2 ecn=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2 ecn=1
    END at=6
"""
EVENTS = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 100",
          "0 ARRIVE #3 P2 10.0.0.3 100", "0 ARRIVE #4 P2 10.0.0.4 100"]


def ecn(when, mark=200):
    return spec_of(fwd=4, features={"ecn": {"when": when, "mark": mark, "full": "DROP"}})


def test_ecn_enter():
    # ENTER, mark 200: #1 enters an empty queue; #2 finds 200 bytes and is marked after its FORWARD; #3 is not
    # ECN-capable; #4 finds 300 bytes and is marked.
    out = run(ecn("ENTER"), WORKLOAD)
    assert out == EVENTS + [
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 MARKED #2", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 MARKED #4",
        "0 SEND P1 #1",
        "2 SENT P1 #1", "2 SEND P1 #2", "3 SENT P1 #2", "3 SEND P1 #3", "4 SENT P1 #3", "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 6",
        "PACKET #1 SENT P2 P1 2 0 0", "PACKET #2 SENT P2 P1 3 2 1", "PACKET #3 SENT P2 P1 4 3 -",
        "PACKET #4 SENT P2 P1 5 4 1",
        "PORT P1 0 4 500 0 5 2", "PORT P2 4 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4",
    ]


def test_ecn_send():
    # SEND, mark 200: when P1 begins #1, its queue holds #2, #3 and #4 (300): marked. When it begins #2 at 2, the
    # queue holds 200: marked. #3 is not ECN-capable; when P1 begins #4 the queue is empty.
    out = run(ecn("SEND"), WORKLOAD)
    assert out == EVENTS + [
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #1", "0 MARKED #1",
        "2 SENT P1 #1", "2 SEND P1 #2", "2 MARKED #2", "3 SENT P1 #2", "3 SEND P1 #3", "4 SENT P1 #3",
        "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 6",
        "PACKET #1 SENT P2 P1 2 0 1", "PACKET #2 SENT P2 P1 3 2 1", "PACKET #3 SENT P2 P1 4 3 -",
        "PACKET #4 SENT P2 P1 5 4 0",
        "PORT P1 0 4 500 0 5 2", "PORT P2 4 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4",
    ]


def test_ecn_marks_instead_of_early_drops():
    # Early drops with min 200 and every 2; marks at ENTER with 400 bytes. At 0, #4 (ECN-capable) makes the count 2:
    # it is marked instead of dropped, the count is 0 again, and it enters (300 bytes before it: no mark at ENTER, and
    # it is marked already). At 1, P1 sent #1: #5 finds 300 (count 1) and enters unmarked; #6 (not ECN-capable)
    # finds 400 (count 2) and is dropped; #7 finds 400 (count 1) and is marked when it enters.
    spec = spec_of(fwd=4, features={"red": {"min": 200, "every": 2, "exempt": "NONE"},
                                    "ecn": {"when": "ENTER", "mark": 400, "full": "MARK"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=1 ecn=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.5 size=100 prio=2 ecn=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.6 size=100 prio=2 ecn=0
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.7 size=100 prio=2 ecn=1
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P2 10.0.0.3 100",
        "0 ARRIVE #4 P2 10.0.0.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 MARKED #4", "0 FORWARD #4 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ARRIVE #5 P2 10.0.0.5 100", "1 ARRIVE #6 P2 10.0.0.6 100", "1 ARRIVE #7 P2 10.0.0.7 100",
        "1 FORWARD #5 P1", "1 DROP #6 EARLY", "1 FORWARD #7 P1", "1 MARKED #7", "1 SEND P1 #2",
        "2 SENT P1 #2", "2 SEND P1 #3",
        "3 SENT P1 #3", "3 SEND P1 #4",
        "4 SENT P1 #4", "4 SEND P1 #5",
        "5 SENT P1 #5", "5 SEND P1 #7",
        "6 SENT P1 #7",
        "END 7",
        "PACKET #1 SENT P2 P1 1 0 -", "PACKET #2 SENT P2 P1 2 1 -", "PACKET #3 SENT P2 P1 3 2 -",
        "PACKET #4 SENT P2 P1 4 3 1", "PACKET #5 SENT P2 P1 5 3 0", "PACKET #6 DROPPED P2 P1 1 0 -",
        "PACKET #7 SENT P2 P1 6 4 1",
        "PORT P1 0 6 600 1 6 1 2", "PORT P2 7 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 7",
    ]


def test_ecn_smoke_and_witnesses():
    smoke(["ecn"])
    smoke(["ecn", "red", "classes", "ttl", "linkdown", "aging", "boost"], n_specs=10, n_workloads=10)
    found = witnessed_changes("ecn")
    assert found.get("add", 0) >= 7, found
    assert found.get("An ECN-capable packet is", 0) >= 6, found
    assert found.get("A queue", 0) >= 5, found


def test_ecn_full_needs_red():
    # The change of `full` is offered only when early drops are on, and then it has a witness in most specs.
    rnd = random.Random(0)
    found = 0
    for _ in range(10):
        spec = with_features(sample_initial_spec(rnd), ["ecn"], rnd)
        assert not [s for s in param_steps(spec, rnd) if "dropped early" in s.summary]
        spec = with_features(spec, ["red"], rnd)
        steps = [s for s in param_steps(spec, rnd) if "ECN-capable packet" in s.summary and "early" in s.summary]
        assert len(steps) == 1
        found += telling_workload(steps[0].patch(spec), spec, steps[0].focus, rnd) is not None
    assert found >= 7, found
