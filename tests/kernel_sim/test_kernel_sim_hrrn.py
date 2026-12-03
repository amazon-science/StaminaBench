"""The HRRN policy on hand-checked workloads: the response ratio (w + s) / s compared exactly, queue order among equal
ratios, the waiting time since the last entry or the whole ready time, and the time slices of the core."""

import random

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.changes import telling_workload
from staminabench.benchmarks.kernel_sim.describe import describe_spec


def hrrn(slices=False, wait="LAST", features=None, **core):
    return spec_of(policy="HRRN", features={"hrrn": {"slices": slices, "wait": wait}, **(features or {})}, **core)


def test_highest_ratio_first_and_queue_order_among_equal_ratios():
    # a runs 0 to 2 alone, without time slices. At 3, w = 3 − 1 = 2 for b and e, and 3 − 2 = 1 for c. b: (2 + 2) / 2
    # = 2, e: (2 + 4) / 4, c: (1 + 1) / 1 = 2. b and c are equal, 4 × 1 = 2 × 2, and b comes first in queue order.
    # At 5: c (3 + 1) / 1 = 4 against e (4 + 4) / 4 = 2, so c runs before e, which arrived before it.
    assert run(hrrn(), """
        SPAWN at=0 name=a prio=5 prog=C3
        SPAWN at=1 name=b prio=5 prog=C2
        SPAWN at=1 name=e prio=5 prog=C4
        SPAWN at=2 name=c prio=5 prog=C1
    """) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 ARRIVE b", "1 ARRIVE e", "2 ARRIVE c", "3 EXIT a", "3 DISPATCH b 0",
        "5 EXIT b", "5 DISPATCH c 0", "6 EXIT c", "6 DISPATCH e 0", "10 EXIT e",
        "END 10", "PROC a EXITED 3 3 0", "PROC b EXITED 5 2 2", "PROC e EXITED 10 4 5", "PROC c EXITED 6 1 3",
        "CPU 0 10 4",
    ]


WAIT = """
    SPAWN at=0 name=h prio=5 prog=C4
    SPAWN at=0 name=x prio=5 prog=C1,I1,C2
    SPAWN at=1 name=y prio=5 prog=C2
    SPAWN at=5 name=z prio=5 prog=C3
"""


def test_waiting_since_the_last_entry_or_in_all():
    # h and x both have ratio 1 at 0, and h runs 0 to 3. At 4, x (w 4, s 1) beats y (w 3, s 2). x blocks at 5 until
    # 6; y (w 4, s 2) beats z (w 0). At 7, y exits, and z entered at 5 and x at 6.
    # LAST: z is (2 + 3) / 3 and x (1 + 2) / 2; 5 × 2 > 3 × 3, so z runs first.
    assert run(hrrn(wait="LAST"), WAIT) == [
        "0 ARRIVE h", "0 ARRIVE x", "0 DISPATCH h 0", "1 ARRIVE y", "4 EXIT h", "4 DISPATCH x 0", "5 BLOCK x IO",
        "5 ARRIVE z", "5 DISPATCH y 0", "6 WAKE x", "7 EXIT y", "7 DISPATCH z 0", "10 EXIT z", "10 DISPATCH x 0",
        "12 EXIT x",
        "END 12", "PROC h EXITED 4 4 0", "PROC x EXITED 12 3 8", "PROC y EXITED 7 2 4", "PROC z EXITED 10 3 2",
        "CPU 0 12 5",
    ]
    # TOTAL: x has waited 4 ticks before it ran and 1 since it woke, so (5 + 2) / 2 against z (2 + 3) / 3: x first.
    assert run(hrrn(wait="TOTAL"), WAIT) == [
        "0 ARRIVE h", "0 ARRIVE x", "0 DISPATCH h 0", "1 ARRIVE y", "4 EXIT h", "4 DISPATCH x 0", "5 BLOCK x IO",
        "5 ARRIVE z", "5 DISPATCH y 0", "6 WAKE x", "7 EXIT y", "7 DISPATCH x 0", "9 EXIT x", "9 DISPATCH z 0",
        "12 EXIT z",
        "END 12", "PROC h EXITED 4 4 0", "PROC x EXITED 9 3 5", "PROC y EXITED 7 2 4", "PROC z EXITED 12 3 4",
        "CPU 0 12 5",
    ]


def test_time_slices_of_the_core():
    # Slice 2. a runs 0 and 1 and expires; it enters the tail with w = 0 and s = 3. c (2 + 1) / 1 beats b (2 + 4) /
    # 4, unlike round robin. At 3, b (3 + 4) / 4 beats a (1 + 3) / 3: 7 × 3 > 4 × 4. b expires at 5 (2 left): a
    # (3 + 3) / 3 = 2 beats b (0 + 2) / 2 = 1. a expires at 7 (1 left): b (2 + 2) / 2 beats a (0 + 1) / 1.
    assert run(hrrn(slices=True, slice_=2), """
        SPAWN at=0 name=a prio=5 prog=C5
        SPAWN at=0 name=b prio=5 prog=C4
        SPAWN at=0 name=c prio=5 prog=C1
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH c 0", "3 EXIT c",
        "3 DISPATCH b 0", "5 EXPIRE b", "5 DISPATCH a 0", "7 EXPIRE a", "7 DISPATCH b 0", "9 EXIT b",
        "9 DISPATCH a 0", "10 EXIT a",
        "END 10", "PROC a EXITED 10 5 5", "PROC b EXITED 9 4 5", "PROC c EXITED 3 1 2", "CPU 0 10 6",
    ]


def test_renice_does_not_restart_the_waiting_time():
    # The RENICE at 2 moves b to the tail, behind c, but b keeps w. At 3, b has (3 + 2) / 2 and c (2 + 2) / 2, so b
    # runs first.
    spec = hrrn(features={"renice": {"requeue": "TAIL"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=5 prog=C3
        SPAWN at=0 name=b prio=5 prog=C2
        SPAWN at=1 name=c prio=5 prog=C2
        RENICE at=2 name=b prio=4
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "1 ARRIVE c", "2 RENICE b 4", "3 EXIT a", "3 DISPATCH b 0",
        "5 EXIT b", "5 DISPATCH c 0", "7 EXIT c",
        "END 7", "PROC a EXITED 3 3 0", "PROC b EXITED 5 2 3", "PROC c EXITED 7 2 4", "CPU 0 7 3",
    ]


def test_texts():
    text = describe_spec(hrrn())
    assert "The scheduling policy is `HRRN`" in text and "`EXPIRE`" not in text and "`PREEMPT`" not in text
    assert "w = t − e" in text
    text = describe_spec(hrrn(slices=True, wait="TOTAL", features={"renice": {"requeue": "HEAD"}}))
    assert "The time slice is 3 ticks" in text and "`EXPIRE`" in text and "w is its ready time" in text


def test_hrrn_smoke():
    smoke(["hrrn"], n_specs=8, n_workloads=10)
    smoke(["hrrn", "aging", "slices", "edf", "affinity", "hotplug", "stop", "quota", "renice", "snapshot", "fork",
           "kill"], n_specs=8, n_workloads=10)


def test_hrrn_changes_have_witnesses():
    found = witnessed_changes("hrrn")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under the `HRRN` policy, the waiting time of a process", 0) >= 6, found
    assert sum(n for key, n in found.items() if key.startswith("Under the `HRRN` policy, processes")) >= 8, found
    rnd = random.Random(2)
    assert telling_workload(hrrn(slices=True), hrrn(slices=True, slice_=5), ("crowd",), rnd) is not None
