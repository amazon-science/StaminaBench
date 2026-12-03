"""Time slots (slots) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_slots_round():
    # 3 ports, ROUND, 1 tick: P2 has the ticks 1, 4, 7. It begins #1 (4 ticks) at 1, sends it at 5; at 4 it is BUSY
    # with #2 queued: an unused tick. It begins #2 at 7.
    spec = spec_of(fwd=2, features={"slots": {"cycle": "ROUND", "width": 1}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=400 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=9
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P2", "0 ARRIVE #1 P1 10.0.0.1 400", "0 ARRIVE #2 P1 10.0.0.2 100",
        "0 FORWARD #1 P2", "0 FORWARD #2 P2",
        "1 SEND P2 #1", "5 SENT P2 #1", "7 SEND P2 #2", "8 SENT P2 #2",
        "END 9",
        "PACKET #1 SENT P1 P2 5 1", "PACKET #2 SENT P1 P2 8 7",
        "PORT P1 2 0 0 0 0 0", "PORT P2 0 2 500 0 5 1", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P2 2",
    ]


def test_slots_even_width_2():
    # EVEN, 2 ticks: ticks 0, 1, 4, 5 are in even slots (every port), 2, 3, 6 in odd ones (P1 alone). P2 sends #1 and
    # #2 at 0 and 1, waits through 2 and 3, sends #3 and #4 at 4 and 5. Its ticks 0, 1, 4, 5 are all used.
    spec = spec_of(fwd=4, features={"slots": {"cycle": "EVEN", "width": 2}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
        END at=7
    """)
    assert out[9:] == [
        "0 SEND P2 #1", "1 SENT P2 #1", "1 SEND P2 #2", "2 SENT P2 #2",
        "4 SEND P2 #3", "5 SENT P2 #3", "5 SEND P2 #4", "6 SENT P2 #4",
        "END 7",
        "PACKET #1 SENT P1 P2 1 0", "PACKET #2 SENT P1 P2 2 1", "PACKET #3 SENT P1 P2 5 4",
        "PACKET #4 SENT P1 P2 6 5",
        "PORT P1 4 0 0 0 0 0", "PORT P2 0 4 400 0 4 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P2 4",
    ]


def test_slots_split_cutthrough():
    # SPLIT, 1 tick, 3 ports: even ticks belong to P1 and P3, odd ticks to P2. #1 enters the empty queue of P2 at 0
    # but cannot cut through (tick 0 is not P2's); P2 sends it at 1. #2 enters at 3, a tick of P2: it cuts through.
    spec = spec_of(fwd=2, features={"slots": {"cycle": "SPLIT", "width": 1},
                                    "cutthrough": {"extra": 0, "size": 200, "prios": "ALL"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=3 in=P1 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P2", "0 ARRIVE #1 P1 10.0.0.1 100", "0 FORWARD #1 P2",
        "1 SEND P2 #1", "2 SENT P2 #1",
        "3 ARRIVE #2 P1 10.0.0.2 100", "3 FORWARD #2 P2", "3 SEND P2 #2", "4 SENT P2 #2",
        "END 5",
        "PACKET #1 SENT P1 P2 2 1", "PACKET #2 SENT P1 P2 4 0",
        "PORT P1 2 0 0 0 0 0 0", "PORT P2 0 2 200 0 2 0 1", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P2 2",
    ]


def test_slots_smoke_and_witnesses():
    smoke(["slots"])
    smoke(["slots", "shaper", "pause", "cutthrough", "llq", "drr", "wrr", "budget", "coalesce", "drain"], n_specs=10,
          seed=1)
    found = witnessed_changes("slots")
    assert found.get("add", 0) >= 8, found
    assert found.get("The slots", 0) >= 7, found
    assert found.get("A time slot", 0) >= 7, found
