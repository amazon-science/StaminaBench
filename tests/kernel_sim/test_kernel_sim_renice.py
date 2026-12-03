"""The renice feature (command RENICE) on hand-checked workloads. Every expected output was derived from the texts of
the specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


@pytest.mark.parametrize("requeue,name,first", [
    ("STAY", "bbb", "bbb"), ("HEAD", "bbb", "bbb"), ("TAIL", "bbb", "ccc"),
    ("STAY", "ccc", "bbb"), ("HEAD", "ccc", "ccc"), ("TAIL", "ccc", "bbb"),
])
def test_ready_process_place(requeue, name, first):
    # FCFS: the ready queue is bbb ccc while aaa runs. RENICE at t1 of a READY process keeps its place (STAY) or
    # moves it to the head or the tail; aaa exits at t2, and the first process of the queue is dispatched.
    spec = spec_of(cpus=1, policy="FCFS", features={"renice": {"requeue": requeue}})
    out = run(spec, f"""
        SPAWN at=0 name=aaa prio=5 prog=C2
        SPAWN at=0 name=bbb prio=5 prog=C1
        SPAWN at=0 name=ccc prio=5 prog=C1
        RENICE at=1 name={name} prio=2
    """)
    second = "ccc" if first == "bbb" else "bbb"
    assert out[:9] == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", f"1 RENICE {name} 2",
                       "2 EXIT aaa", f"2 DISPATCH {first} 0", f"3 EXIT {first}", f"3 DISPATCH {second} 0"]


def test_renice_preempts_in_the_same_tick_and_failures():
    # PRIORITY with preemption, a larger number is more urgent. aaa (5) runs; at t1 bbb is raised to 7 and moves to
    # the tail of the ready queue (ccc bbb). In the dispatch step of t1 bbb, first in policy order, is more urgent
    # than aaa: PREEMPT aaa, which enters the tail. RENICE of an unknown name fails; at t4 bbb has terminated.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=5, preempt=True, urgent="HIGH",
                   features={"renice": {"requeue": "TAIL"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C4
        SPAWN at=0 name=bbb prio=3 prog=C2
        SPAWN at=0 name=ccc prio=3 prog=C2
        RENICE at=1 name=zzz prio=4
        RENICE at=1 name=bbb prio=7
        RENICE at=4 name=bbb prio=1
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0",
        "1 RENICE_FAILED zzz", "1 RENICE bbb 7", "1 PREEMPT aaa", "1 DISPATCH bbb 0",
        "3 EXIT bbb", "3 DISPATCH aaa 0",
        "4 RENICE_FAILED bbb",
        "6 EXIT aaa", "6 DISPATCH ccc 0",
        "8 EXIT ccc",
        "END 8", "PROC aaa EXITED 6 4 2", "PROC bbb EXITED 3 2 1", "PROC ccc EXITED 8 2 6", "CPU 0 8 4",
    ]


def test_renice_running_process_lowers_it_below_a_ready_one():
    # PRIORITY with preemption, a smaller number is more urgent. aaa (2) runs, bbb (4) waits. RENICE aaa to 6 at t1:
    # bbb is now more urgent than the running aaa, and preempts it in the dispatch step.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=5, preempt=True, urgent="LOW",
                   features={"renice": {"requeue": "STAY"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=2 prog=C3
        SPAWN at=0 name=bbb prio=4 prog=C1
        RENICE at=1 name=aaa prio=6
    """)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 RENICE aaa 6", "1 PREEMPT aaa",
                   "1 DISPATCH bbb 0", "2 EXIT bbb", "2 DISPATCH aaa 0", "4 EXIT aaa",
                   "END 4", "PROC aaa EXITED 4 3 1", "PROC bbb EXITED 2 1 1", "CPU 0 4 3"]


def test_renice_of_a_waiter_changes_the_hand_over_by_urgency():
    # 3 CPUs, FCFS, hand-over to the most urgent waiter, a larger number is more urgent. aaa takes mutex 1 at t1;
    # bbb (4) and ccc (3) block on it at t2. RENICE ccc to 8 at t2: at t4 aaa unlocks and ccc, now the most urgent
    # waiter, takes the mutex and wakes. ccc exits at t5 holding mutex 1, which passes to bbb.
    spec = spec_of(cpus=3, policy="FCFS", urgent="HIGH",
                   features={"mutex": {"handoff": "PRIORITY"}, "renice": {"requeue": "STAY"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,L1,C3,U1,C1
        SPAWN at=0 name=bbb prio=4 prog=C2,L1,C1
        SPAWN at=0 name=ccc prio=3 prog=C2,L1,C1
        RENICE at=2 name=ccc prio=8
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2",
        "1 LOCK aaa 1",
        "2 BLOCK bbb MUTEX", "2 BLOCK ccc MUTEX", "2 RENICE ccc 8",
        "4 UNLOCK aaa 1", "4 LOCK ccc 1", "4 WAKE ccc", "4 DISPATCH ccc 1",
        "5 EXIT aaa", "5 EXIT ccc", "5 UNLOCK ccc 1", "5 LOCK bbb 1", "5 WAKE bbb", "5 DISPATCH bbb 0",
        "6 EXIT bbb", "6 UNLOCK bbb 1",
        "END 6", "PROC aaa EXITED 5 5 0", "PROC bbb EXITED 6 3 0", "PROC ccc EXITED 5 3 0",
        "CPU 0 6 2", "CPU 1 3 2", "CPU 2 2 1", "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0",
    ]


def test_child_takes_the_new_priority():
    # PRIORITY without preemption, a larger number is more urgent. RENICE par to 8 at t1, before it forks at t2: the
    # child par.1 gets 8. ccc (6) arrives at t3, when par exits: par.1 is more urgent and is dispatched first.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=5, preempt=False, urgent="HIGH",
                   features={"fork": {"child_queue": "TAIL", "child_prio": "SAME"}, "renice": {"requeue": "STAY"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=2 prog=C2,F,C1
        RENICE at=1 name=par prio=8
        SPAWN at=3 name=ccc prio=6 prog=C1
    """)
    assert out == ["0 ARRIVE par", "0 DISPATCH par 0", "1 RENICE par 8", "2 FORK par par.1", "3 EXIT par",
                   "3 ARRIVE ccc", "3 DISPATCH par.1 0", "4 EXIT par.1", "4 DISPATCH ccc 0", "5 EXIT ccc",
                   "END 5", "PROC par EXITED 3 3 0 -", "PROC par.1 EXITED 4 1 1 par", "PROC ccc EXITED 5 1 1 -",
                   "CPU 0 5 3"]


def test_smoke_and_witnesses():
    smoke(["renice"], n_specs=10, n_workloads=10)
    found = witnessed_changes("renice")
    assert found.get("add", 0) >= 7
    assert found.get("A RENICE command of a `READY` process", 0) >= 10
