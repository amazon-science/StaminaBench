"""Priority aging on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=3
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
    END at=7
"""
ARRIVALS = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 100",
            "0 ARRIVE #3 P2 10.0.0.3 100"]


def boost(scope, reach="ONE", **features):
    return spec_of(fwd=1, policy="PRIORITY",
                   features={"boost": {"every": 2, "scope": scope, "reach": reach}, **features})


def test_boost_queued():
    # fwd 1, every 2. P1 sends #1 at 0 to 2. #2 is queued at 1 and has a wait of 2 at the tally of tick 1: priority 1.
    # #3 still waits then and stays at priority 3. At 3, #4 (priority 2) is sent before #3 (priority 3); #3 moves up
    # to 2 at the tally of tick 3 (wait 4).
    out = run(boost("QUEUED"), WORKLOAD)
    assert out == ARRIVALS + [
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1", "1 BOOST #2 1",
        "2 SENT P1 #1", "2 ARRIVE #4 P2 10.0.0.4 100", "2 FORWARD #3 P1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 FORWARD #4 P1", "3 SEND P1 #4", "3 BOOST #3 2",
        "4 SENT P1 #4", "4 SEND P1 #3",
        "5 SENT P1 #3",
        "END 7",
        "PACKET #1 SENT P2 P1 2 0 0", "PACKET #2 SENT P2 P1 3 2 1", "PACKET #3 SENT P2 P1 5 4 1",
        "PACKET #4 SENT P2 P1 4 1 0",
        "PORT P1 0 4 500 0 5", "PORT P2 4 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4",
    ]


def test_boost_all():
    # ALL: #3 moves up to priority 2 while it waits (tally of tick 1), so at 3 it comes before #4 (same priority,
    # earlier in queue order). #4 moves up at the tally of tick 3 (wait 2).
    out = run(boost("ALL"), WORKLOAD)
    assert out == ARRIVALS + [
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1", "1 BOOST #2 1", "1 BOOST #3 2",
        "2 SENT P1 #1", "2 ARRIVE #4 P2 10.0.0.4 100", "2 FORWARD #3 P1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 FORWARD #4 P1", "3 SEND P1 #3", "3 BOOST #4 1",
        "4 SENT P1 #3", "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 7",
        "PACKET #1 SENT P2 P1 2 0 0", "PACKET #2 SENT P2 P1 3 2 1", "PACKET #3 SENT P2 P1 4 3 1",
        "PACKET #4 SENT P2 P1 5 2 1",
        "PORT P1 0 4 500 0 5", "PORT P2 4 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4",
    ]


def test_boost_reach_two():
    # ALL, but only up to priority 2: #2 (priority 2) never moves up; #3 moves up to 2 while it waits, and #4 keeps
    # priority 2 at the tally of tick 3. At 3, #3 and #4 have priority 2, and #3 is first in queue order.
    out = run(boost("ALL", reach="TWO"), WORKLOAD)
    assert out == ARRIVALS + [
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 FORWARD #2 P1", "1 BOOST #3 2",
        "2 SENT P1 #1", "2 ARRIVE #4 P2 10.0.0.4 100", "2 FORWARD #3 P1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 FORWARD #4 P1", "3 SEND P1 #3",
        "4 SENT P1 #3", "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 7",
        "PACKET #1 SENT P2 P1 2 0 0", "PACKET #2 SENT P2 P1 3 2 0", "PACKET #3 SENT P2 P1 4 3 1",
        "PACKET #4 SENT P2 P1 5 2 0",
        "PORT P1 0 4 500 0 5", "PORT P2 4 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4",
    ]


def test_boost_after_aging():
    # Aging with limit 2 comes first in the tally step: #2 has a wait of 2 at the tally of tick 1 and is dropped, so
    # it does not move up; #3 (waiting) is not dropped by aging of queued packets, and moves up.
    out = run(boost("ALL", aging={"limit": 2, "scope": "QUEUED"}), WORKLOAD)
    assert out[5:9] == ["0 SEND P1 #1", "1 FORWARD #2 P1", "1 DROP #2 AGED", "1 BOOST #3 2"]


def test_boost_smoke_and_witnesses():
    smoke(["boost"])
    smoke(["boost", "classes", "red", "ecn", "sharedbuf", "ttl", "linkdown", "aging"], n_specs=10, n_workloads=10)
    found = witnessed_changes("boost")
    assert found.get("add", 0) >= 7, found
    for key in ("Waiting packets", "A packet", "Packets of priority 2"):
        assert found.get(key, 0) >= 5, (key, found)
