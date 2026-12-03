"""The event histogram on hand-checked workloads. Every expected output was derived from the texts of the
specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C1,L1,C2,U1,C1
    SPAWN at=0 name=bbb prio=5 prog=C2,L1,C1,I1,C1
    SPAWN at=0 name=ccc prio=5 prog=C9
    KILL at=2 name=ccc
    KILL at=9 name=zzz
"""
# FCFS, two CPUs. aaa (CPU 0) takes mutex 1 at 1; bbb (CPU 1) blocks on it at 2; ccc, READY, is killed at 2. aaa
# releases mutex 1 at 3 and bbb takes it, wakes and is dispatched on CPU 1. aaa exits at 4, when bbb blocks for I/O
# until 5; bbb is dispatched on CPU 0 at 5, exits at 6 and releases mutex 1. The KILL of t9 names no process.
EVENTS = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 LOCK aaa 1",
          "2 BLOCK bbb MUTEX", "2 KILLED ccc", "3 UNLOCK aaa 1", "3 LOCK bbb 1", "3 WAKE bbb", "3 DISPATCH bbb 1",
          "4 EXIT aaa", "4 BLOCK bbb IO", "5 WAKE bbb", "5 DISPATCH bbb 0", "6 EXIT bbb", "6 UNLOCK bbb 1",
          "9 KILL_FAILED zzz", "END 10", "PROC aaa EXITED 4 4 0", "PROC bbb EXITED 6 4 0", "PROC ccc KILLED 2 0 2",
          "CPU 0 5 2", "CPU 1 3 2", "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]
# Counts: ARRIVE 3, DISPATCH 4, LOCK 2, BLOCK 2 (MUTEX 1, IO 1), KILLED 1, UNLOCK 2, WAKE 2, EXIT 2, KILL_FAILED 1.
# In ASCII order, KILLED comes before KILL_FAILED (E before _), and BLOCK:IO before BLOCK:MUTEX.
EXPECTED = {
    ("FIRST", "TOGETHER"): "ARRIVE 3, DISPATCH 4, LOCK 2, BLOCK 2, KILLED 1, UNLOCK 2, WAKE 2, EXIT 2, KILL_FAILED 1",
    ("FIRST", "REASON"): "ARRIVE 3, DISPATCH 4, LOCK 2, BLOCK:MUTEX 1, KILLED 1, UNLOCK 2, WAKE 2, EXIT 2, "
                         "BLOCK:IO 1, KILL_FAILED 1",
    ("NAME", "TOGETHER"): "ARRIVE 3, BLOCK 2, DISPATCH 4, EXIT 2, KILLED 1, KILL_FAILED 1, LOCK 2, UNLOCK 2, WAKE 2",
    ("NAME", "REASON"): "ARRIVE 3, BLOCK:IO 1, BLOCK:MUTEX 1, DISPATCH 4, EXIT 2, KILLED 1, KILL_FAILED 1, LOCK 2, "
                        "UNLOCK 2, WAKE 2",
    ("COUNT", "TOGETHER"): "DISPATCH 4, ARRIVE 3, BLOCK 2, EXIT 2, LOCK 2, UNLOCK 2, WAKE 2, KILLED 1, KILL_FAILED 1",
    ("COUNT", "REASON"): "DISPATCH 4, ARRIVE 3, EXIT 2, LOCK 2, UNLOCK 2, WAKE 2, BLOCK:IO 1, BLOCK:MUTEX 1, "
                         "KILLED 1, KILL_FAILED 1",
}


@pytest.mark.parametrize("order,blocks", list(EXPECTED))
def test_orders_and_keys(order, blocks):
    spec = spec_of(cpus=2, policy="FCFS", features={"mutex": {"handoff": "FIFO"}, "kill": {"blocked": "NOW"},
                                                    "histogram": {"order": order, "blocks": blocks}})
    hist = [f"HIST {item}" for item in EXPECTED[order, blocks].split(", ")]
    assert run(spec, WORKLOAD) == EVENTS + hist


def test_histogram_smoke_and_witnesses():
    smoke(["histogram"], n_specs=8, n_workloads=8)
    smoke(["histogram", "ps", "top", "loadavg", "profile", "kill", "sleep", "semaphore"], n_specs=8, n_workloads=8,
          seed=6)
    found = witnessed_changes("histogram")
    assert found.get("add", 0) >= 8, found
    assert found.get("The lines of the event histogram", 0) >= 12 and found.get("The event histogram", 0) >= 6, found
