"""Half duplex (halfduplex) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_halfduplex_drop():
    # #1 keeps P1 BUSY in the tallies of 0 and 1 (200 bytes, sent at 2). #2 comes to P1 at 1: no ARRIVE, dropped
    # COLLISION, with no out port. #3 comes at 2, after the transmission step made P1 IDLE: it arrives as usual.
    spec = spec_of(fwd=2, features={"halfduplex": {"mode": "DROP", "hold": 1, "release": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
        PACKET at=1 in=P1 src=2.2.2.2 dst=10.0.0.2 size=100 prio=2
        PACKET at=2 in=P1 src=2.2.2.2 dst=10.0.0.3 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 200", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 DROP #2 COLLISION",
        "2 SENT P1 #1", "2 ARRIVE #3 P1 10.0.0.3 100", "2 FORWARD #3 P1", "2 SEND P1 #3",
        "3 SENT P1 #3",
        "END 5",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 DROPPED P1 - 1 0", "PACKET #3 SENT P1 P1 3 0",
        "PORT P1 1 2 300 0 3 1 0", "PORT P2 1 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_halfduplex_defer():
    # hold 1: #2 is deferred at 1, #3 finds the buffer full and is dropped COLLISION. #1 (300 bytes) is sent at 3;
    # at the start of the commands step of 3 P1 is IDLE and #2 arrives, before the PACKET command of #4, which finds
    # P1 IDLE with an empty buffer. Both are forwarded at 3; #4 waits in the tally of 3.
    spec = spec_of(fwd=2, features={"halfduplex": {"mode": "DEFER", "hold": 1, "release": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=1 in=P1 src=2.2.2.2 dst=10.0.0.2 size=100 prio=2
        PACKET at=1 in=P1 src=2.2.2.2 dst=10.0.0.3 size=100 prio=2
        PACKET at=3 in=P1 src=2.2.2.2 dst=10.0.0.4 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 DEFER #2 P1", "1 DROP #3 COLLISION",
        "3 SENT P1 #1", "3 ARRIVE #2 P1 10.0.0.2 100", "3 ARRIVE #4 P1 10.0.0.4 100", "3 FORWARD #2 P1",
        "3 FORWARD #4 P1", "3 SEND P1 #2",
        "4 SENT P1 #2", "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 6",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 SENT P1 P1 4 0", "PACKET #3 DROPPED P1 - 1 0",
        "PACKET #4 SENT P1 P1 5 1",
        "PORT P1 2 3 500 0 5 1 1", "PORT P2 1 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_halfduplex_defer_one_with_linkdown():
    # hold 2, ONE: #2 and #3 are deferred at 1. The DOWN at 2 drops #1; #4 comes to the DOWN port, which is not
    # BUSY, but its buffer is full: COLLISION. At the start of the commands steps of 3 and 4 the DOWN port lets one
    # packet arrive, and each is dropped DOWN right after its ARRIVE event, before the UP at 4.
    spec = spec_of(fwd=2, features={"linkdown": {"queue": "KEEP", "routes": "KEEP"},
                                    "halfduplex": {"mode": "DEFER", "hold": 2, "release": "ONE"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=1 in=P1 src=2.2.2.2 dst=10.0.0.2 size=100 prio=2
        PACKET at=1 in=P1 src=2.2.2.2 dst=10.0.0.3 size=100 prio=2
        DOWN at=2 port=P1
        PACKET at=2 in=P1 src=2.2.2.2 dst=10.0.0.4 size=100 prio=2
        UP at=4 port=P1
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 DEFER #2 P1", "1 DEFER #3 P1",
        "2 LINK_DOWN P1", "2 DROP #1 DOWN", "2 DROP #4 COLLISION",
        "3 ARRIVE #2 P1 10.0.0.2 100", "3 DROP #2 DOWN",
        "4 ARRIVE #3 P1 10.0.0.3 100", "4 DROP #3 DOWN", "4 LINK_UP P1",
        "END 7",
        "PACKET #1 DROPPED P2 P1 2 0", "PACKET #2 DROPPED P1 - 3 0", "PACKET #3 DROPPED P1 - 4 0",
        "PACKET #4 DROPPED P1 - 2 0",
        "PORT P1 2 0 0 1 2 2 1 2", "PORT P2 1 0 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_halfduplex_smoke_and_witnesses():
    smoke(["halfduplex"])
    smoke(["halfduplex", "linkdown", "ingresscap", "ratelimit", "remark", "vlan", "mirror", "aging", "latency"],
          n_specs=10, seed=1)
    found = witnessed_changes("halfduplex")
    assert found.get("add", 0) >= 8, found
    assert found.get("A packet that comes to a busy port", 0) + found.get("A packet that comes to a busy port is", 0) >= 8
