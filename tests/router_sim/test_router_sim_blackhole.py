"""Null routes (blackhole) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_blackhole_reply():
    # The NULL of tick 0 creates route 3, null. #1 takes it (LONGEST), its hits grow, it is dropped and gets the
    # unreachable reply #3, from 10.1.0.1 to 20.0.0.5, 64 bytes, priority 2, which waits until the next forwarding
    # step. At tick 1, 20.0.0.0/8 becomes null; #3 takes it and is dropped with no reply, as the router created it.
    # At tick 2 the ROUTE makes 10.1.0.0/16 go to P2 again, keeping its hit, and #4 takes it.
    spec = spec_of(features={"blackhole": {"reply": "SEND"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        NULL at=0 net=10.1.0.0/16
        PACKET at=0 in=P3 src=20.0.0.5 dst=10.1.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=20.0.0.6 dst=10.2.0.1 size=100 prio=3
        NULL at=1 net=20.0.0.0/8
        ROUTE at=2 net=10.1.0.0/16 port=P2
        PACKET at=2 in=P3 src=20.0.0.5 dst=10.1.0.9 size=100 prio=1
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 ROUTE_SET 10.1.0.0/16 null",
        "0 ARRIVE #1 P3 10.1.0.1 300", "0 ARRIVE #2 P3 10.2.0.1 100", "0 DROP #1 NULLED", "0 UNREACH #3 #1",
        "0 FORWARD #2 P1", "0 SEND P1 #2",
        "1 SENT P1 #2", "1 ROUTE_SET 20.0.0.0/8 null", "1 DROP #3 NULLED",
        "2 ROUTE_SET 10.1.0.0/16 P2", "2 ARRIVE #4 P3 10.1.0.9 100", "2 FORWARD #4 P2", "2 SEND P2 #4",
        "3 SENT P2 #4",
        "END 4",
        "PACKET #1 DROPPED P3 - 0 0", "PACKET #2 SENT P3 P1 1 0", "PACKET #3 DROPPED P3 - 1 1",
        "PACKET #4 SENT P3 P2 3 0",
        "PORT P1 0 1 100 0 1", "PORT P2 0 1 100 0 1", "PORT P3 3 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 20.0.0.0/8 null 1", "ROUTE 10.1.0.0/16 P2 2",
        "BLACKHOLE 2 1",
    ]


def test_blackhole_linkdown_avoid():
    # FIRST and AVOID: at tick 0, 10.0.0.0/8 (P1, DOWN) is left out, but the null route never is: #1 takes it. At
    # tick 1, P1 is back, and FIRST takes 10.0.0.0/8, the oldest, for #2.
    spec = spec_of(lookup="FIRST", features={"linkdown": {"queue": "KEEP", "routes": "AVOID"},
                                             "blackhole": {"reply": "NONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        NULL at=0 net=10.1.0.0/16
        DOWN at=0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        UP at=1 port=P1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 null", "0 LINK_DOWN P1",
        "0 ARRIVE #1 P2 10.1.0.1 100", "0 DROP #1 NULLED",
        "1 LINK_UP P1", "1 ARRIVE #2 P2 10.1.0.2 100", "1 FORWARD #2 P1", "1 SEND P1 #2",
        "2 SENT P1 #2",
        "END 3",
        "PACKET #1 DROPPED P2 - 0 0", "PACKET #2 SENT P2 P1 2 0",
        "PORT P1 0 1 100 0 1 1", "PORT P2 2 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 10.1.0.0/16 null 1",
        "BLACKHOLE 1 0",
    ]


def test_blackhole_ttl_reply_and_second_port():
    # #1 has ttl 1: it is dropped for its hop limit and gets the reply #2 of Hop limits, to 20.0.0.5, whose route is
    # null: #2 is dropped at tick 1 and gets no unreachable reply. The NULL of tick 1 takes the second port of
    # 10.0.0.0/8 away.
    spec = spec_of(features={"ttl": {"reply": "SEND", "rprio": 1}, "ecmp": {"pick": "HASH"},
                             "blackhole": {"reply": "SEND"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
        NULL at=0 net=20.0.0.0/8
        PACKET at=0 in=P3 src=20.0.0.5 dst=10.0.0.1 size=100 prio=2 ttl=1
        NULL at=1 net=10.0.0.0/8
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 null", "0 ARRIVE #1 P3 10.0.0.1 100",
        "0 DROP #1 TTL", "0 REPLY #2 #1",
        "1 ROUTE_SET 10.0.0.0/8 null", "1 DROP #2 NULLED",
        "END 3",
        "PACKET #1 DROPPED P3 - 0 0 0", "PACKET #2 DROPPED P3 - 1 1 -",
        "PORT P1 0 0 0 0 0", "PORT P2 0 0 0 0 0", "PORT P3 1 0 0 0 0",
        "ROUTE 10.0.0.0/8 null 0 - 0", "ROUTE 20.0.0.0/8 null 1 - 0",
        "TTL 1 1", "BLACKHOLE 1 0",
    ]


def test_blackhole_smoke_and_witnesses():
    smoke(["blackhole", "linkdown", "ttl", "metric", "unroute", "ecmp", "spill"])
    found = witnessed_changes("blackhole")
    assert found.get("add", 0) >= 7, found
    assert found.get("A packet that a null route drops", 0) >= 6, found
