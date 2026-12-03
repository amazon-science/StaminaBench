"""Route log on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

# 3 ports, fwd 2, FIFO. 10.0.0.0/8 is set at 0 (P1, created), at 2 (P2, another port) and at 3 (P2 again, the port
# it had); the ROUTE for P4, which the router lacks, writes ROUTE_FAILED. #1 and #2 take the route at 0 and 1, #3 in
# the forwarding step of tick 2, after the set of that tick, and #4 at 4.
WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    ROUTE at=2 net=10.0.0.0/8 port=P2
    PACKET at=2 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    ROUTE at=3 net=10.0.0.0/8 port=P2
    ROUTE at=3 net=30.0.0.0/8 port=P4
    PACKET at=4 in=P3 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
    END at=6
"""


def report(count, workload=WORKLOAD, features=None):
    out = run(spec_of(features={**(features or {}), "routelog": {"count": count}}), workload)
    return [line for line in out if line.startswith(("ROUTE ", "ROUTES"))]


def test_all():
    # ALL: the three ROUTE_SET events of 10.0.0.0/8 are sets, the last at 3; only #4 took it after that. 20.0.0.0/8 has
    # its creation only. ROUTES: 3 + 1 sets, 1 ROUTE_FAILED.
    out = run(spec_of(features={"routelog": {"count": "ALL"}}), WORKLOAD)
    assert out[:out.index("END 6")] == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 ARRIVE #1 P3 10.0.0.1 100", "0 FORWARD #1 P1",
        "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ARRIVE #2 P3 10.0.0.2 100", "1 FORWARD #2 P1", "1 SEND P1 #2",
        "2 SENT P1 #2", "2 ROUTE_SET 10.0.0.0/8 P2", "2 ARRIVE #3 P3 10.0.0.3 100", "2 FORWARD #3 P2", "2 SEND P2 #3",
        "3 SENT P2 #3", "3 ROUTE_SET 10.0.0.0/8 P2", "3 ROUTE_FAILED 30.0.0.0/8",
        "4 ARRIVE #4 P3 10.0.0.4 100", "4 FORWARD #4 P2", "4 SEND P2 #4",
        "5 SENT P2 #4",
    ]
    assert report("ALL") == ["ROUTE 10.0.0.0/8 P2 4 3 3 1", "ROUTE 20.0.0.0/8 P2 0 1 0 0", "ROUTES 4 1"]


def test_moves():
    # MOVES: the set at 3 names the port that the route had, so the last set is the one at 2, and #3 (forwarded after
    # it in the same tick) and #4 are its fresh hits.
    assert report("MOVES") == ["ROUTE 10.0.0.0/8 P2 4 2 2 2", "ROUTE 20.0.0.0/8 P2 0 1 0 0", "ROUTES 3 1"]


NULLS = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    NULL at=1 net=10.0.0.0/8
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    NULL at=2 net=10.0.0.0/8
    UNROUTE at=3 net=10.0.0.0/8
    ROUTE at=4 net=10.0.0.0/8 port=P1
    UNROUTE at=5 net=10.0.0.0/8
    ROUTE at=6 net=10.0.0.0/8 port=P1
    UNROUTE at=6 net=20.0.0.0/8
    NULL at=7 net=20.0.0.0/8
    PACKET at=7 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    END at=9
"""
NULL_FEATURES = {"blackhole": {"reply": "NONE"}, "unroute": {"queued": "KEEP"}}


def test_null_and_withdrawn_all():
    # ALL: 10.0.0.0/8 has five ROUTE_SET events (0, 1 and 2 null, 4 and 6 bringing it back), the last at 6; #1 hit
    # the null route at 1 and #2 took the route at 7, after the last set. The NULL at 7 creates 20.0.0.0/8. UNROUTE
    # commands write no ROUTE_SET and UNROUTE_FAILED is not counted.
    out = run(spec_of(features={**NULL_FEATURES, "routelog": {"count": "ALL"}}), NULLS)
    assert "1 DROP #1 NULLED" in out and "6 UNROUTE_FAILED 20.0.0.0/8" in out
    assert report("ALL", NULLS, NULL_FEATURES) == ["ROUTE 10.0.0.0/8 P1 2 ACTIVE 5 6 1",
                                                   "ROUTE 20.0.0.0/8 null 0 ACTIVE 1 7 0", "ROUTES 6 0"]


def test_null_and_withdrawn_moves():
    # MOVES: the sets of 10.0.0.0/8 are at 0 (created), 1 (P1 to null) and 4 (null to P1, the port that the withdrawn
    # route had was null); the NULL at 2 (null already) and the ROUTE at 6 (P1, the port that it had when withdrawn)
    # are not. Its fresh hits: #2 at 7.
    assert report("MOVES", NULLS, NULL_FEATURES) == ["ROUTE 10.0.0.0/8 P1 2 ACTIVE 3 4 1",
                                                     "ROUTE 20.0.0.0/8 null 0 ACTIVE 1 7 0", "ROUTES 4 0"]


def test_routelog_smoke_and_witnesses():
    smoke(["routelog", "ttl", "linkdown", "aging", "blackhole", "unroute", "routecache"], n_specs=10, n_workloads=10)
    found = witnessed_changes("routelog")
    assert found.get("add", 0) >= 9, found
    # Each spec has one of the two changes of `count`, the one away from its value.
    assert len(found) == 3 and sum(n for key, n in found.items() if key != "add") >= 9, found
