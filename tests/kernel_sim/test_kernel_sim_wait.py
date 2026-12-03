"""The wait feature (instruction W) on hand-checked workloads. Every expected output was derived from the texts of the
specification, tick by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

FORK = {"child_queue": "TAIL", "child_prio": "SAME"}


def wait_spec(wait_for="ALL", scope="CHILDREN", kill=None):
    features = {"fork": FORK, "wait": {"wait_for": wait_for, "scope": scope}}
    if kill:
        features["kill"] = {"blocked": kill}
    return spec_of(cpus=1, policy="FCFS", features=features)


def test_w_without_children_goes_on():
    # t1: aaa takes W; it has no children, so the instruction does nothing and aaa goes on with C1; t2 EXIT.
    out = run(wait_spec(), "SPAWN at=0 name=aaa prio=5 prog=C1,W,C1")
    assert out == ["0 ARRIVE aaa", "0 DISPATCH aaa 0", "2 EXIT aaa", "END 2", "PROC aaa EXITED 2 2 0 -", "CPU 0 2 1"]


def test_parent_wakes_in_the_clean_up_of_the_last_child():
    # t1: par forks par.1 (program C1,W,C1), which enters the tail. t2: par takes W while par.1 is live: BLOCK.
    # par.1 runs t2, takes W at t3 without children and goes on, exits at t4: its termination ends the wait of par,
    # which wakes and is dispatched at t4, runs t4 and exits at t5.
    out = run(wait_spec(), "SPAWN at=0 name=par prio=5 prog=C1,F,C1,W,C1")
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0",
        "1 FORK par par.1",
        "2 BLOCK par WAIT", "2 DISPATCH par.1 0",
        "4 EXIT par.1", "4 WAKE par", "4 DISPATCH par 0",
        "5 EXIT par",
        "END 5", "PROC par EXITED 5 3 0 -", "PROC par.1 EXITED 4 2 1 par", "CPU 0 5 3",
    ]


PROG = "C1,F,C1,F,C1,W,C1"  # par.1 gets C1,F,C1,W,C1 and forks par.1.1 (C1,W,C1); par.2 gets C1,W,C1
COMMON = [
    "0 ARRIVE par", "0 DISPATCH par 0",
    "1 FORK par par.1",  # ready: par.1
    "2 FORK par par.2",  # ready: par.1 par.2
    "3 BLOCK par WAIT", "3 DISPATCH par.1 0",
    "4 FORK par.1 par.1.1",  # ready: par.2 par.1.1
    "5 BLOCK par.1 WAIT", "5 DISPATCH par.2 0",  # par.2 takes W at t6 without children and goes on
]


def test_all_children():
    # t7: par.2 exits, but par.1 is live, so par waits on. par.1.1 runs t7-t8 and exits at t9: par.1 wakes. par.1
    # exits at t10, the last live child of par: par wakes, runs t10, exits at t11.
    out = run(wait_spec("ALL"), f"SPAWN at=0 name=par prio=5 prog={PROG}")
    assert out == COMMON + [
        "7 EXIT par.2", "7 DISPATCH par.1.1 0",
        "9 EXIT par.1.1", "9 WAKE par.1", "9 DISPATCH par.1 0",
        "10 EXIT par.1", "10 WAKE par", "10 DISPATCH par 0",
        "11 EXIT par",
        "END 11", "PROC par EXITED 11 4 0 -", "PROC par.1 EXITED 10 3 2 par", "PROC par.2 EXITED 7 2 3 par",
        "PROC par.1.1 EXITED 9 2 3 par.1", "CPU 0 11 6",
    ]


def test_any_child():
    # t7: par.2 exits and ends the wait of par at once: par wakes and enters the tail, behind par.1.1. par.1.1 exits at
    # t9, par.1 wakes behind par; par runs t9 and exits at t10, then par.1 runs t10 and exits at t11.
    out = run(wait_spec("ANY"), f"SPAWN at=0 name=par prio=5 prog={PROG}")
    assert out == COMMON + [
        "7 EXIT par.2", "7 WAKE par", "7 DISPATCH par.1.1 0",
        "9 EXIT par.1.1", "9 WAKE par.1", "9 DISPATCH par 0",
        "10 EXIT par", "10 DISPATCH par.1 0",
        "11 EXIT par.1",
        "END 11", "PROC par EXITED 10 4 2 -", "PROC par.1 EXITED 11 3 3 par", "PROC par.2 EXITED 7 2 3 par",
        "PROC par.1.1 EXITED 9 2 3 par.1", "CPU 0 11 6",
    ]


@pytest.mark.parametrize("scope", ["CHILDREN", "DESCENDANTS"])
def test_children_or_descendants(scope):
    # KILL par.1 at t6, while it waits for par.1.1. t7: par.2 exits. With CHILDREN, no child of par is live any
    # more: par wakes behind par.1.1. With DESCENDANTS, par.1.1 is live, so par waits until par.1.1 exits at t9.
    out = run(wait_spec("ALL", scope, kill="NOW"), f"""
        SPAWN at=0 name=par prio=5 prog={PROG}
        KILL at=6 name=par.1
    """)
    if scope == "CHILDREN":
        tail = ["7 EXIT par.2", "7 WAKE par", "7 DISPATCH par.1.1 0", "9 EXIT par.1.1", "9 DISPATCH par 0"]
        ready = 2
    else:
        tail = ["7 EXIT par.2", "7 DISPATCH par.1.1 0", "9 EXIT par.1.1", "9 WAKE par", "9 DISPATCH par 0"]
        ready = 0
    assert out == COMMON + ["6 KILLED par.1"] + tail + [
        "10 EXIT par",
        "END 10", f"PROC par EXITED 10 4 {ready} -", "PROC par.1 KILLED 6 2 2 par", "PROC par.2 EXITED 7 2 3 par",
        "PROC par.1.1 EXITED 9 2 3 par.1", "CPU 0 10 5",
    ]


@pytest.mark.parametrize("wait_for", ["ALL", "ANY"])
def test_child_terminated_before_w_does_not_count(wait_for):
    # par.1 is killed at t2 from the ready queue, before par takes W at t3. par.2 is live, so par blocks, and only
    # the exit of par.2 at t5 ends the wait, for ALL and ANY alike.
    out = run(wait_spec(wait_for, kill="NOW"), f"""
        SPAWN at=0 name=par prio=5 prog={PROG}
        KILL at=2 name=par.1
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "2 FORK par par.2", "2 KILLED par.1",
        "3 BLOCK par WAIT", "3 DISPATCH par.2 0",
        "5 EXIT par.2", "5 WAKE par", "5 DISPATCH par 0",
        "6 EXIT par",
        "END 6", "PROC par EXITED 6 4 0 -", "PROC par.1 KILLED 2 0 1 par", "PROC par.2 EXITED 5 2 1 par",
        "CPU 0 6 3",
    ]


def test_pending_kill_of_a_waiting_parent():
    # par blocks on W at t2; KILL at t3 finds it BLOCKED: KILL_PENDING. par.1 exits at t4; its clean-up ends the wait
    # of par, and the first wake rule (the pending kill) kills par instead of waking it.
    out = run(wait_spec(kill="ON_WAKE"), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,W,C1
        KILL at=3 name=par
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "2 BLOCK par WAIT", "2 DISPATCH par.1 0",
        "3 KILL_PENDING par", "4 EXIT par.1", "4 KILLED par",
        "END 4", "PROC par KILLED 4 2 0 -", "PROC par.1 EXITED 4 2 1 par", "CPU 0 4 2",
    ]


def test_mutex_release_comes_before_the_parent_wakes():
    # Termination clean-up order: mutexes first, then the waiting parent. par.1 holds mutex 1 (it takes L1 at t3),
    # aaa waits for it. par.1 exits at t5: UNLOCK, LOCK and WAKE of aaa, then WAKE of par, so aaa is ahead of par.
    spec = spec_of(cpus=2, policy="FCFS", features={"mutex": {"handoff": "FIFO"}, "fork": FORK,
                                                    "wait": {"wait_for": "ALL", "scope": "CHILDREN"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,W,C1,L1,C1
        SPAWN at=0 name=aaa prio=5 prog=C4,L1,C1
    """)
    # t0: par on CPU 0, aaa on CPU 1. t1: FORK, par.1 (C1,W,C1,L1,C1) waits for a CPU. t2: par blocks, par.1 runs
    # t2; t3 W without children, goes on with C1 (t3); t4: L1 free: LOCK par.1 1, C1 (t4). aaa ends C4 at t3, takes
    # L1 at t4 after CPU 0: mutex 1 is held by par.1, so BLOCK. t5: par.1 exits.
    assert out == [
        "0 ARRIVE par", "0 ARRIVE aaa", "0 DISPATCH par 0", "0 DISPATCH aaa 1",
        "1 FORK par par.1",
        "2 BLOCK par WAIT", "2 DISPATCH par.1 0",
        "4 LOCK par.1 1", "4 BLOCK aaa MUTEX",
        "5 EXIT par.1", "5 UNLOCK par.1 1", "5 LOCK aaa 1", "5 WAKE aaa", "5 WAKE par",
        "5 DISPATCH aaa 0", "5 DISPATCH par 1",
        "6 EXIT aaa", "6 UNLOCK aaa 1", "6 LOCK par 1",
        "7 EXIT par", "7 UNLOCK par 1",
        "END 7", "PROC par EXITED 7 4 0 -", "PROC aaa EXITED 6 5 0 -", "PROC par.1 EXITED 5 3 1 par",
        "CPU 0 6 3", "CPU 1 6 2", "MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0",
    ]


def test_smoke_and_witnesses():
    smoke(["wait"], n_specs=10, n_workloads=10)
    found = witnessed_changes("wait")
    assert found.get("add", 0) >= 7
    assert found.get("A W instruction", 0) >= 10
