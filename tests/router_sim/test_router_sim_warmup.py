"""Warm-up (warmup) on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO_BURSTS = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
    PACKET at=4 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=4 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=2
    END at=9
"""
HEAD = ["0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 100", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "4 ARRIVE #2 P2 10.0.0.2 100", "4 ARRIVE #3 P2 10.0.0.3 100", "4 FORWARD #2 P1",
        "4 FORWARD #3 P1", "4 SEND P1 #2"]


def test_warmup_first():
    # P1 is warm at 0. Not busy with an empty queue in the tallies of 1, 2 and 3: cold after the tally of 3. #2 gets
    # 1 + 1 ticks (sent at 6) and P1 is warm again; #3 takes 1 tick.
    spec = spec_of(fwd=2, features={"warmup": {"cold": 3, "extra": 1, "which": "FIRST"}})
    assert run(spec, TWO_BURSTS) == HEAD + [
        "6 SENT P1 #2", "6 SEND P1 #3", "7 SENT P1 #3",
        "END 9",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 6 0", "PACKET #3 SENT P2 P1 7 2",
        "PORT P1 0 3 300 0 4 1", "PORT P2 3 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_warmup_run():
    # RUN: after the SEND of #2 the queue holds #3, so P1 stays cold and #3 takes 2 ticks too; its SEND leaves the
    # queue empty and P1 is warm.
    spec = spec_of(fwd=2, features={"warmup": {"cold": 3, "extra": 1, "which": "RUN"}})
    assert run(spec, TWO_BURSTS) == HEAD + [
        "6 SENT P1 #2", "6 SEND P1 #3", "8 SENT P1 #3",
        "END 9",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 6 0", "PACKET #3 SENT P2 P1 8 2",
        "PORT P1 0 3 300 0 5 2", "PORT P2 3 0 0 0 0 0", "PORT P3 0 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_warmup_sleep():
    # Sleep (idle 2, wake 1): P2 and P3 fall asleep at 1, P1 at 2. Warm-up comes after the SLEEP events: P1 is not
    # BUSY with an empty queue in the tallies of 1 to 3 (ASLEEP at 3), so it is cold. #2 wakes it at 5; it is IDLE
    # in the sending step of 6 and #2 takes 1 + 2 ticks: sent at 9.
    spec = spec_of(fwd=2, features={"sleep": {"idle": 2, "wake": 1, "wake_on": "QUEUE"},
                                    "warmup": {"cold": 3, "extra": 2, "which": "FIRST"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=100 prio=2
        PACKET at=5 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
        END at=10
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 100", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 SENT P1 #1", "1 SLEEP P2", "1 SLEEP P3",
        "2 SLEEP P1",
        "5 ARRIVE #2 P2 10.0.0.2 100", "5 FORWARD #2 P1", "5 WAKE P1",
        "6 SEND P1 #2", "9 SENT P1 #2",
        "END 10",
        "PACKET #1 SENT P2 P1 1 0", "PACKET #2 SENT P2 P1 9 1",
        "PORT P1 0 2 200 0 4 1 1", "PORT P2 2 0 0 0 0 1 0", "PORT P3 0 0 0 0 0 1 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_warmup_smoke_and_witnesses():
    smoke(["warmup"])
    smoke(["warmup", "sleep", "gap", "rates", "preempt", "cutthrough", "coalesce", "linkdown", "drain", "aging"],
          n_specs=10, seed=1)
    found = witnessed_changes("warmup")
    assert found.get("add", 0) >= 8, found
    assert found.get("A cold port", 0) >= 7, found
    assert found.get("A port", 0) >= 7, found
    assert found.get("A packet that a cold port begins to send", 0) >= 7, found
