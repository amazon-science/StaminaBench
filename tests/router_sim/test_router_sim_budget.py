"""Port budgets (budget) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    END at=8
"""
HEAD = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 200", "0 ARRIVE #2 P2 10.0.0.2 200",
        "0 ARRIVE #3 P2 10.0.0.3 100", "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 SEND P1 #1"]


def test_budget_wait():
    # 300 bytes per 4 ticks, at SEND. #1 uses 200. At 2 and 3 the first packet, #2, needs 400: stalled. At 4 the used
    # bytes are 0: #2 (200), then at 6 #3 (300 <= 300).
    spec = spec_of(fwd=3, features={"budget": {"budget": 300, "window": 4, "count": "SEND", "over": "WAIT"}})
    assert run(spec, THREE) == HEAD + [
        "2 SENT P1 #1", "4 SEND P1 #2", "6 SENT P1 #2", "6 SEND P1 #3", "7 SENT P1 #3",
        "END 8",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 SENT P2 P1 6 4", "PACKET #3 SENT P2 P1 7 6",
        "PORT P1 0 3 500 0 5 300 2", "PORT P2 3 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_budget_skip():
    # SKIP: at 2 #2 does not fit but #3 does (300); at 3 nothing fits: stalled once. At 4 #2; used 200 at the end.
    spec = spec_of(fwd=3, features={"budget": {"budget": 300, "window": 4, "count": "SEND", "over": "SKIP"}})
    assert run(spec, THREE) == HEAD + [
        "2 SENT P1 #1", "2 SEND P1 #3", "3 SENT P1 #3", "4 SEND P1 #2", "6 SENT P1 #2",
        "END 8",
        "PACKET #1 SENT P2 P1 2 0", "PACKET #2 SENT P2 P1 6 4", "PACKET #3 SENT P2 P1 3 2",
        "PORT P1 0 3 500 0 5 200 1", "PORT P2 3 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_budget_sent():
    # At SENT: #1 (300) begins at 2 with 0 used, and counts at its SENT at 5, in the window 4 to 7, after the reset
    # at 4. #2 needs 400 at 5, 6 and 7: stalled 3 times; at 8 the used bytes are 0. At SEND, #1 would count in the
    # window 0 to 3 and #2 would begin at 5.
    workload = """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=10
    """
    spec = spec_of(fwd=3, features={"budget": {"budget": 300, "window": 4, "count": "SENT", "over": "WAIT"}})
    assert run(spec, workload) == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "2 ARRIVE #1 P2 10.0.0.1 300", "2 ARRIVE #2 P2 10.0.0.2 100",
        "2 FORWARD #1 P1", "2 FORWARD #2 P1", "2 SEND P1 #1",
        "5 SENT P1 #1", "8 SEND P1 #2", "9 SENT P1 #2",
        "END 10",
        "PACKET #1 SENT P2 P1 5 0", "PACKET #2 SENT P2 P1 9 6",
        "PORT P1 0 2 400 0 4 100 3", "PORT P2 2 0 0 0 0 0 0", "PORT P3 0 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]
    spec = spec.with_param("budget", "count", "SEND")
    assert run(spec, workload)[6:8] == ["5 SENT P1 #1", "5 SEND P1 #2"]


def test_budget_smoke_and_witnesses():
    smoke(["budget"])
    smoke(["budget", "shaper", "coalesce", "noise", "preempt", "cutthrough", "pause", "slots", "llq"], n_specs=10,
          seed=1)
    found = witnessed_changes("budget")
    assert found.get("add", 0) >= 8, found
    assert found.get("The bytes of a packet", 0) >= 7, found
    assert found.get("A port whose first packet does not fit its budget", 0) >= 7, found
    assert found.get("The budget of a port is", 0) >= 7, found
    assert found.get("The windows of the port budgets", 0) >= 7, found
