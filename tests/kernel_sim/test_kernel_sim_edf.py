"""Deadlines on hand-checked workloads: real-time processes first by earliest deadline, their preemptions under every
policy, their protection, and deadline misses."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec

MISS = """
    SPAWN at=0 name=a prio=5 prog=C6
    SPAWN at=1 name=b prio=5 prog=C2 deadline=5
    SPAWN at=1 name=c prio=5 prog=C3 deadline=4
"""


def test_preemption_under_rr_and_kill_at_a_miss():
    # RR, 3 ticks. At 1, c (deadline 4) is first, then b; c preempts a, which is not real-time; b cannot preempt c
    # (5 is not earlier than 4). c ends at 4, its deadline, so it does not miss it. b runs tick 4 and misses its
    # deadline at 5 with 1 tick left: it is killed. a runs 5 to 7, expires at 8, ends at 10.
    spec = spec_of(policy="RR", slice_=3, features={"edf": {"miss": "KILL"}})
    assert run(spec, MISS) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 ARRIVE b", "1 ARRIVE c", "1 PREEMPT a", "1 DISPATCH c 0", "4 EXIT c",
        "4 DISPATCH b 0", "5 MISS b", "5 KILLED b", "5 DISPATCH a 0", "8 EXPIRE a", "8 DISPATCH a 0", "10 EXIT a",
        "END 10", "PROC a EXITED 10 6 4", "PROC b KILLED 5 1 3", "PROC c EXITED 4 3 0", "CPU 0 10 5",
    ]
    # DEMOTE: b goes on as a normal process and ends at 6; a runs 6 to 8, expires at 9, ends at 11.
    spec = spec_of(policy="RR", slice_=3, features={"edf": {"miss": "DEMOTE"}})
    assert run(spec, MISS) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 ARRIVE b", "1 ARRIVE c", "1 PREEMPT a", "1 DISPATCH c 0", "4 EXIT c",
        "4 DISPATCH b 0", "5 MISS b", "6 EXIT b", "6 DISPATCH a 0", "9 EXPIRE a", "9 DISPATCH a 0", "11 EXIT a",
        "END 11", "PROC a EXITED 11 6 5", "PROC b EXITED 6 2 3", "PROC c EXITED 4 3 0", "CPU 0 11 5",
    ]


def test_real_time_processes_are_protected_under_priority():
    # PRIORITY with preemption, 2 CPUs. r1 (real-time, prio 1) and n1 (3) run from 0. hi (9) arrives at 1: r1 is
    # protected, so hi preempts n1, not r1. r2 (real-time, deadline 10) arrives at 2: it preempts the least urgent
    # running process that is not real-time, hi. hi then cannot preempt anyone: both running processes are
    # real-time.
    spec = spec_of(cpus=2, policy="PRIORITY", slice_=8, preempt=True, features={"edf": {"miss": "DEMOTE"}})
    assert run(spec, """
        SPAWN at=0 name=r1 prio=1 prog=C6 deadline=30
        SPAWN at=0 name=n1 prio=3 prog=C6
        SPAWN at=1 name=hi prio=9 prog=C2
        SPAWN at=2 name=r2 prio=1 prog=C2 deadline=10
    """) == [
        "0 ARRIVE r1", "0 ARRIVE n1", "0 DISPATCH r1 0", "0 DISPATCH n1 1", "1 ARRIVE hi", "1 PREEMPT n1",
        "1 DISPATCH hi 1", "2 ARRIVE r2", "2 PREEMPT hi", "2 DISPATCH r2 1", "4 EXIT r2", "4 DISPATCH hi 1",
        "5 EXIT hi", "5 DISPATCH n1 1", "6 EXIT r1", "10 EXIT n1",
        "END 10", "PROC r1 EXITED 6 6 0", "PROC n1 EXITED 10 6 4", "PROC hi EXITED 5 2 2", "PROC r2 EXITED 4 2 0",
        "CPU 0 6 1", "CPU 1 10 5",
    ]


def test_earlier_deadline_preempts_under_fcfs():
    # FCFS gains preemption. y (deadline 8) preempts x (deadline 20) at 1. z (deadline 8) arrives at 2 and cannot
    # preempt y, whose deadline is not later; it goes before x in policy order.
    spec = spec_of(policy="FCFS", features={"edf": {"miss": "KILL"}})
    assert run(spec, """
        SPAWN at=0 name=x prio=5 prog=C4 deadline=20
        SPAWN at=1 name=y prio=5 prog=C2 deadline=8
        SPAWN at=2 name=z prio=5 prog=C1 deadline=8
    """) == [
        "0 ARRIVE x", "0 DISPATCH x 0", "1 ARRIVE y", "1 PREEMPT x", "1 DISPATCH y 0", "2 ARRIVE z", "3 EXIT y",
        "3 DISPATCH z 0", "4 EXIT z", "4 DISPATCH x 0", "7 EXIT x",
        "END 7", "PROC x EXITED 7 4 3", "PROC y EXITED 3 2 0", "PROC z EXITED 4 1 1", "CPU 0 7 4",
    ]
    text = describe_spec(spec)
    assert "The preempted process enters the ready queue at its tail." in text


def test_a_child_inherits_the_deadline():
    # p forks p.1 at 1 (deadline 4 too). At 4, p expires first, then both miss, in creation order, and are killed.
    spec = spec_of(policy="RR", slice_=4, features={"fork": {"child_queue": "TAIL", "child_prio": "SAME"},
                                                     "edf": {"miss": "KILL"}})
    assert run(spec, "SPAWN at=0 name=p prio=5 prog=C1,F,C5 deadline=4") == [
        "0 ARRIVE p", "0 DISPATCH p 0", "1 FORK p p.1", "4 EXPIRE p", "4 MISS p", "4 KILLED p", "4 MISS p.1",
        "4 KILLED p.1", "END 4", "PROC p KILLED 4 4 0 -", "PROC p.1 KILLED 4 0 3 p", "CPU 0 4 1",
    ]


def test_a_killed_real_time_process_releases_its_mutex():
    # r (real-time, deadline 3) runs first, locks mutex 1 at 1 and misses its deadline at 3 with 3 ticks left: it is
    # killed, and its termination releases mutex 1. w then runs, locks the free mutex at 4, and releases it when it
    # exits at 5.
    spec = spec_of(policy="RR", slice_=4, features={"mutex": {"handoff": "FIFO"}, "edf": {"miss": "KILL"}})
    assert run(spec, """
        SPAWN at=0 name=r prio=5 prog=C1,L1,C5 deadline=3
        SPAWN at=0 name=w prio=5 prog=C1,L1,C1
    """) == [
        "0 ARRIVE r", "0 ARRIVE w", "0 DISPATCH r 0", "1 LOCK r 1", "3 MISS r", "3 KILLED r", "3 UNLOCK r 1",
        "3 DISPATCH w 0", "4 LOCK w 1", "5 EXIT w", "5 UNLOCK w 1",
        "END 5", "PROC r KILLED 3 3 0", "PROC w EXITED 5 2 3", "CPU 0 5 2", "MUTEX 1 - 0", "MUTEX 2 - 0",
        "MUTEX 3 - 0",
    ]


def test_edf_smoke():
    smoke(["edf"], n_specs=10, n_workloads=10)
    smoke(["edf", "mlfq", "fair", "lottery", "mutex", "fork", "kill", "cpulimit"], n_specs=10, n_workloads=10)


def test_edf_changes_have_witnesses():
    found = witnessed_changes("edf")
    assert found.get("add", 0) >= 8 and found.get("A process that misses its deadline", 0) >= 6, found
