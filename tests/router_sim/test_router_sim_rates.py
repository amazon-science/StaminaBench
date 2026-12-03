"""Port rates on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=3 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=2
    RATE at=5 port=P1 bytes=150
    RATE at=5 port=P4 bytes=100
    PACKET at=5 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=2
    END at=11
"""
HEAD = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "3 ARRIVE #1 P2 10.0.0.1 500", "3 FORWARD #1 P1", "3 SEND P1 #1",
    "5 RATE_SET P1 150", "5 RATE_FAILED P4", "5 ARRIVE #2 P2 10.0.0.2 200", "5 FORWARD #2 P1",
]


def rates_spec(busy, **features):
    return spec_of(ports=2, buffer=1000, fwd=4, features={**features, "rates": {"busy": busy}})


def test_redo():
    # The example of the text: #1 (500) is begun at 3 at the rate 100 (5 ticks) and has sent 200 bytes after the
    # transmission step of 5; the RATE at 5 gives it 300 / 150 = 2 remaining ticks: sent at 7. #2 (200) is begun at 7
    # at the rate 150: 2 ticks, sent at 9. P4 is lacking.
    out = run(rates_spec("REDO"), WORKLOAD)
    assert out == HEAD + [
        "7 SENT P1 #1", "7 SEND P1 #2", "9 SENT P1 #2",
        "END 11",
        "PACKET #1 SENT P2 P1 7 0", "PACKET #2 SENT P2 P1 9 2",
        "PORT P1 0 2 700 0 6 150", "PORT P2 2 0 0 0 0 100",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_keep():
    # KEEP: #1 keeps its 3 remaining ticks after the transmission step of 5 and is sent at 8; #2 takes 2 ticks at the
    # new rate, sent at 10.
    out = run(rates_spec("KEEP"), WORKLOAD)
    assert out == HEAD + [
        "8 SENT P1 #1", "8 SEND P1 #2", "10 SENT P1 #2",
        "END 11",
        "PACKET #1 SENT P2 P1 8 0", "PACKET #2 SENT P2 P1 10 3",
        "PORT P1 0 2 700 0 7 150", "PORT P2 2 0 0 0 0 100",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_redo_twice():
    # #1 (300) begun at 0 at 100: 3 ticks. After the transmission step of 1 it sent 100; the RATE 50 at 1 gives
    # 200 / 50 = 4 ticks. The transmission step of 2 sends 50 more (150 in all); the RATE 100 at 2 gives 150 / 100
    # rounded up, 2 ticks: sent at 4.
    out = run(rates_spec("REDO"), """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        RATE at=1 port=P1 bytes=50
        RATE at=2 port=P1 bytes=100
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 RATE_SET P1 50", "2 RATE_SET P1 100", "4 SENT P1 #1",
        "END 6",
        "PACKET #1 SENT P2 P1 4 0",
        "PORT P1 0 1 300 0 4 100", "PORT P2 1 0 0 0 0 100",
        "ROUTE 10.0.0.0/8 P1 1",
    ]


def test_redo_after_resume():
    # #1 (500, prio 3) begun at 0 (5 ticks) is stopped at 2 with 3 remaining ticks by #2 (prio 1), which is sent at
    # 2. RESUME: #1 is begun again at 3 with 3 ticks. Only the steps after this SEND count: 200 bytes after the
    # transmission step of 5, so the RATE 50 at 5 gives (500 - 200) / 50 = 6 ticks: sent at 11.
    spec = rates_spec("REDO", preempt={"lower": "LOWEST", "resume": "RESUME"}).set(policy="PRIORITY")
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=500 prio=3
        PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        RATE at=5 port=P1 bytes=50
        END at=13
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 500", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "2 ARRIVE #2 P2 10.0.0.2 100", "2 FORWARD #2 P1", "2 PREEMPT P1 #1", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 SEND P1 #1", "5 RATE_SET P1 50", "11 SENT P1 #1",
        "END 13",
        "PACKET #1 SENT P2 P1 11 1", "PACKET #2 SENT P2 P1 3 0",
        "PORT P1 0 2 600 0 11 1 50", "PORT P2 2 0 0 0 0 0 100",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_rates_smoke_and_witnesses():
    smoke(["rates"])
    smoke(["rates", "shaper", "pause", "preempt", "sleep", "linkdown", "ttl"], n_specs=8, seed=1)
    found = witnessed_changes("rates")
    assert found.get("add", 0) >= 8, found
    assert found.get("A RATE command for a busy port", 0) >= 6, found
