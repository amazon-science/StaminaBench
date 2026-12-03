"""Draining (drain) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_drain_drop_and_off():
    # #1 and #2 take 10.1.0.0/16 to P2 at 0. DRAIN P2 at 1 (P2 is BUSY with #1 and keeps sending); the second DRAIN
    # fails, and so does RESUME P1 (not draining); DRAIN P1 then drains the IDLE, empty P1. #3 arrives on the draining
    # P2 and waits as usual; DROP keeps the route, so #3 takes it (hits 3) and is dropped DRAINED, with P2 as its out
    # port. At the end of the sending step of 1, P1 is IDLE and empty: OFF. P2 sends #1 (2) and #2 (3), and turns OFF
    # at the end of the sending step of 3. RESUME at 5 makes P2 IDLE; P4 is lacking. Off: P1 tallies 1 to 6, P2 3, 4.
    spec = spec_of(features={"drain": {"routes": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
        DRAIN at=1 port=P2
        DRAIN at=1 port=P2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.1.0.3 size=100 prio=2
        RESUME at=1 port=P1
        DRAIN at=1 port=P1
        RESUME at=5 port=P2
        RESUME at=5 port=P4
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "0 ARRIVE #1 P3 10.1.0.1 200", "0 ARRIVE #2 P3 10.1.0.2 100", "0 FORWARD #1 P2", "0 FORWARD #2 P2",
        "0 SEND P2 #1",
        "1 DRAIN P2", "1 DRAIN_FAILED P2", "1 ARRIVE #3 P2 10.1.0.3 100", "1 DRAIN_FAILED P1", "1 DRAIN P1",
        "1 DROP #3 DRAINED", "1 OFF P1",
        "2 SENT P2 #1", "2 SEND P2 #2",
        "3 SENT P2 #2", "3 OFF P2",
        "5 RESUMED P2", "5 DRAIN_FAILED P4",
        "END 7",
        "PACKET #1 SENT P3 P2 2 0", "PACKET #2 SENT P3 P2 3 2", "PACKET #3 DROPPED P2 P2 1 0",
        "PORT P1 0 0 0 0 0 6", "PORT P2 1 2 300 1 3 2", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 0", "ROUTE 10.1.0.0/16 P2 3",
    ]


def test_drain_avoid():
    # AVOID: P2 is draining from 0, so #1 leaves out 10.1.0.0/16 and takes 10.0.0.0/8 (P1); P2 turns OFF at the end
    # of the sending step of 0. At 1 P1 drains too: #2 has no route left and is dropped NOROUTE, and P1 (IDLE after
    # sending #1) turns OFF at the end of the sending step of 1.
    spec = spec_of(features={"drain": {"routes": "AVOID"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P2
        DRAIN at=0 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.1 size=100 prio=2
        DRAIN at=1 port=P1
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.2 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2", "0 DRAIN P2", "0 ARRIVE #1 P3 10.1.0.1 100",
        "0 FORWARD #1 P1", "0 SEND P1 #1", "0 OFF P2",
        "1 SENT P1 #1", "1 DRAIN P1", "1 ARRIVE #2 P3 10.1.0.2 100", "1 DROP #2 NOROUTE", "1 OFF P1",
        "END 3",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 DROPPED P3 - 1 0",
        "PORT P1 0 1 100 0 1 2", "PORT P2 0 0 0 0 0 3", "PORT P3 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 10.1.0.0/16 P2 0",
    ]


def test_drain_with_linkdown_and_gap():
    # P1 drains and is OFF at 0. DOWN at 1 takes the OFF port down; UP at 2 makes it IDLE, still draining and empty,
    # so it turns OFF again at the end of the sending step of 2. RESUME at 3 makes it IDLE; #1 enters its queue and is
    # sent at 4; then P1 is GAP (1 tick, ALL) in the tally of 4. Down: tally of 1; off: tallies of 0 and 2.
    spec = spec_of(features={"linkdown": {"queue": "KEEP", "routes": "KEEP"}, "gap": {"gap": 1, "small": "ALL"},
                             "drain": {"routes": "DROP"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        DRAIN at=0 port=P1
        DOWN at=1 port=P1
        UP at=2 port=P1
        RESUME at=3 port=P1
        PACKET at=3 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 DRAIN P1", "0 OFF P1",
        "1 LINK_DOWN P1",
        "2 LINK_UP P1", "2 OFF P1",
        "3 RESUMED P1", "3 ARRIVE #1 P2 10.0.0.1 100", "3 FORWARD #1 P1", "3 SEND P1 #1",
        "4 SENT P1 #1",
        "END 6",
        "PACKET #1 SENT P2 P1 4 0",
        "PORT P1 0 1 100 0 1 1 1 2", "PORT P2 1 0 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_drain_smoke_and_witnesses():
    smoke(["drain"])
    smoke(["drain", "linkdown", "noise", "gap", "routecache"], n_specs=10)
    found = witnessed_changes("drain")
    assert found.get("add", 0) >= 7, found
    assert found.get("Routes to a draining port are", 0) >= 7, found
