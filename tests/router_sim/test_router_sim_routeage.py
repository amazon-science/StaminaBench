"""Route ages (routeage) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=10.1.0.0/16 port=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
    ROUTE at=1 net=10.0.0.0/8 port=P3
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
    PACKET at=4 in=P1 src=1.1.1.1 dst=10.1.0.3 size=100 prio=2
    PACKET at=5 in=P1 src=1.1.1.1 dst=10.2.0.1 size=100 prio=2
    END at=7
"""


def test_routeage_recent_and_expiry():
    # RECENT, life 4 from the set tick. Tick 0: both routes have the set tick 0, so #1 takes the longer 10.1.0.0/16
    # (P2). Tick 1: the ROUTE sets 10.0.0.0/8 again (set tick 1, port P3), so #2 takes it, the most recent, though
    # 10.1.0.0/16 is longer. Tick 4: at the start of the forwarding step 10.1.0.0/16 (0 + 4 <= 4) expires, after the
    # ARRIVE of the commands step; #3 takes 10.0.0.0/8. Tick 5: 10.0.0.0/8 (1 + 4 <= 5) expires and #4 has no route.
    spec = spec_of(lookup="RECENT", features={"routeage": {"life": 4, "refresh": "SET"}})
    out = run(spec, WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2", "0 ARRIVE #1 P3 10.1.0.1 100",
        "0 FORWARD #1 P2", "0 SEND P2 #1",
        "1 SENT P2 #1", "1 ROUTE_SET 10.0.0.0/8 P3", "1 ARRIVE #2 P3 10.1.0.2 100", "1 FORWARD #2 P3",
        "1 SEND P3 #2",
        "2 SENT P3 #2",
        "4 ARRIVE #3 P1 10.1.0.3 100", "4 ROUTE_EXPIRED 10.1.0.0/16", "4 FORWARD #3 P3", "4 SEND P3 #3",
        "5 SENT P3 #3", "5 ARRIVE #4 P1 10.2.0.1 100", "5 ROUTE_EXPIRED 10.0.0.0/8", "5 DROP #4 NOROUTE",
        "END 7",
        "PACKET #1 SENT P3 P2 1 0", "PACKET #2 SENT P3 P3 2 0", "PACKET #3 SENT P1 P3 5 0",
        "PACKET #4 DROPPED P1 - 5 0",
        "PORT P1 2 0 0 0 0", "PORT P2 0 1 100 0 1", "PORT P3 2 2 200 0 2",
        "ROUTE 10.0.0.0/8 P3 2 1 1", "ROUTE 10.1.0.0/16 P2 1 0 1",
    ]


def test_routeage_use():
    # USE: the life of 10.0.0.0/8 starts again at tick 4, when #3 took it (its hits grew), so it is alive at tick 5
    # and #4 takes it. 10.1.0.0/16 was last taken at tick 0, its set tick, and expires at 4 as under SET.
    spec = spec_of(lookup="RECENT", features={"routeage": {"life": 4, "refresh": "USE"}})
    out = run(spec, WORKLOAD)
    assert out[11:] == [
        "4 ARRIVE #3 P1 10.1.0.3 100", "4 ROUTE_EXPIRED 10.1.0.0/16", "4 FORWARD #3 P3", "4 SEND P3 #3",
        "5 SENT P3 #3", "5 ARRIVE #4 P1 10.2.0.1 100", "5 FORWARD #4 P3", "5 SEND P3 #4",
        "6 SENT P3 #4",
        "END 7",
        "PACKET #1 SENT P3 P2 1 0", "PACKET #2 SENT P3 P3 2 0", "PACKET #3 SENT P1 P3 5 0",
        "PACKET #4 SENT P1 P3 6 0",
        "PORT P1 2 0 0 0 0", "PORT P2 0 1 100 0 1", "PORT P3 2 3 300 0 3",
        "ROUTE 10.0.0.0/8 P3 3 1 0", "ROUTE 10.1.0.0/16 P2 1 0 1",
    ]


def test_routeage_longest_keeps_expiry():
    # Under LONGEST the set ticks do not choose routes: #2 takes 10.1.0.0/16 (P2), but routes still expire.
    spec = spec_of(lookup="LONGEST", features={"routeage": {"life": 4, "refresh": "SET"}})
    out = run(spec, WORKLOAD)
    assert "1 FORWARD #2 P2" in out and "4 ROUTE_EXPIRED 10.1.0.0/16" in out and "5 DROP #4 NOROUTE" in out


def test_routeage_withdrawn_route_expires():
    # life 3. The route is withdrawn at 1 and still expires at 3 (0 + 3 <= 3): both withdrawn and expired. The ROUTE
    # at 4 brings it back from both, with the set tick 4, so #2 takes it; #1 found no route at 2.
    spec = spec_of(features={"unroute": {"queued": "KEEP"}, "routeage": {"life": 3, "refresh": "SET"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        UNROUTE at=1 net=10.0.0.0/8
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        ROUTE at=4 net=10.0.0.0/8 port=P2
        PACKET at=4 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 ROUTE_GONE 10.0.0.0/8", "2 ARRIVE #1 P2 10.0.0.1 100", "2 DROP #1 NOROUTE",
        "3 ROUTE_EXPIRED 10.0.0.0/8", "4 ROUTE_SET 10.0.0.0/8 P2", "4 ARRIVE #2 P2 10.0.0.2 100",
        "4 FORWARD #2 P2", "4 SEND P2 #2",
        "5 SENT P2 #2",
        "END 6",
        "PACKET #1 DROPPED P2 - 2 0", "PACKET #2 SENT P2 P2 5 0",
        "PORT P1 0 0 0 0 0", "PORT P2 2 1 100 0 1", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P2 1 ACTIVE 4 1",
    ]


def test_routeage_null_route_and_resolution_order():
    # A NULL command writes ROUTE_SET too: 20.0.0.0/8 gets the set tick 1 and expires at 1 + 3 = 4. With arp (delay
    # 1), #1 parks at 2 and the resolution of 10.0.0.1 on P1 ends at the start of the forwarding step of 3, after
    # 10.0.0.0/8 (set at 0, 0 + 3 <= 3) expired: the parked #1 still enters the queue of P1, as its route is not
    # looked up again. A parked packet does not wait.
    spec = spec_of(features={"arp": {"delay": 1, "life": 6, "limit": 2, "refresh": "USE"},
                             "blackhole": {"reply": "NONE"}, "routeage": {"life": 3, "refresh": "SET"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NULL at=1 net=20.0.0.0/8
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 ROUTE_SET 20.0.0.0/8 null", "2 ARRIVE #1 P2 10.0.0.1 100",
        "2 PARK #1 P1", "2 RESOLVE P1 10.0.0.1",
        "3 ROUTE_EXPIRED 10.0.0.0/8", "3 RESOLVED P1 10.0.0.1", "3 FORWARD #1 P1", "3 SEND P1 #1",
        "4 SENT P1 #1", "4 ROUTE_EXPIRED 20.0.0.0/8",
        "END 6",
        "PACKET #1 SENT P2 P1 4 0", "PORT P1 0 1 100 0 1 1", "PORT P2 1 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1 0 1", "ROUTE 20.0.0.0/8 null 0 1 1",
        "BLACKHOLE 0 0",
    ]


def test_routeage_smoke_and_witnesses():
    smoke(["routeage"])
    smoke(["routeage", "unroute", "metric", "blackhole", "routecache", "arp", "linkdown"], n_specs=10)
    found = witnessed_changes("routeage")
    print(found)
    assert found.get("add", 0) >= 7, found
