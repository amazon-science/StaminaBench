"""Deficit round robin (DRR) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

EXAMPLE = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=250 prio=2
    PACKET at=3 in=P2 src=1.1.1.1 dst=9.9.9.2 size=50 prio=2
    PACKET at=3 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=3
    END at=6
"""
EXAMPLE_HEAD = [
    "0 ROUTE_SET 0.0.0.0/0 P1", "0 ARRIVE #1 P2 9.9.9.1 250", "0 FORWARD #1 P1", "0 SEND P1 #1",
    "3 SENT P1 #1", "3 ARRIVE #2 P2 9.9.9.2 50", "3 ARRIVE #3 P2 9.9.9.3 100", "3 FORWARD #2 P1",
    "3 FORWARD #3 P1",
]


def drr_spec(empty, weights="EQUAL", quantum=100, **core):
    return spec_of(policy="DRR", features={"drr": {"quantum": quantum, "weights": weights, "empty": empty}}, **core)


def test_drr_example_zero():
    # As in the example of the text, with a quantum of 100 and 250 bytes: from the current priority 3, priority 2 becomes current and its
    # deficit grows three times, to 300; #1 takes it to 50, and to 0 as no other packet of priority 2 is left. At 3,
    # #2 (50) is larger than the deficit 0 of priority 2: priority 3 becomes current with a deficit of 100, and #3
    # (100) goes first; at 4 priority 3 has no packet, priority 2 gets 100 and sends #2, 50 left, then 0.
    out = run(drr_spec("ZERO"), EXAMPLE)
    assert out == EXAMPLE_HEAD + [
        "3 SEND P1 #3",
        "4 SENT P1 #3", "4 SEND P1 #2",
        "5 SENT P1 #2",
        "END 6",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 SENT P2 P1 5 1", "PACKET #3 SENT P2 P1 4 0",
        "PORT P1 0 3 400 0 5 2 0 0 0", "PORT P2 3 0 0 0 0 3 0 0 0", "PORT P3 0 0 0 0 0 3 0 0 0",
        "ROUTE 0.0.0.0/0 P1 3",
    ]


def test_drr_example_keep():
    # KEEP: priority 2 keeps the 50 bytes left after #1, so #2 (50) fits at once at 3 and the deficit is 0. At 4
    # priority 2 has no packet: priority 3 becomes current with 100 and sends #3, which takes it to 0.
    out = run(drr_spec("KEEP"), EXAMPLE)
    assert out == EXAMPLE_HEAD + [
        "3 SEND P1 #2",
        "4 SENT P1 #2", "4 SEND P1 #3",
        "5 SENT P1 #3",
        "END 6",
        "PACKET #1 SENT P2 P1 3 0", "PACKET #2 SENT P2 P1 4 0", "PACKET #3 SENT P2 P1 5 1",
        "PORT P1 0 3 400 0 5 3 0 0 0", "PORT P2 3 0 0 0 0 3 0 0 0", "PORT P3 0 0 0 0 0 3 0 0 0",
        "ROUTE 0.0.0.0/0 P1 3",
    ]


def test_drr_scaled_with_a_late_drop():
    # SCALED quanta 300, 200, 100. Tick 0: priority 3 (#1, 100) does not fit 0, priority 1 gets 300 and sends #2
    # (200), 100 left; #3 still waits in priority 1. At 2 (deadline, DROP) #3 is late (due 1 < 2) and dropped first
    # in the sending step: priority 1 has no packet left, so its deficit becomes 0. Then priority 2 gets 200, sends #4
    # (100), and as it has no other packet its deficit becomes 0; at 3 priority 3 gets 100 and sends #1.
    spec = spec_of(fwd=4, policy="DRR", features={
        "drr": {"quantum": 100, "weights": "SCALED", "empty": "ZERO"},
        "deadline": {"late": "DROP", "tie": "QUEUE"}})
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=200 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=200 prio=1 due=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 200", "0 ARRIVE #3 P2 9.9.9.3 200",
        "0 ARRIVE #4 P2 9.9.9.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #2",
        "2 SENT P1 #2", "2 DROP #3 LATE", "2 SEND P1 #4",
        "3 SENT P1 #4", "3 SEND P1 #1",
        "4 SENT P1 #1",
        "END 5",
        "PACKET #1 SENT P2 P1 4 3 -", "PACKET #2 SENT P2 P1 2 0 -", "PACKET #3 DROPPED P2 P1 2 2 1",
        "PACKET #4 SENT P2 P1 3 2 -",
        "PORT P1 0 3 400 1 4 3 0 0 0", "PORT P2 4 0 0 0 0 3 0 0 0", "PORT P3 0 0 0 0 0 3 0 0 0",
        "ROUTE 0.0.0.0/0 P1 4",
        "DUE 0 0",
    ]


def test_drr_equal_same_packets():
    # EQUAL quanta of 100 on the packets of the test above without the due tick: priority 1 gets 100, too little for
    # #2 (200), so priority 2 gets 100 and sends #4 first; then priority 3 gets 100 and sends #1. At 2 priority 1 gets
    # 100 more, 200, and sends #2, which leaves 0; #3 needs another 200: priority 1 is the only priority with a packet,
    # so it gets 100 two times. The deficit of priority 1 stays 0 at the end.
    out = run(drr_spec("ZERO", fwd=4), """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=200 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=200 prio=1
        PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2
        END at=8
    """)
    sends = [line for line in out if " SEND " in line]
    assert sends == ["0 SEND P1 #4", "1 SEND P1 #1", "2 SEND P1 #2", "4 SEND P1 #3"]
    assert "PORT P1 0 4 600 0 6 1 0 0 0" in out


def test_drr_state_only_under_drr():
    # Under FIFO the current priority and the deficits keep their values of tick 0.
    spec = spec_of(policy="FIFO", features={"drr": {"quantum": 100, "weights": "EQUAL", "empty": "KEEP"}})
    out = run(spec, EXAMPLE)
    assert "PORT P1 0 3 400 0 5 3 0 0 0" in out


def test_drr_smoke_and_witnesses():
    smoke(["drr"])
    smoke(["drr", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("drr")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under `DRR`, the quantum of every priority is", 0) + found.get(
        "Under `DRR`, the quantum of priority 3 is", 0) >= 5, found
    assert found.get("Under `DRR`, every priority", 0) + found.get("Under `DRR`, the quantum of priority 1 is", 0) >= 5
    assert found.get("Under `DRR`, the deficit of a priority", 0) + found.get("Under `DRR`, a deficit", 0) >= 5, found
