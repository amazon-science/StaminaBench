"""Deadlines (EDF and the LATE drops) on hand-derived workloads."""

import random

from router_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.router_sim.sessions import generate_workload
from staminabench.benchmarks.router_sim.wellformed import check_workload, syntax_of

EDF_WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=100 prio=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=3 due=6
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=200 prio=2 due=3
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=1
    END at=7
"""
LATE_WORKLOAD = """
    ROUTE at=0 net=0.0.0.0/0 port=P1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.1 size=300 prio=2
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.2 size=100 prio=2 due=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.3 size=100 prio=2 due=1
    PACKET at=0 in=P2 src=1.1.1.1 dst=9.9.9.4 size=100 prio=2 due=3
    END at=6
"""


def deadline_spec(late, tie, policy="EDF"):
    return spec_of(fwd=4, policy=policy, features={"deadline": {"late": late, "tie": tie}})


def test_edf_queue_ties():
    # EDF: #3 (due 3) first, then #2 (due 6), then the packets without a due tick in queue order, #1 and #4. #3 is
    # sent at 2 and #2 at 3, both by their due ticks: DUE 2 0.
    out = run(deadline_spec("KEEP", "QUEUE"), EDF_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 100", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 200",
        "0 ARRIVE #4 P2 9.9.9.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #3",
        "2 SENT P1 #3", "2 SEND P1 #2",
        "3 SENT P1 #2", "3 SEND P1 #1",
        "4 SENT P1 #1", "4 SEND P1 #4",
        "5 SENT P1 #4",
        "END 7",
        "PACKET #1 SENT P2 P1 4 3 -", "PACKET #2 SENT P2 P1 3 2 6", "PACKET #3 SENT P2 P1 2 0 3",
        "PACKET #4 SENT P2 P1 5 4 -",
        "PORT P1 0 4 500 0 5", "PORT P2 4 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 4",
        "DUE 2 0",
    ]


def test_edf_priority_ties():
    # PRIORITY: of the packets without a due tick, #4 (priority 1) comes before #1 (priority 3).
    out = run(deadline_spec("KEEP", "PRIORITY"), EDF_WORKLOAD)
    sends = [line for line in out if " SEND " in line]
    assert sends == ["0 SEND P1 #3", "2 SEND P1 #2", "3 SEND P1 #4", "4 SEND P1 #1"]


def test_late_drop_under_fifo():
    # The LATE drops do not depend on the policy. FIFO: P1 sends #1 (300 bytes) from 0 to 3. At the start of the
    # sending step of 2, #2 and #3 (due 1) are late and dropped in queue order; at 3, #4 (due 3) is not late (3 is not
    # smaller than 3), it is sent at 4, after its due tick: DUE 0 1.
    out = run(deadline_spec("DROP", "QUEUE", policy="FIFO"), LATE_WORKLOAD)
    assert out == [
        "0 ROUTE_SET 0.0.0.0/0 P1",
        "0 ARRIVE #1 P2 9.9.9.1 300", "0 ARRIVE #2 P2 9.9.9.2 100", "0 ARRIVE #3 P2 9.9.9.3 100",
        "0 ARRIVE #4 P2 9.9.9.4 100",
        "0 FORWARD #1 P1", "0 FORWARD #2 P1", "0 FORWARD #3 P1", "0 FORWARD #4 P1", "0 SEND P1 #1",
        "2 DROP #2 LATE", "2 DROP #3 LATE",
        "3 SENT P1 #1", "3 SEND P1 #4",
        "4 SENT P1 #4",
        "END 6",
        "PACKET #1 SENT P2 P1 3 0 -", "PACKET #2 DROPPED P2 P1 2 2 1", "PACKET #3 DROPPED P2 P1 2 2 1",
        "PACKET #4 SENT P2 P1 4 3 3",
        "PORT P1 0 2 400 2 4", "PORT P2 4 0 0 0 0", "PORT P3 0 0 0 0 0",
        "ROUTE 0.0.0.0/0 P1 4",
        "DUE 0 1",
    ]


def test_late_keep():
    # KEEP: nothing is dropped, FIFO begins #2, #3 and #4 at 3, 4 and 5. #2 and #3 are sent at 4 and 5, after their
    # due tick 1; the run ends at 6 before the transmission step, so #4 is still sending: DUE 0 2.
    out = run(deadline_spec("KEEP", "QUEUE", policy="FIFO"), LATE_WORKLOAD)
    assert not any("DROP" in line for line in out)
    assert "PACKET #4 SENDING P2 P1 - 5 3" in out
    assert out[-1] == "DUE 0 2"


def test_due_workloads_keep_the_promise():
    spec = deadline_spec("DROP", "QUEUE")
    syntax = syntax_of(spec)
    rnd = random.Random(3)
    for _ in range(30):
        check_workload(syntax, generate_workload(spec, rnd, ("deadline",)))


def test_deadline_smoke_and_witnesses():
    smoke(["deadline"])
    smoke(["deadline", "ttl", "linkdown", "aging"], n_specs=10, seed=1)
    found = witnessed_changes("deadline")
    assert found.get("add", 0) >= 8, found
    late = found.get("Queued packets whose due tick has passed", 0) + found.get(
        "Queued packets whose due tick has passed are", 0)
    assert late >= 5, found
    assert found.get("Under `EDF`, packets of equal due tick, and the packets without one, are", 0) >= 5, found
