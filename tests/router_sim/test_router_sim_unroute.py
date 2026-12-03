"""Route withdrawal (unroute) on hand-derived workloads."""

from staminabench.benchmarks.router_sim.describe import describe_spec
from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=10.1.0.0/16 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.1.0.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.2.0.1 size=100 prio=2
    UNROUTE at=1 net=10.1.0.0/16
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.1.0.3 size=100 prio=2
    UNROUTE at=2 net=10.1.0.0/16
    UNROUTE at=2 net=10.9.0.0/16
    ROUTE at=3 net=10.1.0.0/16 port=P3
    PACKET at=3 in=P2 src=1.1.1.1 dst=10.1.0.4 size=100 prio=2
    END at=6
"""


def test_unroute_purge():
    # fwd 2, LONGEST. Tick 0: #1 and #2 take 10.1.0.0/16 (P1), #3 waits; P1 begins #1 (2 ticks). Tick 1: the UNROUTE
    # withdraws 10.1.0.0/16 and PURGE drops #2, queued with that route; #1, which P1 is sending, stays. #3 and #4 then
    # take 10.0.0.0/8, the only route left. Tick 2: the second UNROUTE fails (withdrawn already), and so does the one
    # for 10.9.0.0/16 (no route). Tick 3: the ROUTE brings 10.1.0.0/16 back with its number and its 2 hits, to P3;
    # #5 takes it.
    out = run(spec_of(features={"unroute": {"queued": "PURGE"}}), WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P1",
        "0 ARRIVE #1 P2 10.1.0.1 200", "0 ARRIVE #2 P2 10.1.0.2 100", "0 ARRIVE #3 P2 10.2.0.1 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 SEND P1 #1",
        "1 ROUTE_GONE 10.1.0.0/16", "1 DROP #2 WITHDRAWN", "1 ARRIVE #4 P2 10.1.0.3 100",
        "1 FORWARD #3 P1", "1 FORWARD #4 P1",
        "2 SENT P1 #1", "2 UNROUTE_FAILED 10.1.0.0/16", "2 UNROUTE_FAILED 10.9.0.0/16", "2 SEND P1 #3",
        "3 SENT P1 #3", "3 ROUTE_SET 10.1.0.0/16 P3", "3 ARRIVE #5 P2 10.1.0.4 100", "3 FORWARD #5 P3",
        "3 SEND P1 #4", "3 SEND P3 #5",
        "4 SENT P1 #4", "4 SENT P3 #5",
        "END 6",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 DROPPED P2 P1 1 1", "PACKET #3 SENT P2 P1 3 2",
        "PACKET #4 SENT P2 P1 4 2", "PACKET #5 SENT P2 P3 4 0",
        "PORT P1 0 3 400 1 4", "PORT P2 5 0 0 0 0", "PORT P3 0 1 100 0 1",
        "ROUTE 10.0.0.0/8 P1 2 ACTIVE", "ROUTE 10.1.0.0/16 P3 3 ACTIVE",
    ]


def test_unroute_keep():
    # KEEP: #2 stays queued at tick 1 and P1 sends it before #3 and #4.
    out = run(spec_of(features={"unroute": {"queued": "KEEP"}}), WORKLOAD)
    assert out[8:12] == ["1 ROUTE_GONE 10.1.0.0/16", "1 ARRIVE #4 P2 10.1.0.3 100", "1 FORWARD #3 P1",
                         "1 FORWARD #4 P1"]
    assert "2 SEND P1 #2" in out and "4 SEND P1 #4" in out
    assert "PACKET #2 SENT P2 P1 3 2" in out


def test_unroute_with_null_routes():
    # Both routes are withdrawn at tick 0. At tick 1 the ROUTE names P4, which a router of 2 ports lacks: it fails
    # and 10.0.0.0/8 stays withdrawn. The NULL brings 10.1.0.0/16 back as a null route: #1 takes it and is dropped,
    # #2 has no route (10.0.0.0/8 is withdrawn).
    spec = spec_of(ports=2, features={"unroute": {"queued": "KEEP"}, "blackhole": {"reply": "NONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P2
        UNROUTE at=0 net=10.1.0.0/16
        UNROUTE at=0 net=10.0.0.0/8
        ROUTE at=1 net=10.0.0.0/8 port=P4
        NULL at=1 net=10.1.0.0/16
        PACKET at=1 in=P1 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        PACKET at=1 in=P1 src=1.1.1.1 dst=10.2.0.1 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2", "0 ROUTE_GONE 10.1.0.0/16",
        "0 ROUTE_GONE 10.0.0.0/8",
        "1 ROUTE_FAILED 10.0.0.0/8", "1 ROUTE_SET 10.1.0.0/16 null", "1 ARRIVE #1 P1 10.1.0.1 100",
        "1 ARRIVE #2 P1 10.2.0.1 100", "1 DROP #1 NULLED", "1 DROP #2 NOROUTE",
        "END 3",
        "PACKET #1 DROPPED P1 - 1 0", "PACKET #2 DROPPED P1 - 1 0",
        "PORT P1 2 0 0 0 0", "PORT P2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 0 GONE", "ROUTE 10.1.0.0/16 null 1 ACTIVE",
        "BLACKHOLE 1 0",
    ]


def test_unroute_drops_a_group_packet_that_kept_its_route():
    # A packet keeps the route that a forwarding step found for it when a later step finds none. Tick 0: #2 is for
    # 224.0.0.4, which has no members, so it takes 0.0.0.0/0 (ROUTE), and the 300 bytes of #1 in the queue of P1 hold
    # it. Tick 1: P1 joins the group, and the forwarding step sends #2 to it with no route; its route stays 0.0.0.0/0.
    # Tick 2: the withdrawal of 0.0.0.0/0 drops it.
    spec = spec_of(features={"backpressure": {"high": 300, "slot": "USED", "order": "KEEP"},
                             "multicast": {"inport": "SKIP", "empty": "ROUTE"}, "unroute": {"queued": "PURGE"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=224.0.0.4 size=100 prio=2
        JOIN at=1 group=224.0.0.4 port=P1
        UNROUTE at=2 net=0.0.0.0/0
        END at=6
    """)
    assert out[:out.index("END 6")] == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P3 10.0.0.1 300", "0 ARRIVE #2 P3 224.0.0.4 100",
        "0 FORWARD #1 P1", "0 HELD #2 P1", "0 SEND P1 #1",
        "1 JOINED 224.0.0.4 P1", "1 FORWARD #2 P1",
        "2 ROUTE_GONE 0.0.0.0/0", "2 DROP #2 WITHDRAWN",
        "3 SENT P1 #1",
    ]
    text = describe_spec(spec)
    assert ("When a later forwarding step finds no route for a packet that has one, for example when it sends the "
            "packet to the member ports of its group (see Groups), its route stays the one found before.") in text
    assert ("A packet for which the forwarding step never found a route, such as a packet that every forwarding step "
            "that took it sent to the member ports of its group or a replica (see Groups), has no route") in text


def test_unroute_smoke_and_witnesses():
    smoke(["unroute", "linkdown", "blackhole", "ecmp", "spill"])
    found = witnessed_changes("unroute")
    assert found.get("add", 0) >= 7, found
    assert sum(n for key, n in found.items() if key.startswith("The queued packets")) >= 6, found
