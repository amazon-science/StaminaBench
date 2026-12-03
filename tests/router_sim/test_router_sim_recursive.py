"""Recursive routes (recursive) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_recursive_next():
    # LONGEST, RULE, NEXT. 20.0.0.0/8 goes via 10.1.0.9, whose via route is 10.1.0.0/16 (P2) at 0 and, once the ROUTE
    # of tick 1 moved it, P3. 30.0.0.0/8 goes via 40.0.0.1, which has no via route at 0 (no route matches it); at 1
    # it matches only 40.0.0.0/8, which is recursive and left out: so 30.0.0.0/8 is never a route of a packet, and #2
    # and #4 have no route. The via routes get no hits.
    spec = spec_of(features={"recursive": {"resolve": "RULE", "miss": "NEXT"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P2
        ROUTE at=0 net=20.0.0.0/8 port=P3 via=10.1.0.9
        ROUTE at=0 net=30.0.0.0/8 port=P1 via=40.0.0.1
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=30.0.0.1 size=100 prio=2
        ROUTE at=1 net=10.1.0.0/16 port=P3
        ROUTE at=1 net=40.0.0.0/8 port=P1 via=20.0.0.5
        PACKET at=1 in=P1 src=1.1.1.1 dst=20.0.0.2 size=100 prio=2
        PACKET at=1 in=P1 src=1.1.1.1 dst=30.0.0.2 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2", "0 ROUTE_SET 20.0.0.0/8 P3",
        "0 ROUTE_SET 30.0.0.0/8 P1", "0 ARRIVE #1 P3 20.0.0.1 100", "0 ARRIVE #2 P3 30.0.0.1 100",
        "0 VIA #1 P2", "0 FORWARD #1 P2", "0 DROP #2 NOROUTE", "0 SEND P2 #1",
        "1 SENT P2 #1", "1 ROUTE_SET 10.1.0.0/16 P3", "1 ROUTE_SET 40.0.0.0/8 P1", "1 ARRIVE #3 P1 20.0.0.2 100",
        "1 ARRIVE #4 P1 30.0.0.2 100", "1 VIA #3 P3", "1 FORWARD #3 P3", "1 DROP #4 NOROUTE", "1 SEND P3 #3",
        "2 SENT P3 #3",
        "END 3",
        "PACKET #1 SENT P3 P2 1 0", "PACKET #2 DROPPED P3 - 0 0", "PACKET #3 SENT P1 P3 2 0",
        "PACKET #4 DROPPED P1 - 1 0",
        "PORT P1 2 0 0 0 0", "PORT P2 0 1 100 0 1", "PORT P3 2 1 100 0 1",
        "ROUTE 10.0.0.0/8 P1 0 -", "ROUTE 10.1.0.0/16 P3 0 -", "ROUTE 20.0.0.0/8 - 2 10.1.0.9",
        "ROUTE 30.0.0.0/8 - 0 40.0.0.1", "ROUTE 40.0.0.0/8 - 0 20.0.0.5",
    ]


DROP_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=10.1.0.0/16 port=P2
    ROUTE at=0 net=20.0.0.0/8 port=P1 via=10.1.0.9
    ROUTE at=0 net=30.0.0.0/8 port=P1 via=50.0.0.1
    PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
    PACKET at=0 in=P3 src=1.1.1.1 dst=30.0.0.1 size=100 prio=2
    END at=2
"""


def test_recursive_rule_drop():
    # FIRST, RULE, DROP. The via route of 10.1.0.9 is, by FIRST, 10.0.0.0/8 (route 1, P1). 30.0.0.0/8 is a route of
    # #2 though 50.0.0.1 has no via route: #2 takes it, its hit grows, and it is dropped NOVIA with no out port.
    spec = spec_of(lookup="FIRST", features={"recursive": {"resolve": "RULE", "miss": "DROP"}})
    out = run(spec, DROP_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2", "0 ROUTE_SET 20.0.0.0/8 P1",
        "0 ROUTE_SET 30.0.0.0/8 P1", "0 ARRIVE #1 P3 20.0.0.1 100", "0 ARRIVE #2 P3 30.0.0.1 100",
        "0 VIA #1 P1", "0 FORWARD #1 P1", "0 DROP #2 NOVIA", "0 SEND P1 #1",
        "1 SENT P1 #1",
        "END 2",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 DROPPED P3 - 0 0",
        "PORT P1 0 1 100 0 1", "PORT P2 0 0 0 0 0", "PORT P3 2 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 0 -", "ROUTE 10.1.0.0/16 P2 0 -", "ROUTE 20.0.0.0/8 - 1 10.1.0.9",
        "ROUTE 30.0.0.0/8 - 1 50.0.0.1",
    ]


def test_recursive_longest():
    # LONGEST resolve: the via route is 10.1.0.0/16 (P2) whatever the lookup rule FIRST says.
    spec = spec_of(lookup="FIRST", features={"recursive": {"resolve": "LONGEST", "miss": "DROP"}})
    out = run(spec, DROP_WORKLOAD)
    assert out[6:10] == ["0 VIA #1 P2", "0 FORWARD #1 P2", "0 DROP #2 NOVIA", "0 SEND P2 #1"]


def test_recursive_with_down_ports_and_null_routes():
    # AVOID: at 0 the via route of 10.1.0.9 leaves out 10.1.0.0/16 (P2 is DOWN) and is 10.0.0.0/8 (P1); 20.0.0.0/8
    # goes to no port, so AVOID never leaves it out, and LONGEST takes it over 0.0.0.0/0. At 1 10.0.0.0/8 is null:
    # the via route is that null route, which gives no port, so 20.0.0.0/8 is left out and #2 takes 0.0.0.0/0 (P3).
    # At 2 P2 is up again: the via route is 10.1.0.0/16.
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "AVOID"}, "blackhole": {"reply": "NONE"},
                             "recursive": {"resolve": "RULE", "miss": "NEXT"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P2
        ROUTE at=0 net=20.0.0.0/8 port=P3 via=10.1.0.9
        ROUTE at=0 net=0.0.0.0/0 port=P3
        DOWN at=0 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        NULL at=1 net=10.0.0.0/8
        PACKET at=1 in=P3 src=1.1.1.1 dst=20.0.0.2 size=100 prio=2
        UP at=2 port=P2
        PACKET at=2 in=P3 src=1.1.1.1 dst=20.0.0.3 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2", "0 ROUTE_SET 20.0.0.0/8 P3",
        "0 ROUTE_SET 0.0.0.0/0 P3", "0 LINK_DOWN P2", "0 ARRIVE #1 P3 20.0.0.1 100", "0 VIA #1 P1",
        "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 ROUTE_SET 10.0.0.0/8 null", "1 ARRIVE #2 P3 20.0.0.2 100", "1 FORWARD #2 P3",
        "1 SEND P3 #2",
        "2 SENT P3 #2", "2 LINK_UP P2", "2 ARRIVE #3 P3 20.0.0.3 100", "2 VIA #3 P2", "2 FORWARD #3 P2",
        "2 SEND P2 #3",
        "3 SENT P2 #3",
        "END 4",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P3 2 0", "PACKET #3 SENT P3 P2 3 0",
        "PORT P1 0 1 100 0 1 0", "PORT P2 0 1 100 0 1 2", "PORT P3 3 1 100 0 1 0",
        "ROUTE 10.0.0.0/8 null 0 -", "ROUTE 10.1.0.0/16 P2 0 -", "ROUTE 20.0.0.0/8 - 2 10.1.0.9",
        "ROUTE 0.0.0.0/0 P3 1 -",
        "BLACKHOLE 0 0",
    ]


def test_recursive_second_port_and_route_change():
    # ecmp HASH: 1.1.1.1 + 20.0.0.1 has the sum 25, odd, so #1 goes to the second port P3 of the recursive route
    # instead of P2, the port that the via gave. At 1 a ROUTE without `via` makes 20.0.0.0/8 an ordinary route to P1
    # with no second port.
    spec = spec_of(features={"ecmp": {"pick": "HASH"}, "recursive": {"resolve": "RULE", "miss": "NEXT"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P2
        ROUTE at=0 net=20.0.0.0/8 port=P1 via=10.0.0.1 alt=P3
        PACKET at=0 in=P1 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        ROUTE at=1 net=20.0.0.0/8 port=P1
        PACKET at=1 in=P2 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P2", "0 ROUTE_SET 20.0.0.0/8 P1", "0 ARRIVE #1 P1 20.0.0.1 100", "0 VIA #1 P2",
        "0 FORWARD #1 P3", "0 SEND P3 #1",
        "1 SENT P3 #1", "1 ROUTE_SET 20.0.0.0/8 P1", "1 ARRIVE #2 P2 20.0.0.1 100", "1 FORWARD #2 P1",
        "1 SEND P1 #2",
        "2 SENT P1 #2",
        "END 3",
        "PACKET #1 SENT P1 P3 1 0", "PACKET #2 SENT P2 P1 2 0",
        "PORT P1 1 1 100 0 1", "PORT P2 1 0 0 0 0", "PORT P3 0 1 100 0 1",
        "ROUTE 10.0.0.0/8 P2 0 - 0 -", "ROUTE 20.0.0.0/8 P1 2 - 1 -",
    ]


def test_recursive_smoke_and_witnesses():
    smoke(["recursive"])
    smoke(["recursive", "linkdown", "vlan", "drain", "metric", "rpf", "blackhole", "unroute", "ecmp", "spill",
           "routecache", "routeage", "damping", "pinning", "tunnel", "arp"], n_specs=10)
    found = witnessed_changes("recursive")
    print(found)
    assert found.get("add", 0) >= 7, found
