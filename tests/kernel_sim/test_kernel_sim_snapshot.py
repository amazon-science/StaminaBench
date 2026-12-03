"""The snapshot feature (command SNAPSHOT) on hand-checked workloads. Every expected output was derived from the
texts of the specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    SPAWN at=0 name=aaa prio=2 prog=C3
    SPAWN at=0 name=bbb prio=3 prog=C1
    SNAPSHOT at=0
    SPAWN at=0 name=ccc prio=7 prog=C1
    SNAPSHOT at=6
"""
# PRIORITY without preemption, a larger number is more urgent: ccc (7), then bbb (3), then aaa (2).
TAIL = ["1 EXIT ccc", "1 DISPATCH bbb 0", "2 EXIT bbb", "2 DISPATCH aaa 0", "5 EXIT aaa",
        "6 SNAP_READY -", "6 SNAP_CPU 0 -",  # the ready queue is empty and CPU 0 idle; the run ends at t7
        "END 7", "PROC aaa EXITED 5 3 2", "PROC bbb EXITED 2 1 1", "PROC ccc EXITED 1 1 0", "CPU 0 5 3"]


@pytest.mark.parametrize("order,ready", [("POLICY", "bbb aaa"), ("QUEUE", "aaa bbb")])
def test_snapshot_in_the_commands_step(order, ready):
    # The first SNAPSHOT takes effect after the SPAWN commands before it: aaa and bbb are ready, ccc not yet
    # created, and CPU 0 is idle.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=5, preempt=False,
                   features={"snapshot": {"order": order, "when": "COMMAND"}})
    out = run(spec, WORKLOAD)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", f"0 SNAP_READY {ready}", "0 SNAP_CPU 0 -", "0 ARRIVE ccc",
                   "0 DISPATCH ccc 0"] + TAIL


@pytest.mark.parametrize("order,ready", [("POLICY", "bbb aaa"), ("QUEUE", "aaa bbb")])
def test_snapshot_after_the_dispatch_step(order, ready):
    # The snapshot of t0 is written after the dispatch step: ccc runs on CPU 0, aaa and bbb are ready.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=5, preempt=False,
                   features={"snapshot": {"order": order, "when": "DISPATCH"}})
    out = run(spec, WORKLOAD)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH ccc 0", f"0 SNAP_READY {ready}",
                   "0 SNAP_CPU 0 ccc"] + TAIL


def test_two_snapshots_and_two_cpus():
    # 2 CPUs, FCFS. At t1 both snapshots of the tick are written after the dispatch step, one after the other. A
    # stopped process is in no snapshot.
    spec = spec_of(cpus=2, policy="FCFS", features={"stop": {"cont_queue": "TAIL", "slice": "NEW"},
                                                    "snapshot": {"order": "QUEUE", "when": "DISPATCH"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=0 name=bbb prio=5 prog=C1
        SPAWN at=0 name=ccc prio=5 prog=C2
        SPAWN at=0 name=ddd prio=5 prog=C2
        STOP at=1 name=ddd
        SNAPSHOT at=1
        SNAPSHOT at=1
        CONT at=2 name=ddd
    """)
    # t1: bbb exits on CPU 1; ddd (READY) is stopped; ccc is dispatched on CPU 1.
    assert out[:12] == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 ARRIVE ddd", "0 DISPATCH aaa 0",
                        "0 DISPATCH bbb 1", "1 EXIT bbb", "1 STOPPED ddd", "1 DISPATCH ccc 1", "1 SNAP_READY -",
                        "1 SNAP_CPU 0 aaa", "1 SNAP_CPU 1 ccc"]
    assert out[12:15] == ["1 SNAP_READY -", "1 SNAP_CPU 0 aaa", "1 SNAP_CPU 1 ccc"]


def test_smoke_and_witnesses():
    smoke(["snapshot"], n_specs=10, n_workloads=10)
    found = witnessed_changes("snapshot")
    assert found.get("add", 0) >= 7
    assert found.get("A snapshot is", 0) >= 6
