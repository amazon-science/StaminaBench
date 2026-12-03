"""The core rules on hand-derived workloads, and the dataset machinery on a small spec."""

import random

from router_sim_helpers import run, spec_of

from staminabench.benchmarks.router_sim.changes import sample_changes
from staminabench.benchmarks.router_sim.describe import describe_spec
from staminabench.benchmarks.router_sim.sampling import sample_initial_spec
from staminabench.benchmarks.router_sim.test_gen import build_test_cases


def test_longest_fifo_tail():
    # LONGEST: 10.1.2.3 takes 10.1.0.0/16 (P2), 10.2.0.1 takes 10.0.0.0/8 (P1); 11.0.0.1 has no route. fwd 2: #3
    # waits one tick and is dropped at 1. Sending comes after forwarding, so both ports begin at 0: #2 takes 1 tick
    # (100/100), #1 two (150/100 rounded up).
    out = run(spec_of(), """
        ROUTE at=0 net=10.0.0.0/8 port=P1
        ROUTE at=0 net=10.1.0.0/16 port=P2
        PACKET at=0 in=P3 src=9.9.9.9 dst=10.1.2.3 size=150 prio=2
        PACKET at=0 in=P3 src=9.9.9.9 dst=10.2.0.1 size=100 prio=1
        PACKET at=0 in=P1 src=9.9.9.9 dst=11.0.0.1 size=100 prio=1
        END at=5
    """)
    assert out == [
        "0 ROUTE_SET 10.0.0.0/8 P1", "0 ROUTE_SET 10.1.0.0/16 P2",
        "0 ARRIVE #1 P3 10.1.2.3 150", "0 ARRIVE #2 P3 10.2.0.1 100", "0 ARRIVE #3 P1 11.0.0.1 100",
        "0 FORWARD #1 P2", "0 FORWARD #2 P1", "0 SEND P1 #2", "0 SEND P2 #1",
        "1 SENT P1 #2", "1 DROP #3 NOROUTE", "2 SENT P2 #1",
        "END 5",
        "PACKET #1 SENT P3 P2 2 0", "PACKET #2 SENT P3 P1 1 0", "PACKET #3 DROPPED P1 - 1 1",
        "PORT P1 1 1 100 0 1", "PORT P2 0 1 150 0 2", "PORT P3 2 0 0 0 0",
        "ROUTE 10.0.0.0/8 P1 1", "ROUTE 10.1.0.0/16 P2 1",
    ]


def test_first_head_send_first():
    # FIRST takes route 1 (10.1.0.0/16) for all three. Sending comes first, so #1 begins at 1. At 1 the queue holds
    # #2 (100 bytes, room 200); #3 (250) needs #2 pushed out (HEAD), which makes room 300.
    spec = spec_of(buffer=300, lookup="FIRST", drop="HEAD", send_first=True)
    out = run(spec, """
        ROUTE at=0 net=10.1.0.0/16 port=P2
        ROUTE at=0 net=10.0.0.0/8 port=P1
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.5 size=200 prio=2
        PACKET at=0 in=P3 src=1.1.1.1 dst=10.1.0.6 size=100 prio=2
        PACKET at=1 in=P3 src=1.1.1.1 dst=10.1.0.7 size=250 prio=2
        END at=6
    """)
    assert out == [
        "0 ROUTE_SET 10.1.0.0/16 P2", "0 ROUTE_SET 10.0.0.0/8 P1",
        "0 ARRIVE #1 P3 10.1.0.5 200", "0 ARRIVE #2 P3 10.1.0.6 100", "0 FORWARD #1 P2", "0 FORWARD #2 P2",
        "1 ARRIVE #3 P3 10.1.0.7 250", "1 SEND P2 #1", "1 DROP #2 PUSHED", "1 FORWARD #3 P2",
        "3 SENT P2 #1", "3 SEND P2 #3",
        "END 6",
        "PACKET #1 SENT P3 P2 3 1", "PACKET #2 DROPPED P3 P2 1 1", "PACKET #3 SENDING P3 P2 - 2",
        "PORT P1 0 0 0 0 0", "PORT P2 0 1 200 1 5", "PORT P3 3 0 0 0 0",
        "ROUTE 10.1.0.0/16 P2 3", "ROUTE 10.0.0.0/8 P1 0",
    ]


def test_last_priority_lowest():
    # LAST: 10.x takes route 2 (P2); 20.0.0.1 only route 1, whose port the ROUTE command of tick 2 changes to P2.
    # fwd 1 with FIFO ingress. PRIORITY sends #3 (prio 1) before #2 at 2. At 3, #4 (prio 2, 300) finds room 200: LOWEST
    # pushes #2 (prio 3) out.
    spec = spec_of(ports=2, rate=200, buffer=400, fwd=1, policy="PRIORITY", drop="LOWEST", lookup="LAST")
    out = run(spec, """
        ROUTE at=0 net=0.0.0.0/0 port=P1
        ROUTE at=0 net=10.0.0.0/8 port=P2
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.1 size=400 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.2 size=200 prio=3
        PACKET at=0 in=P2 src=1.1.1.1 dst=10.0.0.3 size=200 prio=1
        PACKET at=0 in=P1 src=1.1.1.1 dst=10.0.0.4 size=300 prio=2
        ROUTE at=2 net=0.0.0.0/0 port=P2
        PACKET at=3 in=P1 src=1.1.1.1 dst=20.0.0.1 size=100 prio=3
        END at=7
    """)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1", "0 ROUTE_SET 10.0.0.0/8 P2",
        "0 ARRIVE #1 P1 10.0.0.1 400", "0 ARRIVE #2 P2 10.0.0.2 200", "0 ARRIVE #3 P2 10.0.0.3 200",
        "0 ARRIVE #4 P1 10.0.0.4 300", "0 FORWARD #1 P2", "0 SEND P2 #1",
        "1 FORWARD #2 P2",
        "2 SENT P2 #1", "2 ROUTE_SET 0.0.0.0/0 P2", "2 FORWARD #3 P2", "2 SEND P2 #3",
        "3 SENT P2 #3", "3 ARRIVE #5 P1 20.0.0.1 100", "3 DROP #2 PUSHED", "3 FORWARD #4 P2", "3 SEND P2 #4",
        "4 FORWARD #5 P2",
        "5 SENT P2 #4", "5 SEND P2 #5",
        "6 SENT P2 #5",
        "END 7",
        "PACKET #1 SENT P1 P2 2 0", "PACKET #2 DROPPED P2 P2 3 3", "PACKET #3 SENT P2 P2 3 2",
        "PACKET #4 SENT P1 P2 5 3", "PACKET #5 SENT P1 P2 6 2",
        "PORT P1 3 0 0 0 0", "PORT P2 2 4 1000 1 6",
        "ROUTE 0.0.0.0/0 P2 1", "ROUTE 10.0.0.0/8 P2 4",
    ]


def test_round_shortest_noport():
    # The route to P4 fails (3 ports); #4 arrives on P4 and is dropped at once. ROUND starts at P1: the order of tick
    # 0 is #1 (P1), #3 (P2), P3 has none, #2 (P1), #5 (P2); fwd 2 takes #1 and #3. Tick 1 starts after P2: P3 none,
    # then #2 (P1), #5 (P2). SHORTEST sends #3, then #5, #2, #1.
    spec = spec_of(buffer=1000, policy="SHORTEST", ingress="ROUND")
    out = run(spec, """
        ROUTE at=0 net=10.0.0.0/8 port=P4
        ROUTE at=0 net=0.0.0.0/0 port=P3
        PACKET at=0 in=P1 src=1.1.1.1 dst=5.5.5.5 size=300 prio=2
        PACKET at=0 in=P1 src=1.1.1.1 dst=5.5.5.6 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=5.5.5.7 size=200 prio=2
        PACKET at=0 in=P4 src=1.1.1.1 dst=5.5.5.8 size=100 prio=2
        PACKET at=0 in=P2 src=1.1.1.1 dst=5.5.5.9 size=50 prio=2
        END at=8
    """)
    assert out == [
        "0 ROUTE_FAILED 10.0.0.0/8", "0 ROUTE_SET 0.0.0.0/0 P3",
        "0 ARRIVE #1 P1 5.5.5.5 300", "0 ARRIVE #2 P1 5.5.5.6 100", "0 ARRIVE #3 P2 5.5.5.7 200",
        "0 ARRIVE #4 P4 5.5.5.8 100", "0 DROP #4 NOPORT", "0 ARRIVE #5 P2 5.5.5.9 50",
        "0 FORWARD #1 P3", "0 FORWARD #3 P3", "0 SEND P3 #3",
        "1 FORWARD #2 P3", "1 FORWARD #5 P3",
        "2 SENT P3 #3", "2 SEND P3 #5", "3 SENT P3 #5", "3 SEND P3 #2", "4 SENT P3 #2", "4 SEND P3 #1",
        "7 SENT P3 #1",
        "END 8",
        "PACKET #1 SENT P1 P3 7 4", "PACKET #2 SENT P1 P3 4 3", "PACKET #3 SENT P2 P3 2 0",
        "PACKET #4 DROPPED P4 - 0 0", "PACKET #5 SENT P2 P3 3 2",
        "PORT P1 2 0 0 0 0", "PORT P2 2 0 0 0 0", "PORT P3 0 4 650 0 7",
        "ROUTE 0.0.0.0/0 P3 4",
    ]


def test_dataset_machinery():
    rnd = random.Random(5)
    spec = sample_initial_spec(rnd)
    describe_spec(spec)
    cases = build_test_cases(spec, 0, 0)
    assert len(cases) == 30
    turn = sample_changes(rnd, spec, 10)
    assert 1 <= len(turn.steps) <= 10
    assert len(turn.witnesses) == len(turn.steps)
    cases = build_test_cases(turn.after, 0, 1, turn)
    assert any(c.name.startswith("change1_") for c in cases)
