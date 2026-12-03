"""Round robin (RR) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_rr_turns_fifo_within():
    # fwd 4 queues #1 to #4 at P1 at tick 0. P1 has no last priority, so priority 1 comes first: #2. Then the turn
    # goes on after the last priority: 2 (#1, the first of priority 2 in queue order), 3 (#3), 1 (#5, which came at
    # 1), 2 (#4). The last priority of P1 at the end is 2, the other ports began no packet.
    spec = spec_of(buffer=1000, fwd=4, policy="RR", features={"roundrobin": {"within": "FIFO"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=200 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=9.9.9.5 size=100 prio=1
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 100",
        "0 ARRIVE #4 P2 9.9.9.4 200",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #2",
        "1 SENT P1 #2", "1 ARRIVE #5 P3 9.9.9.5 100", "1 FORWARD #5 P1", "1 SEND P1 #1",
        "2 SENT P1 #1", "2 SEND P1 #3",
        "3 SENT P1 #3", "3 SEND P1 #5",
        "4 SENT P1 #5", "4 SEND P1 #4",
        "6 SENT P1 #4",
        "END 7",
        "PACKET #1 SENT P2 P1 2 1", "PACKET #2 SENT P2 P1 1 0", "PACKET #3 SENT P2 P1 3 2",
        "PACKET #4 SENT P2 P1 6 4", "PACKET #5 SENT P3 P1 4 2",
        "PORT P1 0 5 600 0 6 2", "PORT P2 4 0 0 0 0 -", "PORT P3 1 0 0 0 0 -",
        "ROUTE 0.0.0.0/0 P1 5",
    ]


def test_rr_shortest_within_and_dropped_last():
    # SHORTEST: of priority 1, #3 (150 bytes) comes before #2 (200). P1 begins #3 at 0; the DOWN of tick 1 drops it,
    # and the last priority stays 1. After UP at 2 the turn goes on with priority 2 (#4), then 3 (#1), then 1 (#2).
    # The `<down>` field of linkdown comes before `<rrlast>` (registry order); P1 was DOWN in the tally of tick 1.
    spec = spec_of(buffer=1000, fwd=4, policy="RR", features={"roundrobin": {"within": "SHORTEST"},
                                                              "linkdown": {"queue": "KEEP", "routes": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=200 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=150 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
        DOWN at=1 port=P1
        UP at=2 port=P1
        END at=9
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 300", "0 ARRIVE #2 P2 9.9.9.2 200", "0 ARRIVE #3 P2 9.9.9.3 150",
        "0 ARRIVE #4 P2 9.9.9.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #3",
        "1 LINK_DOWN P1", "1 DROP #3 DOWN",
        "2 LINK_UP P1", "2 SEND P1 #4",
        "3 SENT P1 #4", "3 SEND P1 #1",
        "6 SENT P1 #1", "6 SEND P1 #2",
        "8 SENT P1 #2",
        "END 9",
        "PACKET #1 SENT P2 P1 6 3", "PACKET #2 SENT P2 P1 8 6", "PACKET #3 DROPPED P2 P1 1 0",
        "PACKET #4 SENT P2 P1 3 2",
        "PORT P1 0 3 600 1 7 1 1", "PORT P2 4 0 0 0 0 0 -", "PORT P3 0 0 0 0 0 0 -",
        "ROUTE 0.0.0.0/0 P1 4",
    ]


def test_rr_last_priority_under_another_policy():
    # The last priority is kept whatever the policy: under FIFO, P1 sends #1 (priority 3), then #2 (priority 1).
    spec = spec_of(policy="FIFO", features={"roundrobin": {"within": "FIFO"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=1
        END at=4
    """)
    assert out[-4:] == ["PORT P1 0 2 200 0 2 1", "PORT P2 2 0 0 0 0 -", "PORT P3 0 0 0 0 0 -",
                        "ROUTE 0.0.0.0/0 P1 2"]


def test_rr_smoke_and_witnesses():
    smoke(["roundrobin"])
    smoke(["roundrobin", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("roundrobin")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under `RR`, the packets of one priority are", 0) >= 5, found
