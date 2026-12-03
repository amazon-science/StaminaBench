"""The SJF and SRTF policies on hand-checked workloads: the fewest ticks left first, the order among equal ones, the
preemption of SRTF with its margin, and the rules of deadlines on top of it."""

import random

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.changes import telling_workload
from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sessions import generate_workload


def sjf(policy="SJF", ties="QUEUE", margin=1, features=None, **core):
    return spec_of(policy=policy, features={"sjf": {"ties": ties, "margin": margin}, **(features or {})}, **core)


def test_fewest_ticks_left_first_without_preemption():
    # Tick 0: a (4) and b (2) arrive; b has fewer ticks left and runs 0 and 1. At 1, c (1) and d (2) arrive: SJF
    # never preempts. At 2, b exits; the order is c (1), d (2), a (4). c runs 2, d runs 3 and 4, a runs 5 to 8.
    assert run(sjf(), """
        SPAWN at=0 name=a prio=5 prog=C4
        SPAWN at=0 name=b prio=5 prog=C2
        SPAWN at=1 name=c prio=5 prog=C1
        SPAWN at=1 name=d prio=5 prog=C2
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH b 0", "1 ARRIVE c", "1 ARRIVE d", "2 EXIT b", "2 DISPATCH c 0",
        "3 EXIT c", "3 DISPATCH d 0", "5 EXIT d", "5 DISPATCH a 0", "9 EXIT a",
        "END 9", "PROC a EXITED 9 4 5", "PROC b EXITED 2 2 0", "PROC c EXITED 3 1 1", "PROC d EXITED 5 2 2",
        "CPU 0 9 4",
    ]


TIES = """
    SPAWN at=0 name=x prio=3 prog=C2
    SPAWN at=0 name=y prio=7 prog=C2
    SPAWN at=0 name=z prio=5 prog=C1
"""


def test_ties_in_queue_order_or_by_urgency():
    # z (1) runs first. At 1, x and y both have 2 ticks left. QUEUE: x, which came first, runs 1 and 2, then y.
    assert run(sjf(ties="QUEUE"), TIES) == [
        "0 ARRIVE x", "0 ARRIVE y", "0 ARRIVE z", "0 DISPATCH z 0", "1 EXIT z", "1 DISPATCH x 0", "3 EXIT x",
        "3 DISPATCH y 0", "5 EXIT y",
        "END 5", "PROC x EXITED 3 2 1", "PROC y EXITED 5 2 3", "PROC z EXITED 1 1 0", "CPU 0 5 3",
    ]
    # URGENCY, a larger number more urgent: y (7) goes before x (3).
    urgency = [
        "0 ARRIVE x", "0 ARRIVE y", "0 ARRIVE z", "0 DISPATCH z 0", "1 EXIT z", "1 DISPATCH y 0", "3 EXIT y",
        "3 DISPATCH x 0", "5 EXIT x",
        "END 5", "PROC x EXITED 5 2 3", "PROC y EXITED 3 2 1", "PROC z EXITED 1 1 0", "CPU 0 5 3",
    ]
    assert run(sjf(ties="URGENCY"), TIES) == urgency
    # With a smaller number more urgent, x (3) goes first, as in queue order.
    assert run(sjf(ties="URGENCY", urgent="LOW"), TIES) == run(sjf(ties="QUEUE"), TIES)


def test_only_the_current_burst_counts():
    # b (2) goes before a (3), although the rest of its program is longer. b blocks at 2 until 3 and has all 6
    # ticks of C6 left when it wakes. a runs 2 to 4 and blocks at 5 until 6. At 5, c (2, arrived at 4) goes before
    # b (6). At 7, c exits, and a, which woke at 6 with C1, goes before b.
    assert run(sjf(), """
        SPAWN at=0 name=a prio=5 prog=C3,I1,C1
        SPAWN at=0 name=b prio=5 prog=C2,I1,C6
        SPAWN at=4 name=c prio=5 prog=C2
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH b 0", "2 BLOCK b IO", "2 DISPATCH a 0", "3 WAKE b", "4 ARRIVE c",
        "5 BLOCK a IO", "5 DISPATCH c 0", "6 WAKE a", "7 EXIT c", "7 DISPATCH a 0", "8 EXIT a", "8 DISPATCH b 0",
        "14 EXIT b",
        "END 14", "PROC a EXITED 8 4 3", "PROC b EXITED 14 8 5", "PROC c EXITED 7 2 1", "CPU 0 14 5",
    ]


SRTF = """
    SPAWN at=0 name=a prio=5 prog=C5
    SPAWN at=0 name=b prio=5 prog=C5
    SPAWN at=1 name=c prio=5 prog=C2
    SPAWN at=2 name=d prio=5 prog=C2
"""


def test_srtf_preempts_with_a_margin():
    # Two CPUs, margin 2. At 1, a and b have 4 ticks left, c has 2: 4 − 2 ≥ 2, and of a and b, which have equally
    # many, c preempts b, on the higher CPU. b (4) enters the tail and cannot preempt a (4) or c. At 2, d (2) cannot
    # preempt a (3): 3 − 2 < 2. At 3, c exits and d takes CPU 1; b (4) has more ticks left than a (2) and d (2).
    # a and d exit at 5, and b runs 5 to 8 on CPU 0.
    assert run(sjf(policy="SRTF", margin=2, cpus=2), SRTF) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "0 DISPATCH b 1", "1 ARRIVE c", "1 PREEMPT b",
        "1 DISPATCH c 1", "2 ARRIVE d", "3 EXIT c", "3 DISPATCH d 1", "5 EXIT a", "5 EXIT d", "5 DISPATCH b 0",
        "9 EXIT b",
        "END 9", "PROC a EXITED 5 5 0", "PROC b EXITED 9 5 4", "PROC c EXITED 3 2 0", "PROC d EXITED 5 2 1",
        "CPU 0 9 2", "CPU 1 5 3",
    ]
    # Margin 3: c (2) against b (4) is short of it, so nothing is preempted; a and b exit at 5, then c and d run.
    assert run(sjf(policy="SRTF", margin=3, cpus=2), SRTF) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "0 DISPATCH b 1", "1 ARRIVE c", "2 ARRIVE d", "5 EXIT a",
        "5 EXIT b", "5 DISPATCH c 0", "5 DISPATCH d 1", "7 EXIT c", "7 EXIT d",
        "END 7", "PROC a EXITED 5 5 0", "PROC b EXITED 5 5 0", "PROC c EXITED 7 2 4", "PROC d EXITED 7 2 3",
        "CPU 0 7 2", "CPU 1 7 2",
    ]


PLACE = """
    SPAWN at=0 name=a prio=5 prog=C5
    SPAWN at=0 name=c prio=5 prog=C6
    SPAWN at=1 name=d prio=5 prog=C4
    SPAWN at=1 name=b prio=5 prog=C2
"""


def test_srtf_preempted_process_at_the_head_or_tail():
    # One CPU, margin 1. a (5) runs 0. At 1, b (2) preempts a (4 left), and a (4) cannot preempt b (2). At 3, b
    # exits; a and d both have 4 ticks left. HEAD: a entered the ready queue at its head, before c and d, so a runs
    # 3 to 6, then d, then c (6).
    assert run(sjf(policy="SRTF", preempted_to="HEAD"), PLACE) == [
        "0 ARRIVE a", "0 ARRIVE c", "0 DISPATCH a 0", "1 ARRIVE d", "1 ARRIVE b", "1 PREEMPT a", "1 DISPATCH b 0",
        "3 EXIT b", "3 DISPATCH a 0", "7 EXIT a", "7 DISPATCH d 0", "11 EXIT d", "11 DISPATCH c 0", "17 EXIT c",
        "END 17", "PROC a EXITED 7 5 2", "PROC c EXITED 17 6 11", "PROC d EXITED 11 4 6", "PROC b EXITED 3 2 0",
        "CPU 0 17 5",
    ]
    # TAIL: a entered behind d, so d runs first.
    assert run(sjf(policy="SRTF", preempted_to="TAIL"), PLACE) == [
        "0 ARRIVE a", "0 ARRIVE c", "0 DISPATCH a 0", "1 ARRIVE d", "1 ARRIVE b", "1 PREEMPT a", "1 DISPATCH b 0",
        "3 EXIT b", "3 DISPATCH d 0", "7 EXIT d", "7 DISPATCH a 0", "11 EXIT a", "11 DISPATCH c 0", "17 EXIT c",
        "END 17", "PROC a EXITED 11 5 6", "PROC c EXITED 17 6 11", "PROC d EXITED 7 4 2", "PROC b EXITED 3 2 0",
        "CPU 0 17 5",
    ]


def test_srtf_with_deadlines():
    # The real-time process r (4) comes first in policy order and preempts a (2 left) by the rule of deadlines,
    # although it has more ticks left. At 2, c (1) has fewer ticks left than r (3), but a running real-time process
    # is never preempted by another process. r exits at 5; then c (1) goes before a (2).
    spec = sjf(policy="SRTF", features={"edf": {"miss": "DEMOTE"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C3
        SPAWN at=1 name=r prio=5 prog=C4 deadline=20
        SPAWN at=2 name=c prio=5 prog=C1
    """) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 ARRIVE r", "1 PREEMPT a", "1 DISPATCH r 0", "2 ARRIVE c", "5 EXIT r",
        "5 DISPATCH c 0", "6 EXIT c", "6 DISPATCH a 0", "8 EXIT a",
        "END 8", "PROC a EXITED 8 3 5", "PROC r EXITED 5 4 0", "PROC c EXITED 6 1 3", "CPU 0 8 4",
    ]


def test_texts():
    text = describe_spec(sjf())
    assert "The scheduling policy is `SJF`" in text and "`EXPIRE`" not in text and "`PREEMPT`" not in text
    text = describe_spec(sjf(policy="SRTF", margin=2))
    assert "at least 2 more ticks left" in text and "`PREEMPT`" in text and "`EXPIRE`" not in text


def test_sjf_smoke():
    smoke(["sjf"], n_specs=8, n_workloads=10)
    smoke(["sjf", "aging", "inherit", "edf", "affinity", "hotplug", "stop", "quota", "switchcost", "fork", "kill"],
          n_specs=8, n_workloads=10)
    rnd = random.Random(3)
    for n in range(8):
        spec = sjf(policy="SRTF", ties=rnd.choice(("QUEUE", "URGENCY")), margin=rnd.randint(1, 3), cpus=1 + n % 3)
        for _ in range(10):
            run(spec, "\n".join(generate_workload(spec, rnd, ("crowd",))))


def test_sjf_changes_have_witnesses():
    found = witnessed_changes("sjf")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under the policies `SJF` and `SRTF`, processes with equally many ticks left", 0) >= 6, found
    # The margin is a change only under SRTF.
    rnd = random.Random(1)
    witnessed = 0
    for margin in (1, 2, 3):
        spec = sjf(policy="SRTF", margin=margin, cpus=2)
        other = spec.with_param("sjf", "margin", margin % 3 + 1)
        witnessed += telling_workload(spec, other, ("crowd",), rnd) is not None
    assert witnessed == 3
