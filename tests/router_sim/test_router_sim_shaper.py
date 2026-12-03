"""Shaping on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=400 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=300 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    END at=16
"""
HEAD = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 400", "0 ARRIVE #2 P2 10.0.0.2 300",
    "0 ARRIVE #3 P2 10.0.0.3 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 SEND P1 #1",
    "4 SENT P1 #1",
]


def shaper_spec(skip, **core):
    return spec_of(ports=2, buffer=1000, fwd=4, features={"shaper": {"burst": 500, "fill": 25, "skip": skip}},
                   **core)


def test_hold():
    # Burst 500, fill 25. Tick 0: the credit of P1 stays 500; #1 (400) fits, 100 left, 4 ticks. The credit grows by 25
    # at the start of each sending step: 200 at tick 4, when #1 is sent. HOLD: the first packet in FIFO order, #2 (300),
    # does not fit, so P1 is held at 4, 5, 6 and 7 (credit 200, 225, 250, 275) although #3 (100) would fit. At 8 it
    # has 300: #2 is sent, 0 left, 3 ticks, sent at 11. At 11 it has 75 < 100: held again; at 12 #3 is sent (0 left),
    # sent at 13; then 25, 50, 75 at 13, 14, 15. Held steps 5. Busy at the tally steps of 0-3, 8-10 and 12.
    out = run(shaper_spec("HOLD"), WORKLOAD)
    assert out == HEAD + [
        "8 SEND P1 #2", "11 SENT P1 #2", "12 SEND P1 #3", "13 SENT P1 #3",
        "END 16",
        "PACKET #1 SENT P2 P1 4 0", "PACKET #2 SENT P2 P1 11 8", "PACKET #3 SENT P2 P1 13 12",
        "PORT P1 0 3 800 0 8 75 5", "PORT P2 3 0 0 0 0 500 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_skip():
    # SKIP: at 4 (credit 200) P1 passes over #2 and sends #3 (100 left, 1 tick, sent at 5). From 5 to 11 its
    # credit is 125 to 275 < 300 with #2 queued: held 7 times. At 12 (300) it sends #2, sent at 15; credit 75 at the end.
    out = run(shaper_spec("SKIP"), WORKLOAD)
    assert out == HEAD + [
        "4 SEND P1 #3", "5 SENT P1 #3", "12 SEND P1 #2", "15 SENT P1 #2",
        "END 16",
        "PACKET #1 SENT P2 P1 4 0", "PACKET #2 SENT P2 P1 15 12", "PACKET #3 SENT P2 P1 5 4",
        "PORT P1 0 3 800 0 8 75 7", "PORT P2 3 0 0 0 0 500 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_too_large_and_pause_low():
    # Burst 500: #1 (600) never fits. HOLD with SHORTEST: #2 (100) comes first and is sent at 0 (400 left); then #1 is
    # first and P1 is held in every sending step from 1 to 5. P2 is paused (LOW) from 0 to 2: of its packets only #4
    # (prio 1, 300) counts, which fits; #3 (prio 2, 100) is not let send, so it waits until 3 although it is smaller.
    spec = spec_of(ports=2, buffer=1000, fwd=4, policy="SHORTEST", features={
        "shaper": {"burst": 500, "fill": 25, "skip": "HOLD"}, "pause": {"prios": "LOW", "again": "EXTEND"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=20.0.0.0/8 port=P2
        PAUSE at=0 port=P2 ticks=3
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=600 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=20.0.0.1 size=100 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=20.0.0.2 size=300 prio=1
        END at=6
    """)
    # P2: #4 sent at 0 (credit 200 left, 3 ticks, sent at 3); at 3 it is no longer paused and has a credit of 275: #3.
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 20.0.0.0/8 P2", "0 PAUSED P2 3",
        "0 ARRIVE #1 P1 10.0.0.1 600", "0 ARRIVE #2 P1 10.0.0.2 100", "0 ARRIVE #3 P1 20.0.0.1 100",
        "0 ARRIVE #4 P1 20.0.0.2 300", "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P2", "0 FORWARD #4 P2",
        "0 SEND P1 #2", "0 SEND P2 #4",
        "1 SENT P1 #2", "3 SENT P2 #4", "3 SEND P2 #3", "4 SENT P2 #3",
        "END 6",
        "PACKET #1 QUEUED P1 P1 - 6", "PACKET #2 SENT P1 P1 1 0", "PACKET #3 SENT P1 P2 4 3",
        "PACKET #4 SENT P1 P2 3 0",
        "PORT P1 4 1 100 0 1 500 5 0", "PORT P2 0 2 400 0 4 225 0 3",
        "ROUTE 10.0.0.0/8 P1 2", "ROUTE 20.0.0.0/8 P2 2",
    ]


def test_shaper_smoke_and_witnesses():
    smoke(["shaper"])
    smoke(["shaper", "pause", "preempt", "sleep", "rates", "linkdown", "aging"], n_specs=8, seed=1)
    found = witnessed_changes("shaper")
    assert found.get("add", 0) >= 8, found
    assert found.get("The send credit of a port is", 0) >= 7, found  # burst
    assert found.get("The send credit of a port", 0) >= 7, found  # fill
    assert found.get("A port whose first packet is larger than its send credit", 0) >= 4, found
