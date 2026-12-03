"""The vfork feature (an F instruction blocks its process until the child terminates or ends its first C
instruction) on hand-checked workloads. Every expected output was derived from the texts of the specification, tick
by tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

FORK = {"child_queue": "TAIL", "child_prio": "SAME"}


def vfork_spec(until, cpus=1, wake_first=True, **features):
    return spec_of(cpus=cpus, policy="FCFS", wake_first=wake_first,
                   features={"fork": FORK, "vfork": {"until": until}, **features})


@pytest.mark.parametrize("until", ["TERMINATE", "FIRST"])
def test_parent_waits_until_the_child_exits(until):
    # t1: par takes F: FORK, par.1 (C2) enters the ready queue, then par blocks with VFORK and leaves CPU 0, so
    # par.1 is dispatched. par.1 runs t1-t2 and exits at t3. With FIRST, its first C instruction is its last one, so
    # the exit ends the wait in its clean-up as well: par wakes at t3, runs t3-t4 and exits at t5.
    out = run(vfork_spec(until), "SPAWN at=0 name=par prio=5 prog=C1,F,C2")
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0",
        "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "3 EXIT par.1", "3 WAKE par", "3 DISPATCH par 0",
        "5 EXIT par",
        "END 5", "PROC par EXITED 5 3 0 -", "PROC par.1 EXITED 3 2 0 par", "CPU 0 5 3",
    ]


def test_until_terminate_and_until_first_c():
    # par.1 gets C2,I1,C1. It runs its C2 in t1-t2 and takes I1 at t3 (its wait ends at t4).
    workload = "SPAWN at=0 name=par prio=5 prog=C1,F,C2,I1,C1"
    head = ["0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
            "3 BLOCK par.1 IO"]
    # TERMINATE: par waits while par.1 is blocked. t4: par.1 wakes, runs C1 at t4 and exits at t5: par wakes, runs C2
    # in t5-t6, takes I1 at t7 (wait ends at t8), runs C1 at t8 and exits at t9.
    assert run(vfork_spec("TERMINATE"), workload) == head + [
        "4 WAKE par.1", "4 DISPATCH par.1 0",
        "5 EXIT par.1", "5 WAKE par", "5 DISPATCH par 0",
        "7 BLOCK par IO", "8 WAKE par", "8 DISPATCH par 0",
        "9 EXIT par",
        "END 9", "PROC par EXITED 9 4 0 -", "PROC par.1 EXITED 5 3 0 par", "CPU 0 7 5",
    ]
    # FIRST: par.1 ran the last tick of its first C instruction in t2, so the wait ends in the wakeups step of t3,
    # after par.1 took I1 in the completion step. par runs C2 in t3-t4 while par.1 wakes at t4 and waits in the ready
    # queue (ready time 1). t5: par blocks on I1 (until t6), par.1 runs C1 at t5 and exits at t6, par wakes at t6.
    assert run(vfork_spec("FIRST"), workload) == head + [
        "3 WAKE par", "3 DISPATCH par 0",
        "4 WAKE par.1",
        "5 BLOCK par IO", "5 DISPATCH par.1 0",
        "6 EXIT par.1", "6 WAKE par", "6 DISPATCH par 0",
        "7 EXIT par",
        "END 7", "PROC par EXITED 7 4 0 -", "PROC par.1 EXITED 6 3 1 par", "CPU 0 7 5",
    ]


def test_first_c_wakeups_come_after_the_waits_that_end_at_the_tick():
    # Two CPUs. t1: par forks on CPU 0 and blocks (VFORK) before aaa blocks on CPU 1 (I1, its wait ends at t2).
    # par.1 (C1,I2,C1) runs its first C at t1. t2: par.1 takes I2 (until t4). Wakeups of t2: first the waits that
    # end at t2 (aaa), then the parents of children that ended their first C in t1 (par), although par blocked
    # first. aaa goes to CPU 0 and par to CPU 1. t3: aaa exits, par takes I2 (until t5). t4: par.1 wakes, runs C1
    # and exits at t5, when par wakes, runs C1 and exits at t6.
    out = run(vfork_spec("FIRST", cpus=2), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,I2,C1
        SPAWN at=0 name=aaa prio=5 prog=C1,I1,C1
    """)
    assert out == [
        "0 ARRIVE par", "0 ARRIVE aaa", "0 DISPATCH par 0", "0 DISPATCH aaa 1",
        "1 FORK par par.1", "1 BLOCK par VFORK", "1 BLOCK aaa IO", "1 DISPATCH par.1 0",
        "2 BLOCK par.1 IO", "2 WAKE aaa", "2 WAKE par", "2 DISPATCH aaa 0", "2 DISPATCH par 1",
        "3 EXIT aaa", "3 BLOCK par IO",
        "4 WAKE par.1", "4 DISPATCH par.1 0",
        "5 EXIT par.1", "5 WAKE par", "5 DISPATCH par 0",
        "6 EXIT par",
        "END 6", "PROC par EXITED 6 3 0 -", "PROC aaa EXITED 3 2 0 -", "PROC par.1 EXITED 5 2 0 par",
        "CPU 0 5 5", "CPU 1 2 2",
    ]


@pytest.mark.parametrize("wake_first", [True, False])
def test_kill_of_the_child_before_or_after_the_wakeups(wake_first):
    # par.1 (C1,I3,C1) ends its first C in t1 and blocks on I3 at t2. KILL par.1 at t2, while it is blocked: it is
    # killed at once (kill NOW). When the commands step comes first, the kill ends the wait of par in its clean-up,
    # before the wakeups step; when the wakeups step comes first, par wakes there and the kill follows.
    out = run(vfork_spec("FIRST", wake_first=wake_first, kill={"blocked": "NOW"}), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,I3,C1
        KILL at=2 name=par.1
    """)
    middle = ["2 WAKE par", "2 KILLED par.1"] if wake_first else ["2 KILLED par.1", "2 WAKE par"]
    # par runs C1 at t2, blocks on I3 at t3 (until t6), runs C1 at t6 and exits at t7.
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "2 BLOCK par.1 IO"] + middle + [
        "2 DISPATCH par 0", "3 BLOCK par IO", "6 WAKE par", "6 DISPATCH par 0", "7 EXIT par",
        "END 7", "PROC par EXITED 7 3 0 -", "PROC par.1 KILLED 2 1 0 par", "CPU 0 4 4",
    ]


def test_held_child_does_not_block_the_parent():
    # Process limit 2: par and bbb are admitted at t0, so par.1 is held at t1 (HOLD). It has not entered the ready
    # queue, so par does not block: it goes on with C1 at t1 and exits at t2, which admits par.1 behind bbb. bbb runs
    # t2-t4, par.1 runs t5. par.1 was held for t1 and waited in the ready queue for t2-t4.
    out = run(vfork_spec("TERMINATE", maxprocs={"limit": 2, "pick": "FIFO"}), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1
        SPAWN at=0 name=bbb prio=5 prog=C3
    """)
    assert out == [
        "0 ARRIVE par", "0 ARRIVE bbb", "0 DISPATCH par 0",
        "1 FORK par par.1", "1 HOLD par.1",
        "2 EXIT par", "2 ADMIT par.1", "2 DISPATCH bbb 0",
        "5 EXIT bbb", "5 DISPATCH par.1 0",
        "6 EXIT par.1",
        "END 6", "PROC par EXITED 2 2 0 - 0", "PROC bbb EXITED 5 3 2 - 0", "PROC par.1 EXITED 6 1 3 par 1",
        "CPU 0 6 3",
    ]


def test_child_that_waits_for_memory_does_not_block_the_parent():
    # Memory of 6 units: par gets 0-3 at t0; par.1 needs 4 too and waits for memory at t1, so par goes on and exits
    # at t2, which frees 0-3: par.1 gets address 0 and runs t2.
    out = run(vfork_spec("FIRST", memory={"size": 6, "fit": "FIRST", "order": "STRICT"}),
              "SPAWN at=0 name=par prio=5 prog=C1,F,C1 mem=4")
    assert out == [
        "0 ARRIVE par", "0 ALLOC par 0", "0 DISPATCH par 0",
        "1 FORK par par.1", "1 MEM_WAIT par.1",
        "2 EXIT par", "2 ALLOC par.1 0", "2 DISPATCH par.1 0",
        "3 EXIT par.1",
        "END 3", "PROC par EXITED 2 2 0 - 0", "PROC par.1 EXITED 3 1 0 par 0", "CPU 0 3 2",
    ]


def test_stopped_parent_and_pending_kill():
    # STOP at t2: par is blocked, so it stays blocked and is stopped. par.1 exits at t3: the wait ends, but the
    # stopped process does not wake (no WAKE): it enters STOPPED. CONT at t6: it enters the ready queue and runs C2.
    out = run(vfork_spec("TERMINATE", stop={"cont_queue": "TAIL", "slice": "NEW"}), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C2
        STOP at=2 name=par
        CONT at=6 name=par
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "2 STOPPED par", "3 EXIT par.1", "6 CONTINUED par", "6 DISPATCH par 0", "8 EXIT par",
        "END 8", "PROC par EXITED 8 3 0 -", "PROC par.1 EXITED 3 2 0 par", "CPU 0 5 3",
    ]
    # KILL at t2 with ON_WAKE: par is blocked, so the kill is pending; when par.1 exits at t3, par is killed
    # instead of waking.
    out = run(vfork_spec("TERMINATE", kill={"blocked": "ON_WAKE"}), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C2
        KILL at=2 name=par
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "2 KILL_PENDING par", "3 EXIT par.1", "3 KILLED par",
        "END 3", "PROC par KILLED 3 1 0 -", "PROC par.1 EXITED 3 2 0 par", "CPU 0 3 2",
    ]


def test_first_c_ended_by_two_units_of_a_fast_cpu():
    # CPU 0 has speed 2. par.1 (C2,I1,C1) runs both ticks of its first C2 in the run step of t1, so it ends that
    # instruction then: it takes I1 at t2 (until t3), and par wakes in the wakeups step of t2 and runs its C2 in t2
    # alone. t3: par takes I1 (until t4), par.1 wakes and runs C1. t4: par.1 exits, par wakes and runs C1.
    out = run(vfork_spec("FIRST", speed={"speeds": [2, 1, 1, 1]}), "SPAWN at=0 name=par prio=5 prog=C1,F,C2,I1,C1")
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "2 BLOCK par.1 IO", "2 WAKE par", "2 DISPATCH par 0",
        "3 BLOCK par IO", "3 WAKE par.1", "3 DISPATCH par.1 0",
        "4 EXIT par.1", "4 WAKE par", "4 DISPATCH par 0",
        "5 EXIT par",
        "END 5", "PROC par EXITED 5 3 0 -", "PROC par.1 EXITED 4 2 0 par", "CPU 0 5 5", "SPEED 0 2 7",
    ]


def test_exec_replaces_the_first_c_of_the_child():
    # par.1 (C3,I1,C1) has run 1 tick of its first C3 when EXEC at t2 gives it C4,I1,C1 (it stays on its CPU): the
    # first C4 of the new program takes the place of the first C instruction. par.1 runs it in t2-t5 and takes I1 at
    # t6 (until t7), and par wakes at t6, not at t4, when the C3 would have ended. par runs C3 in t6-t8, takes I1 at t9
    # (until t10); par.1 runs C1 at t9 and exits at t10, when par wakes, runs C1 and exits at t11.
    out = run(vfork_spec("FIRST", exec={"requeue": "STAY"}), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C3,I1,C1
        EXEC at=2 name=par.1 prog=C4,I1,C1
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "2 EXEC par.1", "6 BLOCK par.1 IO", "6 WAKE par", "6 DISPATCH par 0", "7 WAKE par.1",
        "9 BLOCK par IO", "9 DISPATCH par.1 0", "10 EXIT par.1", "10 WAKE par", "10 DISPATCH par 0", "11 EXIT par",
        "END 11", "PROC par EXITED 11 5 0 - 0", "PROC par.1 EXITED 10 6 2 par 1", "CPU 0 11 5",
    ]


def test_smoke_and_witnesses():
    smoke(["vfork"], n_specs=10, n_workloads=10)
    smoke(["vfork", "forkslice", "orphans", "wait", "kill", "stop", "memory", "maxprocs", "cpulimit"],
          n_specs=8, n_workloads=10, seed=1)
    found = witnessed_changes("vfork")
    assert found.get("add", 0) >= 8
    assert found.get("The wait of a process at its F instruction", 0) >= 7
