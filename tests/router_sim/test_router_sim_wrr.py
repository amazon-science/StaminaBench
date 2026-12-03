"""Weighted round robin (WRR) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

TURN_WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=3
    PACKET at=2 in=P2 src=1.1.1.1 dst=9.9.9.5 size=100 prio=1
    END at=7
"""
HEAD = [
    "0 ROUTE_SET 0.0.0.0/0 P1",
    "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 100",
    "0 ARRIVE #4 P2 9.9.9.4 100",
    "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #1",
    "1 SENT P1 #1", "1 SEND P1 #2",
    "2 SENT P1 #2", "2 ARRIVE #5 P2 9.9.9.5 100", "2 FORWARD #5 P1",
]


def wrr_spec(other):
    return spec_of(buffer=1000, fwd=4, policy="WRR", features={"wrr": {"w1": 2, "w2": 1, "w3": 1, "other": other}})


def test_wrr_new_turn():
    # Weights 2, 1, 1. Turn (1, 0): #1 makes it (1, 1). At 1 priority 1 has no packet, so priority 2 comes first:
    # #2, a packet of another priority, begins the turn (2, 1). At 2 the count 1 equals the weight of 2, so priority 3
    # comes first: #4, turn (3, 1); then priority 1: #5, turn (1, 1); at 4 priority 1 has none: #3, turn (2, 1).
    out = run(wrr_spec("NEW"), TURN_WORKLOAD)
    assert out == HEAD + [
        "2 SEND P1 #4",
        "3 SENT P1 #4", "3 SEND P1 #5",
        "4 SENT P1 #5", "4 SEND P1 #3",
        "5 SENT P1 #3",
        "END 7",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 2 1", "PACKET #3 SENT P2 P1 5 4",
        "PACKET #4 SENT P2 P1 3 2", "PACKET #5 SENT P2 P1 4 1",
        "PORT P1 0 5 500 0 5 2 1", "PORT P2 5 0 0 0 0 1 0", "PORT P3 0 0 0 0 0 1 0",
        "ROUTE 0.0.0.0/0 P1 5",
    ]


def test_wrr_keep_turn():
    # KEEP: #2 of tick 1 does not count, the turn stays (1, 1). At 2, #5 of priority 1 comes first and makes it
    # (1, 2), which reached the weight 2: priority 2 comes first at 3 (#3, turn (2, 1)), then priority 3 (#4, (3, 1)).
    out = run(wrr_spec("KEEP"), TURN_WORKLOAD)
    assert out == HEAD + [
        "2 SEND P1 #5",
        "3 SENT P1 #5", "3 SEND P1 #3",
        "4 SENT P1 #3", "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 7",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 2 1", "PACKET #3 SENT P2 P1 4 3",
        "PACKET #4 SENT P2 P1 5 4", "PACKET #5 SENT P2 P1 3 0",
        "PORT P1 0 5 500 0 5 3 1", "PORT P2 5 0 0 0 0 1 0", "PORT P3 0 0 0 0 0 1 0",
        "ROUTE 0.0.0.0/0 P1 5",
    ]


def test_wrr_weight_in_a_row():
    # Weight 2 for priority 1: #1 and #2 in a row, then the turn (1, 2) lets priority 2 come first (#4, turn (2, 1)),
    # whose weight 1 is reached at once; priority 3 has no packet, so #3 of priority 1 begins the turn (1, 1).
    out = run(wrr_spec("NEW"), """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
        END at=6
    """)
    sends = [line for line in out if " SEND " in line]
    assert sends == ["0 SEND P1 #1", "1 SEND P1 #2", "2 SEND P1 #4", "3 SEND P1 #3"]
    assert "PORT P1 0 4 400 0 4 1 1" in out


def test_wrr_smoke_and_witnesses():
    smoke(["wrr"])
    smoke(["wrr", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("wrr")
    assert found.get("add", 0) >= 8, found
    for k in (1, 2, 3):
        assert found.get(f"The weight of priority {k} of weighted round robin is", 0) >= 5, found
    assert found.get("A packet whose priority is not that of the turn of its port", 0) >= 5, found
