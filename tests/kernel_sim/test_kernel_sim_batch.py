"""Batch processes on hand-checked workloads: they come last in policy order, never preempt, and the other processes
preempt them under every policy."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_a_process_preempts_a_batch_process_under_rr():
    # RR, which never preempts by itself, with 4 ticks. The batch process b runs from 0; a arrives at 2, no CPU is
    # idle, a is not a batch process, so it preempts b. a exits at 4, b runs its last 4 ticks.
    spec = spec_of(policy="RR", slice_=4, features={"batch": {"victim": "CPU"}})
    assert run(spec, """
        SPAWN at=0 name=b prio=5 prog=C6 batch=1
        SPAWN at=2 name=a prio=5 prog=C2
    """) == [
        "0 ARRIVE b", "0 DISPATCH b 0", "2 ARRIVE a", "2 PREEMPT b", "2 DISPATCH a 0", "4 EXIT a", "4 DISPATCH b 0",
        "8 EXIT b",
        "END 8", "PROC b EXITED 8 6 2", "PROC a EXITED 4 2 0", "CPU 0 8 3",
    ]


def test_batch_processes_come_last_and_never_preempt():
    # PRIORITY with preemption, a larger number more urgent. At 1, the policy order is b (9), c (2), and with b a
    # batch process it is c, b. c is not more urgent than a (3), and b never preempts, so a runs on. Then c runs,
    # then b, although b is the most urgent.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, features={"batch": {"victim": "CPU"}})
    assert run(spec, """
        SPAWN at=0 name=a prio=3 prog=C3
        SPAWN at=1 name=b prio=9 prog=C2 batch=1
        SPAWN at=1 name=c prio=2 prog=C2
    """) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 ARRIVE b", "1 ARRIVE c", "3 EXIT a", "3 DISPATCH c 0", "5 EXIT c",
        "5 DISPATCH b 0", "7 EXIT b",
        "END 7", "PROC a EXITED 3 3 0", "PROC b EXITED 7 2 4", "PROC c EXITED 5 2 2", "CPU 0 7 3",
    ]


WORKLOAD = """
    SPAWN at=0 name=x prio=2 prog=C5 batch=1
    SPAWN at=1 name=y prio=7 prog=C5 batch=1
    SPAWN at=2 name=z prio=5 prog=C2
"""


def test_the_victim_is_on_the_highest_cpu_or_the_least_urgent():
    # PRIORITY without preemption, 2 CPUs. x runs on CPU 0 from 0, y on CPU 1 from 1. At 2, z preempts a batch
    # process: by CPU, y on CPU 1; by urgency, x (2), on CPU 0.
    spec = spec_of(cpus=2, policy="PRIORITY", slice_=8, preempt=False, features={"batch": {"victim": "CPU"}})
    assert run(spec, WORKLOAD) == [
        "0 ARRIVE x", "0 DISPATCH x 0", "1 ARRIVE y", "1 DISPATCH y 1", "2 ARRIVE z", "2 PREEMPT y",
        "2 DISPATCH z 1", "4 EXIT z", "4 DISPATCH y 1", "5 EXIT x", "8 EXIT y",
        "END 8", "PROC x EXITED 5 5 0", "PROC y EXITED 8 5 2", "PROC z EXITED 4 2 0", "CPU 0 5 1", "CPU 1 7 3",
    ]
    spec = spec_of(cpus=2, policy="PRIORITY", slice_=8, preempt=False, features={"batch": {"victim": "URGENCY"}})
    assert run(spec, WORKLOAD) == [
        "0 ARRIVE x", "0 DISPATCH x 0", "1 ARRIVE y", "1 DISPATCH y 1", "2 ARRIVE z", "2 PREEMPT x",
        "2 DISPATCH z 0", "4 EXIT z", "4 DISPATCH x 0", "6 EXIT y", "7 EXIT x",
        "END 7", "PROC x EXITED 7 5 2", "PROC y EXITED 6 5 0", "PROC z EXITED 4 2 0", "CPU 0 7 3", "CPU 1 5 1",
    ]


def test_real_time_batch_processes():
    # Deadlines with DEMOTE. r is a real-time batch process: it comes after n, which is neither, so n runs first.
    spec = spec_of(policy="RR", slice_=8, features={"edf": {"miss": "DEMOTE"}, "batch": {"victim": "CPU"}})
    assert run(spec, """
        SPAWN at=0 name=r prio=5 prog=C3 deadline=50 batch=1
        SPAWN at=0 name=n prio=5 prog=C2
    """) == [
        "0 ARRIVE r", "0 ARRIVE n", "0 DISPATCH n 0", "2 EXIT n", "2 DISPATCH r 0", "5 EXIT r",
        "END 5", "PROC r EXITED 5 3 2", "PROC n EXITED 2 2 0", "CPU 0 5 2",
    ]
    # A running real-time batch process is not preempted by n, which is not a real-time process.
    assert run(spec, """
        SPAWN at=0 name=r prio=5 prog=C3 deadline=50 batch=1
        SPAWN at=1 name=n prio=5 prog=C2
    """)[:6] == ["0 ARRIVE r", "0 DISPATCH r 0", "1 ARRIVE n", "3 EXIT r", "3 DISPATCH n 0", "5 EXIT n"]


def test_a_child_of_a_batch_process_is_a_batch_process():
    # FCFS, children at the head of the ready queue. The batch process p forks p.1 at 1, and q arrives at 1. The
    # queue order is p.1, q; p.1 is a batch process too, so the policy order is q, p.1, and q preempts p, which runs
    # a batch process. Then p.1 and p, both batch processes, run in queue order. Were p.1 not a batch process, it
    # would come first and preempt p.
    spec = spec_of(policy="FCFS", features={"fork": {"child_prio": "SAME", "child_queue": "HEAD"},
                                            "batch": {"victim": "CPU"}})
    assert run(spec, """
        SPAWN at=0 name=p prio=5 prog=C1,F,C1 batch=1
        SPAWN at=1 name=q prio=5 prog=C1
    """)[:11] == ["0 ARRIVE p", "0 DISPATCH p 0", "1 FORK p p.1", "1 ARRIVE q", "1 PREEMPT p", "1 DISPATCH q 0",
                  "2 EXIT q", "2 DISPATCH p.1 0", "3 EXIT p.1", "3 DISPATCH p 0", "4 EXIT p"]


def test_batch_smoke():
    smoke(["batch"], n_specs=10, n_workloads=10)
    smoke(["batch", "edf", "affinity", "hotplug", "mlfq", "fair", "lottery", "fork", "stop", "decay", "interactive"],
          n_specs=10, n_workloads=10)


def test_batch_changes_have_witnesses():
    found = witnessed_changes("batch")
    assert found.get("add", 0) >= 8, found
    assert found.get("A process that preempts a batch process", 0) >= 4, found
