"""The process table (command PS) on hand-checked workloads. Every expected output was derived from the texts of the
specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

RR_WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C4
    SPAWN at=0 name=bbb prio=3 prog=C1,I3,C2
    PS at=2
    SPAWN at=2 name=ccc prio=7 prog=C1
    PS at=5
"""
# RR, slice 3, one CPU. aaa runs ticks 0 to 2 and expires at 3 with 1 tick left; bbb runs tick 3 and blocks at 4
# until 7; ccc runs tick 4 and exits at 5; aaa runs tick 5 and exits at 6; bbb wakes at 7, runs 7 and 8, exits at 9.
RR_TAIL = ["6 EXIT aaa", "7 WAKE bbb", "7 DISPATCH bbb 0", "9 EXIT bbb", "END 9", "PROC aaa EXITED 6 4 2",
           "PROC bbb EXITED 9 3 3", "PROC ccc EXITED 5 1 2", "CPU 0 8 5"]


def test_table_in_the_commands_step():
    # t2: the PS comes before the SPAWN of ccc in the file, so ccc is not in it. aaa has run 2 ticks of its slice.
    # t5: aaa expired at 3 and is READY: it starts a new time slice at its next dispatch, so ran is 0. bbb is
    # BLOCKED, ccc has exited and has no line.
    spec = spec_of(cpus=1, policy="RR", slice_=3, features={"ps": {"order": "CREATION", "when": "COMMAND"}})
    assert run(spec, RR_WORKLOAD) == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "2 PS aaa RUNNING 5 5 2 3", "2 PS bbb READY 3 3 0 3", "2 ARRIVE ccc",
        "3 EXPIRE aaa", "3 DISPATCH bbb 0", "4 BLOCK bbb IO", "4 DISPATCH ccc 0",
        "5 EXIT ccc", "5 PS aaa READY 5 5 0 3", "5 PS bbb BLOCKED 3 3 0 3", "5 DISPATCH aaa 0"] + RR_TAIL


def test_table_after_the_dispatch_step():
    # t2: written after the dispatch step, so ccc is in it. t5: aaa was just dispatched and has a new time slice.
    spec = spec_of(cpus=1, policy="RR", slice_=3, features={"ps": {"order": "CREATION", "when": "DISPATCH"}})
    assert run(spec, RR_WORKLOAD) == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "2 ARRIVE ccc", "2 PS aaa RUNNING 5 5 2 3", "2 PS bbb READY 3 3 0 3", "2 PS ccc READY 7 7 0 3",
        "3 EXPIRE aaa", "3 DISPATCH bbb 0", "4 BLOCK bbb IO", "4 DISPATCH ccc 0",
        "5 EXIT ccc", "5 DISPATCH aaa 0", "5 PS aaa RUNNING 5 5 0 3", "5 PS bbb BLOCKED 3 3 0 3"] + RR_TAIL


@pytest.mark.parametrize("order,first,second", [("URGENCY", "aaa", "bbb"), ("CREATION", "bbb", "aaa")])
def test_aging_slices_and_urgency_order(order, first, second):
    # PRIORITY without preemption, a smaller number is more urgent, slice 2; slices by band: +0 for 1 to 3, +1 for
    # 4 to 6 and −1 for 7 to 9; aging raises by ⌊age / 2⌋ levels, at most 3.
    # aaa (5) runs ticks 0 to 2 with a slice of 2 + 1 = 3 and expires at 3, when its age goes back to 0. bbb has
    # waited 3 ticks: age 3, effective 8 raised by 1 = 7, slice 2 − 1 = 1. aaa (5) is more urgent and is dispatched
    # again at 3. At t5, aaa has run ticks 3 and 4 of its new slice; bbb has age 5: raised by 2, effective 6, whose
    # band gives a slice of 3. aaa exits at 6; bbb runs ticks 6 and 7 and exits at 8.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=2, preempt=False, urgent="LOW",
                   features={"aging": {"period": 2, "cap": 3}, "slices": {"extra": (0, 1, -1)},
                             "ps": {"order": order, "when": "COMMAND"}})
    out = run(spec, """
        SPAWN at=0 name=bbb prio=8 prog=C2
        SPAWN at=0 name=aaa prio=5 prog=C6
        PS at=3
        PS at=5
    """)
    rows3 = {"aaa": "3 PS aaa READY 5 5 0 3", "bbb": "3 PS bbb READY 8 7 0 1"}
    rows5 = {"aaa": "5 PS aaa RUNNING 5 5 2 3", "bbb": "5 PS bbb READY 8 6 0 3"}
    assert out == [
        "0 ARRIVE bbb", "0 ARRIVE aaa", "0 DISPATCH aaa 0", "3 EXPIRE aaa", rows3[first], rows3[second],
        "3 DISPATCH aaa 0", rows5[first], rows5[second], "6 EXIT aaa", "6 DISPATCH bbb 0", "8 EXIT bbb", "END 8",
        "PROC bbb EXITED 8 2 6", "PROC aaa EXITED 6 6 0", "CPU 0 8 3"]


def test_inheritance_wake_boost_and_slices_by_priority():
    # PRIORITY without preemption, a larger number is more urgent, slice 3; slices by band: +2 for 7 to 9, 0 for 4 to
    # 6, −1 for 1 to 3; inheritance of the most urgent priority, direct; a wake boost of 2 levels for 2 ticks.
    # low takes mutex 1 at 1 and expires at 2 (effective 2, slice 2). top runs tick 2 and blocks on mutex 1 at 3.
    # t3: low inherits 8 from top, so its slice is 5; top is BLOCKED with effective 8. Both have effective 8, so
    # the urgency order keeps creation order. low runs ticks 3 to 5 and releases mutex 1 at 6: top takes it and
    # wakes with a boost (8 raised by 2 = 9), and low, back to effective 2 and a slice of 2 with 3 ticks run,
    # expires. t6: top READY 8 9 with slice 5, low READY 2 2 with slice 2.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=3, preempt=False, urgent="HIGH",
                   features={"mutex": {"handoff": "FIFO"}, "inherit": {"reach": "DIRECT", "mode": "MOST"},
                             "wakeboost": {"levels": 2, "ticks": 2}, "slices": {"extra": (2, 0, -1)},
                             "ps": {"order": "URGENCY", "when": "COMMAND"}})
    out = run(spec, """
        SPAWN at=0 name=low prio=2 prog=C1,L1,C4,U1,C1
        SPAWN at=1 name=top prio=8 prog=C1,L1,C1
        PS at=3
        PS at=6
    """)
    assert out == [
        "0 ARRIVE low", "0 DISPATCH low 0", "1 LOCK low 1", "1 ARRIVE top", "2 EXPIRE low", "2 DISPATCH top 0",
        "3 BLOCK top MUTEX", "3 PS low READY 2 8 0 5", "3 PS top BLOCKED 8 8 0 5", "3 DISPATCH low 0",
        "6 UNLOCK low 1", "6 LOCK top 1", "6 WAKE top", "6 EXPIRE low", "6 PS top READY 8 9 0 5",
        "6 PS low READY 2 2 0 2", "6 DISPATCH top 0", "7 EXIT top", "7 UNLOCK top 1", "7 DISPATCH low 0",
        "8 EXIT low", "END 8", "PROC low EXITED 8 6 2", "PROC top EXITED 7 2 1", "CPU 0 8 5",
        "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]


@pytest.mark.parametrize("slice_,ran", [("KEEP", 2), ("NEW", 0)])
def test_stopped_blocked_and_held_processes(slice_, ran):
    # RR, slice 3; a process limit of 2. ccc is held at 0. aaa runs ticks 0 and 1 and is stopped while RUNNING at 2:
    # with KEEP it keeps its slice with 2 ticks run, with NEW it starts a new one. bbb runs tick 2 and blocks at 3,
    # then is stopped and stays BLOCKED.
    spec = spec_of(cpus=1, policy="RR", slice_=3,
                   features={"stop": {"cont_queue": "TAIL", "slice": slice_}, "maxprocs": {"limit": 2, "pick": "FIFO"},
                             "ps": {"order": "CREATION", "when": "COMMAND"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C5
        SPAWN at=0 name=bbb prio=5 prog=C1,I4,C1
        SPAWN at=0 name=ccc prio=5 prog=C1
        STOP at=2 name=aaa
        PS at=2
        STOP at=3 name=bbb
        PS at=3
        CONT at=6 name=aaa
        CONT at=6 name=bbb
    """)
    assert out[:15] == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 HOLD ccc", "0 DISPATCH aaa 0", "2 STOPPED aaa",
        f"2 PS aaa STOPPED 5 5 {ran} 3", "2 PS bbb READY 5 5 0 3", "2 PS ccc HELD 5 5 0 3", "2 DISPATCH bbb 0",
        "3 BLOCK bbb IO", "3 STOPPED bbb", f"3 PS aaa STOPPED 5 5 {ran} 3", "3 PS bbb BLOCKED 5 5 0 3",
        "3 PS ccc HELD 5 5 0 3"]
    if slice_ == "KEEP":
        # aaa is continued at 6 and goes on with its slice: it expires at 7 after one more tick. bbb wakes at 7, as
        # it is no longer stopped. aaa exits at 9 and ccc is admitted.
        assert out[15:] == [
            "6 CONTINUED aaa", "6 CONTINUED bbb", "6 DISPATCH aaa 0", "7 EXPIRE aaa", "7 WAKE bbb",
            "7 DISPATCH aaa 0", "9 EXIT aaa", "9 ADMIT ccc", "9 DISPATCH bbb 0", "10 EXIT bbb", "10 DISPATCH ccc 0",
            "11 EXIT ccc", "END 11", "PROC aaa EXITED 9 5 0 0", "PROC bbb EXITED 10 2 4 0",
            "PROC ccc EXITED 11 1 1 9", "CPU 0 8 6"]


@pytest.mark.parametrize("keep,ran", [(True, 2), (False, 0)])
def test_preempted_process_and_a_process_that_waits_for_memory(keep, ran):
    # PRIORITY with preemption, a larger number is more urgent, slice 4; a memory of 12 units. bbb waits for memory.
    # ccc (7) preempts aaa (3) at 2, after aaa ran ticks 0 and 1. t3: aaa is READY, with its kept slice when
    # preempted processes keep it; ccc has run tick 2.
    spec = spec_of(cpus=1, policy="PRIORITY", slice_=4, preempt=True, urgent="HIGH", keep_slice=keep,
                   features={"memory": {"size": 12, "fit": "FIRST", "order": "STRICT"},
                             "ps": {"order": "CREATION", "when": "COMMAND"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=3 prog=C6 mem=8
        SPAWN at=0 name=bbb prio=4 prog=C1 mem=8
        SPAWN at=2 name=ccc prio=7 prog=C2
        PS at=3
    """)
    assert out[:11] == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 MEM_WAIT bbb", "0 DISPATCH aaa 0", "2 ARRIVE ccc",
        "2 PREEMPT aaa", "2 DISPATCH ccc 0", f"3 PS aaa READY 3 3 {ran} 4", "3 PS bbb MEMWAIT 4 4 0 4",
        "3 PS ccc RUNNING 7 7 1 4"]
    if keep:
        # aaa goes on at 4 with 2 ticks run, expires at 6 and exits at 8; then bbb gets its block.
        assert out[11:] == [
            "4 EXIT ccc", "4 DISPATCH aaa 0", "6 EXPIRE aaa", "6 DISPATCH aaa 0", "8 EXIT aaa", "8 ALLOC bbb 0",
            "8 DISPATCH bbb 0", "9 EXIT bbb", "END 9", "PROC aaa EXITED 8 6 2 0", "PROC bbb EXITED 9 1 0 0",
            "PROC ccc EXITED 4 2 0 -", "CPU 0 9 5"]


def test_no_time_slices_an_empty_table_and_snapshots_first():
    # FCFS has no time slices: ran and slice are `-`. Both the snapshot and the table of t1 are written after the
    # dispatch step, the snapshot first, although the PS command comes first in the file. At t4 no process is left.
    spec = spec_of(cpus=1, policy="FCFS", features={"snapshot": {"order": "QUEUE", "when": "DISPATCH"},
                                                    "ps": {"order": "CREATION", "when": "DISPATCH"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C2
        PS at=1
        SNAPSHOT at=1
        PS at=4
    """)
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "1 SNAP_READY -", "1 SNAP_CPU 0 aaa",
                   "1 PS aaa RUNNING 5 5 - -", "2 EXIT aaa", "4 PS -", "END 5", "PROC aaa EXITED 2 2 0", "CPU 0 2 1"]


def test_ps_smoke_and_witnesses():
    smoke(["ps"], n_specs=8, n_workloads=8)
    smoke(["ps", "stop", "slices", "mlfq", "memory", "maxprocs", "inherit", "aging"], n_specs=8, n_workloads=8,
          seed=3)
    found = witnessed_changes("ps")
    assert found.get("add", 0) >= 8, found
    assert found.get("The process table", 0) >= 6 and found.get("The process table of a PS command is", 0) >= 6, found
