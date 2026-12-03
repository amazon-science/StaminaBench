"""Port order (portprio) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_portprio_busiest_both():
    # Tick 0, sending: P2 holds 300 bytes, P3 200, P1 100, so P2, P3, P1 begin in that order. Tick 1, transmission:
    # P2 holds #4 (200 bytes), P1 and P3 nothing: P2 then P1 in port order, so SENT P2 #2 before SENT P1 #1; sending:
    # P2 first again. Ticks 2 and 3: every queue is empty, so port order, and P1 comes first.
    spec = spec_of(fwd=4, features={"portprio": {"order": "BUSIEST", "steps": "BOTH"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        ROUTE at=0 net=30.0.0.0/8 port=P3
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=30.0.0.1 size=200 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=20.0.0.2 size=200 prio=2
        END at=4
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 ROUTE_SET 30.0.0.0/8 P3",
        "0 ARRIVE #1 P1 10.0.0.1 100", "0 ARRIVE #2 P1 20.0.0.1 100", "0 ARRIVE #3 P1 30.0.0.1 200",
        "0 ARRIVE #4 P1 20.0.0.2 200",
        "0 FORWARD #1 P1", "0 FORWARD #2 P2", "0 FORWARD #3 P3", "0 FORWARD #4 P2",
        "0 SEND P2 #2", "0 SEND P3 #3", "0 SEND P1 #1",
        "1 SENT P2 #2", "1 SENT P1 #1", "1 SEND P2 #4",
        "2 SENT P3 #3",
        "3 SENT P2 #4",
        "END 4",
        "PACKET #1 SENT P1 P1 1 0", "PACKET #2 SENT P1 P2 1 0", "PACKET #3 SENT P1 P3 2 0",
        "PACKET #4 SENT P1 P2 3 1",
        "PORT P1 4 1 100 0 1 2", "PORT P2 0 2 300 0 3 2", "PORT P3 0 1 200 0 2 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 20.0.0.0/8 P2 2", "ROUTE 30.0.0.0/8 P3 1",
    ]


def test_portprio_rotate_sending_with_lag():
    # With 3 ports the sending order of tick 1 is P2, P3, P1: P2 takes #1, the first packet of P1's queue, before P1
    # takes #2. The transmission step keeps port order. The first ports of ticks 0 to 4 are P1, P2, P3, P1, P2.
    spec = spec_of(features={"lag": {"share": "BOTH", "when": "ALWAYS"},
                             "portprio": {"order": "ROTATE", "steps": "SENDING"}})
    out = run(spec, """
        BOND at=0 port=P1 with=P2
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
        END at=5
    """)
    assert out == [
        "0 BONDED P1 P2", "0 ROUTE_SET 10.0.0.0/8 P1",
        "1 ARRIVE #1 P3 10.0.0.1 100", "1 ARRIVE #2 P3 10.0.0.2 200", "1 FORWARD #1 P1", "1 FORWARD #2 P1",
        "1 SEND P2 #1", "1 SEND P1 #2",
        "2 SENT P2 #1",
        "3 SENT P1 #2",
        "END 5",
        "PACKET #1 SENT P3 P2 2 0", "PACKET #2 SENT P3 P1 3 0",
        "PORT P1 0 1 200 0 2 P2 0 2", "PORT P2 0 1 100 0 1 P1 1 2", "PORT P3 2 0 0 0 0 - 0 1",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_portprio_rotate_both():
    # Tick 0 sends in the order P1, P2, P3; the transmission step of tick 1 takes P2 first, so SENT P2 #2 comes
    # before SENT P1 #1.
    spec = spec_of(features={"portprio": {"order": "ROTATE", "steps": "BOTH"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        END at=3
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2",
        "0 ARRIVE #1 P3 10.0.0.1 100", "0 ARRIVE #2 P3 20.0.0.1 100", "0 FORWARD #1 P1", "0 FORWARD #2 P2",
        "0 SEND P1 #1", "0 SEND P2 #2",
        "1 SENT P2 #2", "1 SENT P1 #1",
        "END 3",
        "PACKET #1 SENT P3 P1 1 0", "PACKET #2 SENT P3 P2 1 0",
        "PORT P1 0 1 100 0 1 1", "PORT P2 0 1 100 0 1 1", "PORT P3 2 0 0 0 0 1",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 20.0.0.0/8 P2 1",
    ]


def test_portprio_smoke_and_witnesses():
    smoke(["portprio", "lag", "mirror", "sharedbuf", "cutthrough", "drain", "deadline", "noise", "linkdown"],
          n_specs=10, n_workloads=10)
    found = witnessed_changes("portprio")
    assert found.get("add", 0) >= 8, found
    assert found.get("The sending step", 0) >= 7, found
    assert found.get("The transmission step", 0) >= 6, found
