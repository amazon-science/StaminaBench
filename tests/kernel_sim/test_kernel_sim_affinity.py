"""CPU affinity on hand-checked workloads: CPU lists, CPUs the machine lacks, PIN, children and preemption."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def affinity(fallback="ANY", child="SAME", running="MOVE"):
    return {"fallback": fallback, "child": child, "running": running}


def test_lists_skip_processes_and_ignore_absent_cpus():
    spec = spec_of(cpus=2, policy="FCFS", features={"affinity": affinity()})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C2 cpus=1+3
        SPAWN at=0 name=bbb prio=5 prog=C3 cpus=1
        SPAWN at=0 name=ccc prio=5 prog=C1
    """)
    # Tick 0: aaa can run on CPU 1 only (the machine has no CPU 3), the lowest idle CPU it can run on. Then CPU 0
    # is idle: bbb cannot run there, so ccc, the first process that can, is dispatched. Tick 1: ccc exits; bbb
    # cannot run on CPU 0 and FCFS never preempts. Tick 2: aaa exits and bbb gets CPU 1, until tick 5.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 1", "0 DISPATCH ccc 0",
        "1 EXIT ccc", "2 EXIT aaa", "2 DISPATCH bbb 1", "5 EXIT bbb",
        "END 5", "PROC aaa EXITED 2 2 0", "PROC bbb EXITED 5 3 2", "PROC ccc EXITED 1 1 0", "CPU 0 1 1", "CPU 1 5 2",
    ]


def test_fallback_for_a_list_without_available_cpus():
    workload = """
        SPAWN at=0 name=aaa prio=5 prog=C2 cpus=2+3
        SPAWN at=0 name=bbb prio=5 prog=C1 cpus=1
        PIN at=5 name=aaa cpus=0
    """
    # ANY: aaa can run on every CPU and gets CPU 0 at tick 0; it exits at 2, so the PIN at 5 names a terminated
    # process. The simulation goes on until the PIN has taken effect and ends at tick 6.
    out = run(spec_of(cpus=2, policy="FCFS", features={"affinity": affinity(fallback="ANY")}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 EXIT bbb", "2 EXIT aaa",
        "5 PIN_FAILED aaa",
        "END 6", "PROC aaa EXITED 2 2 0", "PROC bbb EXITED 1 1 0", "CPU 0 2 1", "CPU 1 1 1",
    ]
    # WAIT: aaa can run on no CPU and waits in the ready queue for ticks 0 to 4. The PIN at 5 gives it CPU 0, and
    # the new list already counts in the dispatch step of tick 5.
    out = run(spec_of(cpus=2, policy="FCFS", features={"affinity": affinity(fallback="WAIT")}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH bbb 1", "1 EXIT bbb", "5 DISPATCH aaa 0", "7 EXIT aaa",
        "END 7", "PROC aaa EXITED 7 2 5", "PROC bbb EXITED 1 1 0", "CPU 0 2 1", "CPU 1 1 1",
    ]


def test_pin_of_a_running_process_moves_or_stays():
    workload = """
        SPAWN at=0 name=aaa prio=5 prog=C4
        PIN at=1 name=aaa cpus=1
        PIN at=1 name=zzz cpus=0
    """
    # MOVE: at tick 1, aaa cannot run on CPU 0 with its new list: MIGRATE, then PIN_FAILED for zzz, then aaa is
    # dispatched on CPU 1 with a new slice in the same tick and runs ticks 1 to 3.
    out = run(spec_of(cpus=2, policy="RR", slice_=3, features={"affinity": affinity(running="MOVE")}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 MIGRATE aaa", "1 PIN_FAILED zzz", "1 DISPATCH aaa 1", "4 EXIT aaa",
        "END 4", "PROC aaa EXITED 4 4 0", "CPU 0 1 1", "CPU 1 3 1",
    ]
    # STAY: aaa stays on CPU 0 until its slice of 3 ticks expires at 3; then it can run on CPU 1 only.
    out = run(spec_of(cpus=2, policy="RR", slice_=3, features={"affinity": affinity(running="STAY")}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 PIN_FAILED zzz", "3 EXPIRE aaa", "3 DISPATCH aaa 1", "4 EXIT aaa",
        "END 4", "PROC aaa EXITED 4 4 0", "CPU 0 3 1", "CPU 1 1 1",
    ]


def test_children_take_the_list_or_not():
    workload = "SPAWN at=0 name=aaa prio=5 prog=C1,F,C2 cpus=1"
    fork = {"child_queue": "TAIL", "child_prio": "SAME"}
    # SAME: aaa.1, created at tick 1, has the list 1 and waits until aaa exits at 3.
    out = run(spec_of(cpus=2, policy="FCFS", features={"fork": fork, "affinity": affinity(child="SAME")}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 1", "1 FORK aaa aaa.1", "3 EXIT aaa", "3 DISPATCH aaa.1 1", "5 EXIT aaa.1",
        "END 5", "PROC aaa EXITED 3 3 0 -", "PROC aaa.1 EXITED 5 2 2 aaa", "CPU 0 0 0", "CPU 1 5 2",
    ]
    # ALL: aaa.1 has no list and takes CPU 0 at once. At tick 3 the completion step takes CPU 0 first.
    out = run(spec_of(cpus=2, policy="FCFS", features={"fork": fork, "affinity": affinity(child="ALL")}), workload)
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 1", "1 FORK aaa aaa.1", "1 DISPATCH aaa.1 0", "3 EXIT aaa.1", "3 EXIT aaa",
        "END 3", "PROC aaa EXITED 3 3 0 -", "PROC aaa.1 EXITED 3 2 0 aaa", "CPU 0 2 1", "CPU 1 3 1",
    ]


def test_preemption_only_on_cpus_the_process_can_run_on():
    spec = spec_of(cpus=2, policy="PRIORITY", slice_=6, preempt=True, urgent="HIGH", preempted_to="TAIL",
                   features={"affinity": affinity(fallback="WAIT")})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=2 prog=C5
        SPAWN at=0 name=bbb prio=4 prog=C5
        SPAWN at=1 name=ccc prio=6 prog=C2 cpus=0
    """)
    # Tick 1: ccc can run on CPU 0 only, so it preempts bbb there, although aaa on CPU 1 is less urgent. The
    # dispatch step repeats: bbb, now first in policy order, preempts aaa on CPU 1. aaa gets CPU 0 when ccc exits.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH bbb 0", "0 DISPATCH aaa 1",
        "1 ARRIVE ccc", "1 PREEMPT bbb", "1 DISPATCH ccc 0", "1 PREEMPT aaa", "1 DISPATCH bbb 1",
        "3 EXIT ccc", "3 DISPATCH aaa 0", "5 EXIT bbb", "7 EXIT aaa",
        "END 7", "PROC aaa EXITED 7 5 2", "PROC bbb EXITED 5 5 0", "PROC ccc EXITED 3 2 0", "CPU 0 7 3", "CPU 1 5 2",
    ]
    out = run(spec, """
        SPAWN at=0 name=aaa prio=2 prog=C5
        SPAWN at=0 name=bbb prio=4 prog=C5
        SPAWN at=1 name=ccc prio=6 prog=C2 cpus=3
        SPAWN at=1 name=ddd prio=5 prog=C1
        PIN at=8 name=ccc cpus=1
    """)
    # ccc, first in policy order, can run on no CPU: nobody is preempted, although ddd is more urgent than aaa. At
    # tick 5 both running processes exit and ddd takes CPU 0. The PIN at 8 lets ccc run on CPU 1.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH bbb 0", "0 DISPATCH aaa 1", "1 ARRIVE ccc", "1 ARRIVE ddd",
        "5 EXIT bbb", "5 EXIT aaa", "5 DISPATCH ddd 0", "6 EXIT ddd", "8 DISPATCH ccc 1", "10 EXIT ccc",
        "END 10", "PROC aaa EXITED 5 5 0", "PROC bbb EXITED 5 5 0", "PROC ccc EXITED 10 2 7", "PROC ddd EXITED 6 1 4",
        "CPU 0 6 2", "CPU 1 7 2",
    ]


def test_last_cpu_only_when_the_process_can_run_there():
    spec = spec_of(cpus=3, policy="FCFS", cpu_pick="LAST", features={"affinity": affinity()})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,I1,C1,I1,C1 cpus=2
        PIN at=1 name=aaa cpus=1+2
        PIN at=3 name=aaa cpus=0+1
    """)
    # Tick 2: aaa wakes and goes back to CPU 2, the CPU it last ran on, which is in its list. Tick 4: CPU 2 is not
    # in its list any more, so it takes the lowest-numbered idle CPU it can run on, CPU 0.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 2", "1 BLOCK aaa IO", "2 WAKE aaa", "2 DISPATCH aaa 2", "3 BLOCK aaa IO",
        "4 WAKE aaa", "4 DISPATCH aaa 0", "5 EXIT aaa",
        "END 5", "PROC aaa EXITED 5 3 0", "CPU 0 1 1", "CPU 1 0 0", "CPU 2 2 2",
    ]


def test_affinity_smoke_and_witnesses():
    smoke(["affinity"], n_specs=10, n_workloads=10)
    smoke(["affinity", "hotplug", "fork", "kill", "mutex", "idle"], n_specs=10, n_workloads=10, seed=1)
    found = witnessed_changes("affinity")
    assert found.get("add", 0) >= 8
    assert all(n >= 6 for key, n in found.items() if key != "add"), found
