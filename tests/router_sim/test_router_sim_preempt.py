"""Preemption on hand-derived workloads."""

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    ROUTE at=0 net=10.0.0.0/8 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=400 prio=3
    PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=2
    PACKET at=2 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1
    END at=10
"""
HEAD = [
    "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 400", "0 FORWARD #1 P1", "0 SEND P1 #1",
    "1 ARRIVE #2 P2 10.0.0.2 100", "1 FORWARD #2 P1",
    "2 ARRIVE #3 P2 10.0.0.3 100", "2 FORWARD #3 P1", "2 PREEMPT P1 #1", "2 SEND P1 #3",
    "3 SENT P1 #3", "3 SEND P1 #2", "4 SENT P1 #2", "4 SEND P1 #1",
]


def preempt_spec(lower, resume, policy="PRIORITY", send_first=False, **features):
    return spec_of(ports=2, buffer=1000, fwd=4, policy=policy, send_first=send_first,
                   features={**features, "preempt": {"lower": lower, "resume": resume}})


def test_restart():
    # #1 (prio 3, 4 ticks) is sent from 0; #2 (prio 2) entering at 1 does not stop it. At 2 the urgent #3 enters
    # P1's queue: P1 stops #1, which is queued again first in queue order, and the sending step of tick 2 (after
    # forwarding) takes #3 by PRIORITY, then #2 at 3 and #1 at 4. RESTART: #1 takes 4 ticks again, sent at 8. #1
    # waited at the tally steps of 2 and 3, #2 at those of 1 and 2.
    out = run(preempt_spec("LOWEST", "RESTART"), WORKLOAD)
    assert out == HEAD + [
        "8 SENT P1 #1",
        "END 10",
        "PACKET #1 SENT P2 P1 8 2", "PACKET #2 SENT P2 P1 4 2", "PACKET #3 SENT P2 P1 3 0",
        "PORT P1 0 3 600 0 8 1", "PORT P2 3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_resume():
    # RESUME: #1 had 2 remaining ticks when it was stopped at 2 (begun at 0 with 4, down to 3 at 1 and 2 at 2), so
    # begun again at 4 it is sent at 6.
    out = run(preempt_spec("LOWEST", "RESUME"), WORKLOAD)
    assert out == HEAD + [
        "6 SENT P1 #1",
        "END 10",
        "PACKET #1 SENT P2 P1 6 2", "PACKET #2 SENT P2 P1 4 2", "PACKET #3 SENT P2 P1 3 0",
        "PORT P1 0 3 600 0 6 1", "PORT P2 3 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 3",
    ]


def test_lowest_spares_priority_2():
    # With #1 of priority 2, LOWEST does not stop it; #3 is sent at 4 when #1 is sent, then #2.
    out = run(preempt_spec("LOWEST", "RESTART"), WORKLOAD.replace("size=400 prio=3", "size=400 prio=2"))
    assert "PREEMPT" not in " ".join(out)
    assert out[6:12] == ["2 ARRIVE #3 P2 10.0.0.3 100", "2 FORWARD #3 P1", "4 SENT P1 #1", "4 SEND P1 #3",
                         "5 SENT P1 #3", "5 SEND P1 #2"]


def test_send_first_fifo_resume():
    # The sending step comes first. #1 (300, prio 2) is sent from 1 with 3 ticks; #2 (prio 1) enters at 1 in the
    # forwarding step after it, and LOWER stops #1 with its 3 remaining ticks. P1 stays IDLE until the sending step
    # of 2, where FIFO takes #1 again (first in queue order): 3 ticks, sent at 5; then #2.
    spec = preempt_spec("LOWER", "RESUME", policy="FIFO", send_first=True)
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        END at=8
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1",
        "1 ARRIVE #2 P2 10.0.0.2 100", "1 SEND P1 #1", "1 FORWARD #2 P1", "1 PREEMPT P1 #1",
        "2 SEND P1 #1", "5 SENT P1 #1", "5 SEND P1 #2", "6 SENT P1 #2",
        "END 8",
        "PACKET #1 SENT P2 P1 5 2", "PACKET #2 SENT P2 P1 6 4",
        "PORT P1 0 2 400 0 4 1", "PORT P2 2 0 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_shaper_takes_credit_again():
    # Burst 800, fill 25, HOLD. #1 (400) takes 400 of the credit at 0; stopped at 1, #2 (100) is sent at 1 (425 - 100 = 325).
    # #1 needs its whole 400 again: held at 2 (350) and 3 (375), sent from 4 with 0 left, RESTART: 4 ticks, sent at 8.
    # The credit grows by 25 per step from 5 to 9: 125 at the end.
    spec = preempt_spec("LOWEST", "RESTART", shaper={"burst": 800, "fill": 25, "skip": "HOLD"})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=400 prio=3
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=100 prio=1
        END at=10
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 400", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 ARRIVE #2 P2 10.0.0.2 100", "1 FORWARD #2 P1", "1 PREEMPT P1 #1", "1 SEND P1 #2",
        "2 SENT P1 #2", "4 SEND P1 #1", "8 SENT P1 #1",
        "END 10",
        "PACKET #1 SENT P2 P1 8 3", "PACKET #2 SENT P2 P1 2 0",
        "PORT P1 0 2 500 0 6 125 2 1", "PORT P2 2 0 0 0 0 800 0 0",
        "ROUTE 10.0.0.0/8 P1 2",
    ]


def test_queue_over_buffer():
    # Buffer 600. #2 (500) is queued while #1 (300, prio 3) is sent; #3 (100, prio 1) fits (room 100) and stops #1,
    # which goes back: 900 bytes, room -300. #4 (100) then finds no room and is dropped FULL (TAIL).
    spec = spec_of(ports=2, buffer=600, fwd=4, policy="PRIORITY", features={
        "preempt": {"lower": "LOWEST", "resume": "RESTART"}})
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.1 size=300 prio=3
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.2 size=500 prio=2
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.3 size=100 prio=1
        PACKET at=1 in=P2 src=1.1.1.1 dst=10.0.0.4 size=100 prio=2
        END at=3
    """)
    assert out[:12] == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ARRIVE #1 P2 10.0.0.1 300", "0 FORWARD #1 P1", "0 SEND P1 #1",
        "1 ARRIVE #2 P2 10.0.0.2 500", "1 ARRIVE #3 P2 10.0.0.3 100", "1 ARRIVE #4 P2 10.0.0.4 100",
        "1 FORWARD #2 P1", "1 FORWARD #3 P1", "1 PREEMPT P1 #1", "1 DROP #4 FULL", "1 SEND P1 #3",
    ]


def test_preempt_smoke_and_witnesses():
    smoke(["preempt"])
    smoke(["preempt", "shaper", "pause", "rates", "linkdown", "aging"], n_specs=8, seed=1)
    found = witnessed_changes("preempt")
    assert found.get("add", 0) >= 8, found
    assert found.get("A packet of priority 1", 0) >= 6, found
    assert found.get("A stopped packet is", 0) >= 6, found
