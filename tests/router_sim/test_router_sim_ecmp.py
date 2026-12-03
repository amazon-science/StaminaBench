"""Equal-cost paths (ecmp) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_ecmp_hash():
    # 10.0.0.0/8 has the second port P2. 20.0.0.0/8 names its own port as `alt` and 30.0.0.0/8 names P4, which the
    # router lacks: neither has a second port. Sums: #1 1+0+0+1 + 10+0+0+1 = 13, odd: P2; #2 2 + 12 = 14, even: P1.
    out = run(spec_of(fwd=4, features={"ecmp": {"pick": "HASH"}}), """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
        ROUTE at=0 net=20.0.0.0/8 port=P1 alt=P1
        ROUTE at=0 net=30.0.0.0/8 port=P2 alt=P4
        PACKET at=0 in=P3 src=1.0.0.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.0.0.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.0.0.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.0.0.2 dst=30.0.0.1 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P1", "0 ROUTE_SET 30.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 20.0.0.1 100",
        "0 ARRIVE #4 P3 30.0.0.1 100",
        "0 FORWARD #1 P2", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P2", "0 SEND P1 #2", "0 SEND P2 #1",
        "1 SENT P1 #2", "1 SENT P2 #1", "1 SEND P1 #3", "1 SEND P2 #4",
        "2 SENT P1 #3", "2 SENT P2 #4",
        "END 3",
        "PACKET #1 SENT P3 P2 1 0", "PACKET #2 SENT P3 P1 1 0", "PACKET #3 SENT P3 P1 2 1",
        "PACKET #4 SENT P3 P2 2 1",
        "PORT P1 0 2 200 0 2", "PORT P2 0 2 200 0 2", "PORT P3 4 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2 P2 1", "ROUTE 20.0.0.0/8 P1 1 - 0", "ROUTE 30.0.0.0/8 P2 1 - 0",
    ]


def test_ecmp_least_and_linkdown_avoid():
    # LEAST, the forwarding step before the sending step. Tick 0: #1 finds both queues empty: P1. #2: P1 has 300
    # bytes, P2 0: P2; #3: 300 against 100: P2; #4: 300 against 200: P2. Tick 1: P2 sent #2 and goes DOWN, keeping
    # #3 and #4. Under AVOID, #5 goes to P1 without a pick, as the second port is DOWN. Tick 2: the ROUTE without
    # `alt` takes the second port away. Tick 3: P2 comes back.
    spec = spec_of(fwd=4, features={"linkdown": {"queue": "KEEP", "routes": "AVOID"}, "ecmp": {"pick": "LEAST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
        DOWN at=1 port=P2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.5 size=100 prio=2
        ROUTE at=2 net=10.0.0.0/8 port=P1
        PACKET at=2 in=P3 src=1.1.1.1 dst=10.0.0.6 size=100 prio=2
        UP at=3 port=P2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P3 10.0.0.1 300", "0 ARRIVE #2 P3 10.0.0.2 100", "0 ARRIVE #3 P3 10.0.0.3 100",
        "0 ARRIVE #4 P3 10.0.0.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 FORWARD #3 P2", "0 FORWARD #4 P2", "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P2 #2", "1 LINK_DOWN P2", "1 ARRIVE #5 P3 10.0.0.5 100", "1 FORWARD #5 P1",
        "2 ROUTE_SET 10.0.0.0/8 P1", "2 ARRIVE #6 P3 10.0.0.6 100", "2 FORWARD #6 P1",
        "3 SENT P1 #1", "3 LINK_UP P2", "3 SEND P1 #5", "3 SEND P2 #3",
        "4 SENT P1 #5", "4 SENT P2 #3", "4 SEND P1 #6", "4 SEND P2 #4",
        "5 SENT P1 #6", "5 SENT P2 #4",
        "END 6",
        "PACKET #1 SENT P3 P1 3 0", "PACKET #2 SENT P3 P2 1 0", "PACKET #3 SENT P3 P2 4 3",
        "PACKET #4 SENT P3 P2 5 4", "PACKET #5 SENT P3 P1 4 2", "PACKET #6 SENT P3 P1 5 2",
        "PORT P1 0 3 500 0 5 0", "PORT P2 0 3 300 0 3 2", "PORT P3 6 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 6 - 3",
    ]


DOWN_WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1 alt=P2
    DOWN at=0 port=P2
    PACKET at=0 in=P1 src=1.0.0.1 dst=10.0.0.1 size=100 prio=2
    UP at=2 port=P2
    END at=4
"""


def test_ecmp_linkdown_keep_and_avoid():
    # The sum of #1 is 13, odd: its pick is P2. Under KEEP it goes to P2, which is DOWN, and waits there until
    # the UP; under AVOID no pick is made and it goes to P1.
    spec = spec_of(ports=2, features={"linkdown": {"queue": "KEEP", "routes": "KEEP"}, "ecmp": {"pick": "HASH"}})
    assert run(spec, DOWN_WORKLOAD) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 LINK_DOWN P2", "0 ARRIVE #1 P1 10.0.0.1 100", "0 FORWARD #1 P2",
        "2 LINK_UP P2", "2 SEND P2 #1",
        "3 SENT P2 #1",
        "END 4",
        "PACKET #1 SENT P1 P2 3 2",
        "PORT P1 1 0 0 0 0 0", "PORT P2 0 1 100 0 1 2",
        "ROUTE 10.0.0.0/8 P1 1 P2 1",
    ]
    spec = spec_of(ports=2, features={"linkdown": {"queue": "KEEP", "routes": "AVOID"}, "ecmp": {"pick": "HASH"}})
    out = run(spec, DOWN_WORKLOAD)
    assert out[3:5] == ["0 FORWARD #1 P1", "0 SEND P1 #1"]
    assert out[-1] == "ROUTE 10.0.0.0/8 P1 1 P2 0"


def test_ecmp_smoke_and_witnesses():
    smoke(["ecmp", "linkdown", "spill", "blackhole", "metric"])
    found = witnessed_changes("ecmp")
    assert found.get("add", 0) >= 7, found
    assert found.get("A packet of a route with a second port", 0) >= 6, found
