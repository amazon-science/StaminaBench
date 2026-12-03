"""The stop feature (commands STOP and CONT) on hand-checked workloads. Every expected output was derived from the
texts of the specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def stop_spec(cont_queue="TAIL", slice_="NEW", policy="FCFS", cpus=1, **extra):
    features = dict(extra)
    features["stop"] = {"cont_queue": cont_queue, "slice": slice_}
    return spec_of(cpus=cpus, policy=policy, slice_=3, features=features)


@pytest.mark.parametrize("slice_", ["KEEP", "NEW"])
def test_stop_running_and_time_slice(slice_):
    # RR, slice 3. aaa runs t0 (1 tick of its slice); STOP at t1: it leaves CPU 0, bbb runs t1-t3. CONT at t3: aaa
    # enters the ready queue. t4: bbb expires, aaa is dispatched. With KEEP, aaa goes on with its slice (1 tick run)
    # and expires at t6; with NEW, it starts a new slice and expires at t7.
    out = run(stop_spec(slice_=slice_, policy="RR"), """
        SPAWN at=0 name=aaa prio=5 prog=C5
        SPAWN at=0 name=bbb prio=5 prog=C5
        STOP at=1 name=aaa
        CONT at=3 name=aaa
    """)
    head = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 STOPPED aaa", "1 DISPATCH bbb 0",
            "3 CONTINUED aaa", "4 EXPIRE bbb", "4 DISPATCH aaa 0"]
    if slice_ == "KEEP":
        assert out == head + ["6 EXPIRE aaa", "6 DISPATCH bbb 0", "8 EXIT bbb", "8 DISPATCH aaa 0", "10 EXIT aaa",
                              "END 10", "PROC aaa EXITED 10 5 3", "PROC bbb EXITED 8 5 3", "CPU 0 10 5"]
    else:
        assert out == head + ["7 EXPIRE aaa", "7 DISPATCH bbb 0", "9 EXIT bbb", "9 DISPATCH aaa 0", "10 EXIT aaa",
                              "END 10", "PROC aaa EXITED 10 5 3", "PROC bbb EXITED 9 5 4", "CPU 0 10 5"]


@pytest.mark.parametrize("cont_queue", ["HEAD", "TAIL"])
def test_stop_ready_and_continue_at_head_or_tail(cont_queue):
    # FCFS. ccc is READY at t1 and is stopped: it leaves the ready queue (no ready time at t1). CONT at t2 puts it
    # at the head (before bbb) or the tail of the ready queue; aaa exits at t3.
    out = run(stop_spec(cont_queue=cont_queue), """
        SPAWN at=0 name=aaa prio=5 prog=C3
        SPAWN at=0 name=bbb prio=5 prog=C3
        SPAWN at=0 name=ccc prio=5 prog=C3
        STOP at=1 name=ccc
        CONT at=2 name=ccc
    """)
    head = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "1 STOPPED ccc", "2 CONTINUED ccc",
            "3 EXIT aaa"]
    if cont_queue == "HEAD":
        assert out == head + ["3 DISPATCH ccc 0", "6 EXIT ccc", "6 DISPATCH bbb 0", "9 EXIT bbb", "END 9",
                              "PROC aaa EXITED 3 3 0", "PROC bbb EXITED 9 3 6", "PROC ccc EXITED 6 3 2", "CPU 0 9 3"]
    else:
        assert out == head + ["3 DISPATCH bbb 0", "6 EXIT bbb", "6 DISPATCH ccc 0", "9 EXIT ccc", "END 9",
                              "PROC aaa EXITED 3 3 0", "PROC bbb EXITED 6 3 3", "PROC ccc EXITED 9 3 5", "CPU 0 9 3"]


def test_stopped_blocked_process_and_failures():
    # aaa blocks on I/O at t1 until t3 and is stopped at t2 (it stays BLOCKED). A second STOP of it fails. At t3 its
    # wait ends while it is stopped: no WAKE, it enters STOPPED. CONT at t4: it enters the ready queue (head). CONT
    # of bbb, which is not stopped, and STOP of an unknown name fail; at t8 bbb has terminated, so STOP and CONT
    # of it fail too.
    out = run(stop_spec(cont_queue="HEAD"), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I2,C2
        SPAWN at=0 name=bbb prio=5 prog=C6
        STOP at=2 name=aaa
        STOP at=2 name=aaa
        CONT at=4 name=aaa
        CONT at=5 name=bbb
        STOP at=5 name=zzz
        STOP at=8 name=bbb
        CONT at=8 name=bbb
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
        "2 STOPPED aaa", "2 STOP_FAILED aaa",
        "4 CONTINUED aaa",
        "5 CONT_FAILED bbb", "5 STOP_FAILED zzz",
        "7 EXIT bbb", "7 DISPATCH aaa 0",
        "8 STOP_FAILED bbb", "8 CONT_FAILED bbb",
        "9 EXIT aaa",
        "END 9", "PROC aaa EXITED 9 3 3", "PROC bbb EXITED 7 6 1", "CPU 0 9 3",
    ]


def test_continued_while_still_blocked_wakes_as_usual():
    # aaa blocks at t1 until t4; STOP at t2 and CONT at t3, both while it is blocked. At t4 it is no longer stopped,
    # so it wakes as usual.
    out = run(stop_spec(), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I3,C1
        STOP at=2 name=aaa
        CONT at=3 name=aaa
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "2 STOPPED aaa", "3 CONTINUED aaa",
                   "4 WAKE aaa", "4 DISPATCH aaa 0", "5 EXIT aaa", "END 5", "PROC aaa EXITED 5 2 0", "CPU 0 2 2"]


def test_states_in_the_report():
    # Horizon 6: aaa is stopped while running at t1 and never continued: STOPPED. bbb blocks on I/O at t2 (wait
    # until t9), is stopped at t3 and stays BLOCKED.
    spec = stop_spec(cpus=2).set(horizon=6)
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C5
        SPAWN at=0 name=bbb prio=5 prog=C2,I7,C1
        STOP at=1 name=aaa
        STOP at=3 name=bbb
    """)
    assert out == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "1 STOPPED aaa",
                   "2 BLOCK bbb IO", "3 STOPPED bbb",
                   "END 6", "PROC aaa STOPPED - 1 0", "PROC bbb BLOCKED - 2 0", "CPU 0 1 1", "CPU 1 2 1"]


def test_stopped_waiter_is_handed_the_mutex():
    # 2 CPUs. aaa takes mutex 1 at t1, bbb blocks on it at t1 and is stopped at t1 (commands come after the
    # completion step). t4: aaa unlocks; bbb takes the mutex (LOCK) and its wait ends while it is stopped: no WAKE,
    # it enters STOPPED and holds mutex 1. CONT at t5 after aaa exits: bbb is dispatched on CPU 0 and unlocks at t6.
    out = run(stop_spec(cpus=2, mutex={"handoff": "FIFO"}), """
        SPAWN at=0 name=aaa prio=5 prog=C1,L1,C3,U1,C1
        SPAWN at=0 name=bbb prio=5 prog=C1,L1,C1,U1,C1
        STOP at=1 name=bbb
        CONT at=5 name=bbb
    """)
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 LOCK aaa 1", "1 BLOCK bbb MUTEX", "1 STOPPED bbb",
        "4 UNLOCK aaa 1", "4 LOCK bbb 1",
        "5 EXIT aaa", "5 CONTINUED bbb", "5 DISPATCH bbb 0",
        "6 UNLOCK bbb 1",
        "7 EXIT bbb",
        "END 7", "PROC aaa EXITED 5 5 0", "PROC bbb EXITED 7 3 0", "CPU 0 7 2", "CPU 1 1 1",
        "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0",
    ]


@pytest.mark.parametrize("blocked", ["ON_WAKE", "NOW"])
def test_kill_of_stopped_processes(blocked):
    # aaa blocks on I/O at t1 until t4 and is stopped at t2. KILL at t3: with ON_WAKE it is pending, and at t4 the
    # kill rule comes before the stop rule, so aaa is killed (no WAKE, no STOPPED state); with NOW it is killed at
    # t3. bbb is stopped while running at t3 (state STOPPED) and the KILL at t5 kills it at once.
    out = run(stop_spec(kill={"blocked": blocked}), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I3,C1
        SPAWN at=0 name=bbb prio=5 prog=C4
        STOP at=2 name=aaa
        KILL at=3 name=aaa
        STOP at=3 name=bbb
        KILL at=5 name=bbb
    """)
    head = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 BLOCK aaa IO", "1 DISPATCH bbb 0",
            "2 STOPPED aaa"]
    if blocked == "ON_WAKE":
        middle, finish = ["3 KILL_PENDING aaa", "3 STOPPED bbb", "4 KILLED aaa"], 4
    else:
        middle, finish = ["3 KILLED aaa", "3 STOPPED bbb"], 3
    assert out == head + middle + ["5 KILLED bbb", "END 6", f"PROC aaa KILLED {finish} 1 0", "PROC bbb KILLED 5 2 1",
                                   "CPU 0 3 2"]


def test_smoke_and_witnesses():
    smoke(["stop"], n_specs=10, n_workloads=10)
    found = witnessed_changes("stop")
    assert found.get("add", 0) >= 7
    assert found.get("A continued process", 0) >= 6
