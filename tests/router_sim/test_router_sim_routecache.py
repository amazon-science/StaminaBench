"""Route cache (routecache) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
    ROUTE at=1 net=10.1.0.0/16 port=P2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.2.0.1 size=100 prio=2
    PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
    END at=4
"""


def test_routecache_keep_free():
    # #1 misses and caches 10.1.0.1 -> 10.0.0.0/8; #2 hits. KEEP: the new /16 at 1 leaves the cache, so #3 hits the
    # /8 although LONGEST would give the /16. #4 (10.1.0.2) misses: /16, first in cache. #5 (10.2.0.1) misses: /8,
    # first; the cache holds 3 > 2 entries, so 10.1.0.1 (last) leaves. #6 (10.1.0.1) misses: /16, first; 10.1.0.2
    # leaves. FREE: fwd 4 takes all four at 1. Hits 2, misses 4.
    spec = spec_of(fwd=4, features={"routecache": {"size": 2, "flush": "KEEP", "cost": "FREE"}})
    assert run(spec, WORKLOAD) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.1.0.1 100", "0 ARRIVE #2 P3 10.1.0.1 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ROUTE_SET 10.1.0.0/16 P2",
        "1 ARRIVE #3 P3 10.1.0.1 100", "1 ARRIVE #4 P3 10.1.0.2 100", "1 ARRIVE #5 P3 10.2.0.1 100",
        "1 ARRIVE #6 P3 10.1.0.1 100",
        "1 FORWARD #3 P1", "1 FORWARD #4 P2", "1 FORWARD #5 P1", "1 FORWARD #6 P2", "1 SEND P1 #2", "1 SEND P2 #4",
        "2 SENT P1 #2", "2 SENT P2 #4", "2 SEND P1 #3", "2 SEND P2 #6",
        "3 SENT P1 #3", "3 SENT P2 #6", "3 SEND P1 #5",
        "END 4",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P1 2 1", "PACKET #3 SENT P3 P1 3 1",
        "PACKET #4 SENT P3 P2 2 0", "PACKET #5 SENDING P3 P1 - 2", "PACKET #6 SENT P3 P2 3 1",
        "PORT P1 0 3 300 0 4", "PORT P2 0 2 200 0 2", "PORT P3 6 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 4", "ROUTE 10.1.0.0/16 P2 2",
        "CACHE 2 4", "CACHED 10.1.0.1 10.1.0.0/16", "CACHED 10.2.0.1 10.0.0.0/8",
    ]


def test_routecache_flush_slot():
    # SLOT, fwd 4: at 0 #1 misses (4 - 1 - 1 = 2 left) and #2 hits (1 left). FLUSH: the ROUTE_SET at 1 empties the
    # cache. #3 and #4 miss (the /16, to P2), each taking two of the four, so #5 and #6 wait. At 2 both miss again:
    # #5 caches 10.2.0.1 -> /8 and pushes out 10.1.0.1, then #6 caches 10.1.0.1 -> /16 and pushes out 10.1.0.2.
    # P2 sends #3, then #4 (queued before #6). Hits 1, misses 5.
    spec = spec_of(fwd=4, features={"routecache": {"size": 2, "flush": "FLUSH", "cost": "SLOT"}})
    assert run(spec, WORKLOAD) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P3 10.1.0.1 100", "0 ARRIVE #2 P3 10.1.0.1 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ROUTE_SET 10.1.0.0/16 P2",
        "1 ARRIVE #3 P3 10.1.0.1 100", "1 ARRIVE #4 P3 10.1.0.2 100", "1 ARRIVE #5 P3 10.2.0.1 100",
        "1 ARRIVE #6 P3 10.1.0.1 100",
        "1 FORWARD #3 P2", "1 FORWARD #4 P2", "1 SEND P1 #2", "1 SEND P2 #3",
        "2 SENT P1 #2", "2 SENT P2 #3", "2 FORWARD #5 P1", "2 FORWARD #6 P2", "2 SEND P1 #5", "2 SEND P2 #4",
        "3 SENT P1 #5", "3 SENT P2 #4", "3 SEND P2 #6",
        "END 4",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P1 2 1", "PACKET #3 SENT P3 P2 2 0",
        "PACKET #4 SENT P3 P2 3 1", "PACKET #5 SENT P3 P1 3 1", "PACKET #6 SENDING P3 P2 - 2",
        "PORT P1 0 3 300 0 3", "PORT P2 0 2 200 0 3", "PORT P3 6 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3", "ROUTE 10.1.0.0/16 P2 3",
        "CACHE 1 5", "CACHED 10.1.0.1 10.1.0.0/16", "CACHED 10.2.0.1 10.0.0.0/8",
    ]


def test_routecache_down_port_avoid():
    # linkdown AVOID: at 1 the cached /8 goes to the DOWN P1, so it is not a route of #2: #2 misses, takes 0.0.0.0/0
    # (P2), and its entry now holds that route.
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "AVOID"},
                             "routecache": {"size": 2, "flush": "KEEP", "cost": "FREE"}})
    assert run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=0.0.0.0/0 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        DOWN at=1 port=P1
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        END at=3
    """) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 0.0.0.0/0 P2", "0 ARRIVE #1 P3 10.1.0.1 100", "0 FORWARD #1 P1",
        "0 SEND P1 #1",
        "1 SENT P1 #1", "1 LINK_DOWN P1", "1 ARRIVE #2 P3 10.1.0.1 100", "1 FORWARD #2 P2", "1 SEND P2 #2",
        "2 SENT P2 #2",
        "END 3",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P2 2 0",
        "PORT P1 0 1 100 0 1 2", "PORT P2 0 1 100 0 1 0", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 0.0.0.0/0 P2 1",
        "CACHE 0 2", "CACHED 10.1.0.1 0.0.0.0/0",
    ]


def test_routecache_smoke_and_witnesses():
    smoke(["routecache"])
    smoke(["routecache", "linkdown", "drain", "ttl"], n_specs=10)
    found = witnessed_changes("routecache")
    assert found.get("add", 0) >= 7, found
    for key in ("A ROUTE command", "A packet that misses the route cache"):
        assert found.get(key, 0) >= 7, found
