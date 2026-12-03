"""Route damping (damping) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=10.1.0.0/16 port=P2
    ROUTE at=1 net=10.1.0.0/16 port=P2
    ROUTE at=2 net=10.1.0.0/16 port=P3
    ROUTE at=4 net=10.1.0.0/16 port=P2
    PACKET at=4 in=P1 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
    ROUTE at=5 net=10.1.0.0/16 port=P3
    PACKET at=7 in=P1 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
    END at=9
"""


def damping(count, again):
    return spec_of(features={"damping": {"limit": 2, "window": 5, "hold": 3, "count": count, "again": again}})


def test_damping_change_keep():
    # CHANGE: the ROUTE of tick 1 names P2 again, no flap. Flaps at 2 (P3) and 4 (P2): two within ticks 0 to 4, so
    # 10.1.0.0/16 is suppressed at 4 until 4 + 3 = 7, and #1 takes 10.0.0.0/8. The flap at 5 changes the port to P3
    # but, under KEEP, not the suppression. At 7 the route is reused at the start of the forwarding step, after the
    # ARRIVE of the commands step, and #2 takes it to P3.
    out = run(damping("CHANGE", "KEEP"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "1 ROUTE_SET 10.1.0.0/16 P2",
        "2 ROUTE_SET 10.1.0.0/16 P3",
        "4 ROUTE_SET 10.1.0.0/16 P2", "4 SUPPRESSED 10.1.0.0/16 7", "4 ARRIVE #1 P1 10.1.0.1 100",
        "4 FORWARD #1 P1", "4 SEND P1 #1",
        "5 SENT P1 #1", "5 ROUTE_SET 10.1.0.0/16 P3",
        "7 ARRIVE #2 P1 10.1.0.2 100", "7 REUSED 10.1.0.0/16", "7 FORWARD #2 P3", "7 SEND P3 #2",
        "8 SENT P3 #2",
        "END 9",
        "PACKET #1 SENT P1 P1 5 0", "PACKET #2 SENT P1 P3 8 0",
        "PORT P1 2 1 100 0 1", "PORT P2 0 0 0 0 0", "PORT P3 0 1 100 0 1",
        "ROUTE 10.0.0.0/8 P1 1 0 0", "ROUTE 10.1.0.0/16 P3 1 3 1",
    ]


def test_damping_extend():
    # EXTEND: the flap at 5 suppresses the route again, until 8; #2 at 7 still takes 10.0.0.0/8, and the route is
    # reused at 8.
    out = run(damping("CHANGE", "EXTEND"), WORKLOAD)
    assert out[9:] == [
        "5 SENT P1 #1", "5 ROUTE_SET 10.1.0.0/16 P3", "5 SUPPRESSED 10.1.0.0/16 8",
        "7 ARRIVE #2 P1 10.1.0.2 100", "7 FORWARD #2 P1", "7 SEND P1 #2",
        "8 SENT P1 #2", "8 REUSED 10.1.0.0/16",
        "END 9",
        "PACKET #1 SENT P1 P1 5 0", "PACKET #2 SENT P1 P1 8 0",
        "PORT P1 2 2 200 0 2", "PORT P2 0 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2 0 0", "ROUTE 10.1.0.0/16 P3 0 3 2",
    ]


def test_damping_any():
    # ANY: the ROUTE of tick 1 is a flap too, so the second flap comes at 2: suppressed until 5. The flaps at 4 and 5
    # (before the reuse, in the commands step) change nothing under KEEP; the route is reused at 5 and #2 takes it.
    out = run(damping("ANY", "KEEP"), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "1 ROUTE_SET 10.1.0.0/16 P2",
        "2 ROUTE_SET 10.1.0.0/16 P3", "2 SUPPRESSED 10.1.0.0/16 5",
        "4 ROUTE_SET 10.1.0.0/16 P2", "4 ARRIVE #1 P1 10.1.0.1 100", "4 FORWARD #1 P1", "4 SEND P1 #1",
        "5 SENT P1 #1", "5 ROUTE_SET 10.1.0.0/16 P3", "5 REUSED 10.1.0.0/16",
        "7 ARRIVE #2 P1 10.1.0.2 100", "7 FORWARD #2 P3", "7 SEND P3 #2",
        "8 SENT P3 #2",
        "END 9",
        "PACKET #1 SENT P1 P1 5 0", "PACKET #2 SENT P1 P3 8 0",
        "PORT P1 2 1 100 0 1", "PORT P2 0 0 0 0 0", "PORT P3 0 1 100 0 1",
        "ROUTE 10.0.0.0/8 P1 1 0 0", "ROUTE 10.1.0.0/16 P3 1 4 1",
    ]


def test_damping_after_expiry():
    # With Route ages (life 5, SET) under RECENT: at the start of the forwarding step of 5, 10.0.0.0/8 (set at 0)
    # expires first, then 10.1.0.0/16, suppressed at 2 by two flaps of that tick, is reused, and #1 takes it.
    spec = spec_of(lookup="RECENT", features={
        "routeage": {"life": 5, "refresh": "SET"},
        "damping": {"limit": 2, "window": 5, "hold": 3, "count": "CHANGE", "again": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=1 net=10.1.0.0/16 port=P2
        ROUTE at=2 net=10.1.0.0/16 port=P3
        ROUTE at=2 net=10.1.0.0/16 port=P2
        PACKET at=5 in=P1 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 ROUTE_SET 10.1.0.0/16 P2", "2 ROUTE_SET 10.1.0.0/16 P3",
        "2 ROUTE_SET 10.1.0.0/16 P2", "2 SUPPRESSED 10.1.0.0/16 5",
        "5 ARRIVE #1 P1 10.1.0.1 100", "5 ROUTE_EXPIRED 10.0.0.0/8", "5 REUSED 10.1.0.0/16", "5 FORWARD #1 P2",
        "5 SEND P2 #1",
        "6 SENT P2 #1",
        "END 7",
        "PACKET #1 SENT P1 P2 6 0",
        "PORT P1 1 0 0 0 0", "PORT P2 0 1 100 0 1", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 0 0 1 0 0", "ROUTE 10.1.0.0/16 P2 1 2 0 2 1",
    ]


def test_damping_null_flap():
    # A NULL command names `null`, another port than P1: a flap. Two flaps (at 1 and 2) suppress 10.0.0.0/8 until
    # 5, so #1 at 3 has no route.
    spec = spec_of(features={"blackhole": {"reply": "NONE"}, "damping": {
        "limit": 2, "window": 5, "hold": 3, "count": "CHANGE", "again": "KEEP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NULL at=1 net=10.0.0.0/8
        ROUTE at=2 net=10.0.0.0/8 port=P1
        PACKET at=3 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "1 ROUTE_SET 10.0.0.0/8 null", "2 ROUTE_SET 10.0.0.0/8 P1",
        "2 SUPPRESSED 10.0.0.0/8 5", "3 ARRIVE #1 P2 10.0.0.1 100", "3 DROP #1 NOROUTE", "5 REUSED 10.0.0.0/8",
        "END 6",
        "PACKET #1 DROPPED P2 - 3 0",
        "PORT P1 0 0 0 0 0", "PORT P2 1 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 0 2 1",
        "BLACKHOLE 0 0",
    ]


def test_damping_smoke_and_witnesses():
    smoke(["damping"])
    smoke(["damping", "blackhole", "unroute", "routeage", "routecache", "recursive", "pinning", "linkdown"],
          n_specs=10)
    found = witnessed_changes("damping")
    print(found)
    assert found.get("add", 0) >= 7, found
