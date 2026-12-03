"""Source checks on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

RPF_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    ROUTE at=0 net=20.0.0.0/8 port=P2
    ROUTE at=0 net=20.5.0.0/16 port=P3
    PACKET at=0 in=P2 src=20.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=0 in=P2 src=20.5.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=0 in=P1 src=30.0.0.1 dst=20.0.0.1 size=100 prio=2
    END at=3
"""


def test_rpf_strict():
    # LONGEST, fwd 3. The source route of #1 (20.1.1.1) is 20.0.0.0/8 to P2, its in port: it passes. The source route
    # of #2 (20.5.1.1) is 20.5.0.0/16 to P3, not its in port P2: SPOOFED. #3 has no source route: SPOOFED. Source
    # routes get no hits.
    out = run(spec_of(fwd=3, features={"rpf": {"mode": "STRICT", "default": "USE"}}), RPF_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 ROUTE_SET 20.5.0.0/16 P3",
        "0 ARRIVE #1 P2 10.0.0.1 100", "0 ARRIVE #2 P2 10.0.0.2 100", "0 ARRIVE #3 P1 20.0.0.1 100",
        "0 FORWARD #1 P1", "0 DROP #2 SPOOFED", "0 DROP #3 SPOOFED", "0 SEND P1 #1",
        "1 SENT P1 #1",
        "END 3",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 DROPPED P2 - 0 0", "PACKET #3 DROPPED P1 - 0 0",
        "PORT P1 1 1 100 0 1 1", "PORT P2 2 0 0 0 0 1", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 20.0.0.0/8 P2 0", "ROUTE 20.5.0.0/16 P3 0",
    ]


def test_rpf_loose():
    # LOOSE: #2 has a source route, so it passes whatever its port; #3 still has none.
    out = run(spec_of(fwd=3, features={"rpf": {"mode": "LOOSE", "default": "USE"}}), RPF_WORKLOAD)
    assert out[6:] == [
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 DROP #3 SPOOFED", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 SEND P1 #2",
        "2 SENT P1 #2",
        "END 3",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 2 1", "PACKET #3 DROPPED P1 - 0 0",
        "PORT P1 1 2 200 0 2 1", "PORT P2 2 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2", "ROUTE 20.0.0.0/8 P2 0", "ROUTE 20.5.0.0/16 P3 0",
    ]


def test_rpf_ignore_default_and_down_port():
    # STRICT, IGNORE, linkdown AVOID, fwd 1. #1's source 99.0.0.1 matches only the default route, which is never a
    # source route: SPOOFED (with USE it would pass, as the default route goes to P2, its in port). #2 waits; at tick 1
    # P3 goes down before the forwarding step, so the source lookup of #2 (10.1.0.9) leaves out 10.1.0.0/16 to P3
    # and finds 10.0.0.0/8 to P1, not its in port P3: SPOOFED. At tick 2 #3 arrives on P1 with the same source: its
    # source route is 10.0.0.0/8 to P1, so it passes, and its destination route is 10.0.0.0/8 too (P3 is DOWN).
    spec = spec_of(fwd=1, features={"rpf": {"mode": "STRICT", "default": "IGNORE"},
                                    "linkdown": {"queue": "KEEP", "routes": "AVOID"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P2
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P3
        PACKET at=0 in=P2 src=99.0.0.1 dst=10.0.0.5 size=100 prio=2
        PACKET at=0 in=P3 src=10.1.0.9 dst=99.0.0.2 size=100 prio=2
        DOWN at=1 port=P3
        PACKET at=2 in=P1 src=10.1.0.9 dst=10.1.0.3 size=100 prio=2
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P2", "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P3",
        "0 ARRIVE #1 P2 10.0.0.5 100", "0 ARRIVE #2 P3 99.0.0.2 100", "0 DROP #1 SPOOFED",
        "1 LINK_DOWN P3", "1 DROP #2 SPOOFED",
        "2 ARRIVE #3 P1 10.1.0.3 100", "2 FORWARD #3 P1", "2 SEND P1 #3",
        "3 SENT P1 #3",
        "END 4",
        "PACKET #1 DROPPED P2 - 0 0", "PACKET #2 DROPPED P3 - 1 1", "PACKET #3 SENT P1 P1 3 0",
        "PORT P1 1 1 100 0 1 0 0", "PORT P2 1 0 0 0 0 1 0", "PORT P3 1 0 0 0 0 1 3",
        "ROUTE 0.0.0.0/0 P2 0", "ROUTE 10.0.0.0/8 P1 1", "ROUTE 10.1.0.0/16 P3 0",
    ]


def test_rpf_smoke_and_witnesses():
    smoke(["rpf"])
    smoke(["rpf", "local", "acl", "police", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("rpf")
    assert found.get("add", 0) >= 8, found
    assert found.get("A packet is", 0) >= 7, found  # mode
    default = found.get("A route whose network has length 0 is", 0) + found.get(
        "A route whose network has length 0 can", 0)
    assert default >= 6, found
