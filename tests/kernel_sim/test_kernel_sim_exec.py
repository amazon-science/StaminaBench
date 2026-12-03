"""Exec (the command EXEC gives a process a new program, from its current C instruction on) on hand-checked
workloads. Every expected output was derived from the texts of the specification, tick by tick, as written in the
comments."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def exec_spec(requeue, policy="FCFS", cpus=1, **features):
    return spec_of(cpus=cpus, policy=policy, slice_=3, features={"exec": {"requeue": requeue}, **features})


RUNNING = """
    SPAWN at=0 name=aaa prio=5 prog=C5,I1,C9
    SPAWN at=0 name=bbb prio=5 prog=C2
    EXEC at=2 name=aaa prog=C2,I1,C1
    EXEC at=2 name=nnn prog=C1
"""


def test_a_running_process_stays_in_its_time_slice():
    # RR with slices of 3. aaa has run 2 ticks of C5 when the exec at 2 gives it C2,I1,C1: it stays on its CPU and
    # runs the new C2 at 2, the 3rd tick of its slice, so that it expires at 3 with 1 tick left. bbb runs at 3 and 4.
    # aaa runs its last tick of C2 at 5, blocks on I1 at 6 (until 7), runs C1 at 7 and exits at 8.
    assert run(exec_spec("STAY", policy="RR"), RUNNING) == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "2 EXEC aaa", "2 EXEC_FAILED nnn",
        "3 EXPIRE aaa", "3 DISPATCH bbb 0",
        "5 EXIT bbb", "5 DISPATCH aaa 0",
        "6 BLOCK aaa IO", "7 WAKE aaa", "7 DISPATCH aaa 0", "8 EXIT aaa",
        "END 8", "PROC aaa EXITED 8 5 2 1", "PROC bbb EXITED 5 2 3 0", "CPU 0 7 4",
    ]


def test_a_running_process_goes_to_the_tail():
    # TAIL: at 2 aaa leaves its CPU and enters the ready queue behind bbb, which is dispatched in the same tick and
    # runs at 2 and 3. aaa starts a new slice at 4, runs C2 at 4 and 5, blocks at 6, wakes at 7 and exits at 8.
    assert run(exec_spec("TAIL", policy="RR"), RUNNING) == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "2 EXEC aaa", "2 EXEC_FAILED nnn", "2 DISPATCH bbb 0",
        "4 EXIT bbb", "4 DISPATCH aaa 0",
        "6 BLOCK aaa IO", "7 WAKE aaa", "7 DISPATCH aaa 0", "8 EXIT aaa",
        "END 8", "PROC aaa EXITED 8 5 2 1", "PROC bbb EXITED 4 2 2 0", "CPU 0 7 4",
    ]


BLOCKED_AND_READY = """
    SPAWN at=0 name=aaa prio=5 prog=C1,I3,C5
    SPAWN at=0 name=bbb prio=5 prog=C2
    SPAWN at=0 name=ccc prio=5 prog=C1
    SPAWN at=0 name=ddd prio=5 prog=C1
    EXEC at=2 name=aaa prog=C1
    EXEC at=2 name=ccc prog=C2
"""


def test_blocked_and_ready_processes():
    # FCFS. aaa blocks on I3 at 1 (until 4) and bbb runs. At 2 aaa gets C1: its wait goes on, and after it aaa runs
    # the C1 of its new program, not the C5. ccc, READY, gets C2.
    # STAY: ccc keeps its place before ddd: ccc runs at 3 and 4, ddd at 5, then aaa, which woke at 4, at 6.
    assert run(exec_spec("STAY"), BLOCKED_AND_READY) == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 ARRIVE ddd", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
        "2 EXEC aaa", "2 EXEC ccc",
        "3 EXIT bbb", "3 DISPATCH ccc 0",
        "4 WAKE aaa",
        "5 EXIT ccc", "5 DISPATCH ddd 0",
        "6 EXIT ddd", "6 DISPATCH aaa 0",
        "7 EXIT aaa",
        "END 7", "PROC aaa EXITED 7 2 2 1", "PROC bbb EXITED 3 2 1 0", "PROC ccc EXITED 5 2 3 1",
        "PROC ddd EXITED 6 1 5 0", "CPU 0 7 5",
    ]
    # TAIL: ccc leaves the ready queue and enters it again behind ddd. ddd runs at 3; at 4 aaa wakes behind ccc;
    # ccc runs at 4 and 5, aaa at 6.
    assert run(exec_spec("TAIL"), BLOCKED_AND_READY) == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 ARRIVE ddd", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
        "2 EXEC aaa", "2 EXEC ccc",
        "3 EXIT bbb", "3 DISPATCH ddd 0",
        "4 EXIT ddd", "4 WAKE aaa", "4 DISPATCH ccc 0",
        "6 EXIT ccc", "6 DISPATCH aaa 0",
        "7 EXIT aaa",
        "END 7", "PROC aaa EXITED 7 2 2 1", "PROC bbb EXITED 3 2 1 0", "PROC ccc EXITED 6 2 4 1",
        "PROC ddd EXITED 4 1 3 0", "CPU 0 7 5",
    ]


def test_a_spinner_stays_a_spinner():
    # Two CPUs. aaa takes spin lock 1 at 1; bbb spins on it from 2. The exec at 3 replaces bbb's C4 with C1, and bbb
    # spins on. At 4 aaa releases the lock and bbb takes it, then runs the new C1 at 4 and exits at 5.
    spec = exec_spec("STAY", cpus=2, spinlock={"spin": 5, "count": "ROW"})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,O1,C3,Z1,C1
        SPAWN at=0 name=bbb prio=5 prog=C2,O1,C4
        EXEC at=3 name=bbb prog=C1
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 SPIN_LOCK aaa 1", "2 SPIN bbb 1", "3 EXEC bbb",
        "4 SPIN_UNLOCK aaa 1", "4 SPIN_LOCK bbb 1",
        "5 EXIT aaa", "5 EXIT bbb", "5 SPIN_UNLOCK bbb 1",
        "END 5", "PROC aaa EXITED 5 5 0 0 0", "PROC bbb EXITED 5 5 0 2 1", "CPU 0 5 1", "CPU 1 5 1",
        "SPINLOCK 1 - 0 0", "SPINLOCK 2 - 0 0",
    ]


def test_the_first_c_instruction_of_the_new_program_ends_a_vfork_wait():
    # par forks at 1 and blocks; par.1 runs 1 tick of its C3, then the exec at 2 gives it C2,I1,C1. par.1 runs the C2
    # at 2 and 3, the first C instruction of its new program: at 4 it takes I1 (until 5), and then the wakeups step
    # wakes par. par runs its C3 at 4 to 6 and exits at 7; par.1, awake at 5, runs C1 at 7 and exits at 8.
    spec = exec_spec("STAY", fork={"child_queue": "TAIL", "child_prio": "SAME"}, vfork={"until": "FIRST"})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C3
        EXEC at=2 name=par.1 prog=C2,I1,C1
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0",
        "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "2 EXEC par.1",
        "4 BLOCK par.1 IO", "4 WAKE par", "4 DISPATCH par 0",
        "5 WAKE par.1",
        "7 EXIT par", "7 DISPATCH par.1 0",
        "8 EXIT par.1",
        "END 8", "PROC par EXITED 7 4 0 - 0", "PROC par.1 EXITED 8 4 2 par 1", "CPU 0 8 4",
    ]


def test_exec_smoke():
    smoke(["exec"], n_specs=10, n_workloads=10)
    smoke(["exec", "mutex", "trylock", "rwlock", "spinlock", "condvar", "fork", "vfork", "wait", "stop", "kill",
           "sjf", "hrrn", "credit", "fair", "forkslice", "paging", "devices", "memory", "swap", "maxprocs",
           "switchcost", "signals", "respawn"], n_specs=10, n_workloads=10, seed=5)


def test_exec_changes_have_witnesses():
    found = witnessed_changes("exec")
    assert found.get("add", 0) >= 8, found
    assert found.get("An EXEC command", 0) >= 7, found
