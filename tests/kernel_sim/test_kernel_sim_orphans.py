"""The orphans feature (the live children of a terminated process are killed depth first, or get its parent) on
hand-checked workloads. Every expected output was derived from the texts of the specification, tick by tick, as
written in the comments."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

FORK = {"child_queue": "TAIL", "child_prio": "SAME"}


def orphans_spec(mode, cpus=1, **features):
    return spec_of(cpus=cpus, policy="FCFS", features={"fork": FORK, "orphans": {"mode": mode}, **features})


TREE = "SPAWN at=0 name=par prio=5 prog=C1,F,C1,F,C2"  # par.1 gets C1,F,C2, par.2 and par.1.1 get C2
TREE_HEAD = [
    # Two CPUs. t1: par forks par.1, which goes to CPU 1. t2: on CPU 0 par forks par.2, then on CPU 1 par.1 forks
    # par.1.1; both wait in the ready queue. par and par.1 run their C2 in t2-t3.
    "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 DISPATCH par.1 1",
    "2 FORK par par.2", "2 FORK par.1 par.1.1",
]


def test_kill_goes_depth_first_and_skips_the_unhandled_cpu():
    # t4: CPU 0 first: par exits. Its live children in creation order: par.1 is killed, and its clean-up kills its
    # child par.1.1, before par.2 is killed. par.1 was on CPU 1, which the completion step had not handled yet: it
    # is not handled, so par.1 does not exit although it ended its C2 in t3. Everything has terminated: END 4.
    out = run(orphans_spec("KILL", cpus=2), TREE)
    assert out == TREE_HEAD + [
        "4 EXIT par", "4 KILLED par.1", "4 KILLED par.1.1", "4 KILLED par.2",
        "END 4", "PROC par EXITED 4 4 0 -", "PROC par.1 KILLED 4 3 0 par", "PROC par.2 KILLED 4 0 2 par",
        "PROC par.1.1 KILLED 4 0 2 par.1", "CPU 0 4 1", "CPU 1 3 1",
    ]


def test_adopt_gives_the_parent_of_the_parent_or_none():
    # t4: par exits; it has no parent, so par.1 and par.2 get none. Then CPU 1: par.1 exits, and its child par.1.1
    # gets the parent of par.1, now none. par.2 and par.1.1 run t4-t5 and exit at t6. The PROC lines show the parents
    # at the end.
    out = run(orphans_spec("ADOPT", cpus=2), TREE)
    assert out == TREE_HEAD + [
        "4 EXIT par", "4 REPARENT par.1 -", "4 REPARENT par.2 -", "4 EXIT par.1", "4 REPARENT par.1.1 -",
        "4 DISPATCH par.2 0", "4 DISPATCH par.1.1 1", "6 EXIT par.2", "6 EXIT par.1.1",
        "END 6", "PROC par EXITED 4 4 0 -", "PROC par.1 EXITED 4 3 0 -", "PROC par.2 EXITED 6 2 2 -",
        "PROC par.1.1 EXITED 6 2 2 -", "CPU 0 6 2", "CPU 1 5 2",
    ]


PROG = "C1,F,C1,F,C1,W,C1"  # par.1 gets C1,F,C1,W,C1 and forks par.1.1 (C1,W,C1); par.2 gets C1,W,C1
WAIT_HEAD = [
    # As in the tests of wait: par blocks on W at t3, par.1 forks par.1.1 at t4 and blocks on W at t5. At t6 par.2
    # takes W without children and goes on, then KILL par.1 (blocked, kill NOW) kills it at once.
    "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "2 FORK par par.2", "3 BLOCK par WAIT",
    "3 DISPATCH par.1 0", "4 FORK par.1 par.1.1", "5 BLOCK par.1 WAIT", "5 DISPATCH par.2 0", "6 KILLED par.1",
]


def wait_spec(mode):
    return orphans_spec(mode, wait={"wait_for": "ALL", "scope": "CHILDREN"}, kill={"blocked": "NOW"})


def test_adopted_child_counts_for_the_wait_of_its_new_parent():
    # ADOPT: in the clean-up of par.1, the W of par is checked first: par.2 is live, so par waits on. Then, in the
    # last step, par.1.1 gets par as its parent. At t7 par.2 exits, but par.1.1 is now a live child of par, so par
    # waits on. par.1.1 runs t7-t8 and exits at t9, which ends the wait of par.
    out = run(wait_spec("ADOPT"), f"""
        SPAWN at=0 name=par prio=5 prog={PROG}
        KILL at=6 name=par.1
    """)
    assert out == WAIT_HEAD + [
        "6 REPARENT par.1.1 par", "7 EXIT par.2", "7 DISPATCH par.1.1 0", "9 EXIT par.1.1", "9 WAKE par",
        "9 DISPATCH par 0", "10 EXIT par",
        "END 10", "PROC par EXITED 10 4 0 -", "PROC par.1 KILLED 6 2 2 par", "PROC par.2 EXITED 7 2 3 par",
        "PROC par.1.1 EXITED 9 2 3 par", "CPU 0 10 5",
    ]


def test_wait_ends_before_the_adoption():
    # KILL par.2 at t4 (ready): par still waits for par.1. t5: par.1 blocks on W for par.1.1, which runs. KILL par.1
    # at t6: in its clean-up, the W of par is checked before the adoption: par has no live child then, so it wakes.
    # Then par.1.1 gets par as its parent. par waits in the ready queue at t6 while par.1.1 runs; par.1.1 exits at t7
    # (par is not blocked, so nothing wakes), and par runs the C1 after its W at t7 and exits at t8.
    out = run(wait_spec("ADOPT"), f"""
        SPAWN at=0 name=par prio=5 prog={PROG}
        KILL at=4 name=par.2
        KILL at=6 name=par.1
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "2 FORK par par.2", "3 BLOCK par WAIT",
        "3 DISPATCH par.1 0", "4 FORK par.1 par.1.1", "4 KILLED par.2", "5 BLOCK par.1 WAIT", "5 DISPATCH par.1.1 0",
        "6 KILLED par.1", "6 WAKE par", "6 REPARENT par.1.1 par", "7 EXIT par.1.1", "7 DISPATCH par 0", "8 EXIT par",
        "END 8", "PROC par EXITED 8 4 1 -", "PROC par.1 KILLED 6 2 2 par", "PROC par.2 KILLED 4 0 2 par",
        "PROC par.1.1 EXITED 7 2 1 par", "CPU 0 8 4",
    ]


def test_killed_grandchild_does_not_keep_the_wait():
    # KILL: the clean-up of par.1 kills par.1.1 (ready since t4). At t7 par.2, the last live child of par, exits:
    # par wakes, runs t7 and exits at t8.
    out = run(wait_spec("KILL"), f"""
        SPAWN at=0 name=par prio=5 prog={PROG}
        KILL at=6 name=par.1
    """)
    assert out == WAIT_HEAD + [
        "6 KILLED par.1.1", "7 EXIT par.2", "7 WAKE par", "7 DISPATCH par 0", "8 EXIT par",
        "END 8", "PROC par EXITED 8 4 0 -", "PROC par.1 KILLED 6 2 2 par", "PROC par.2 EXITED 7 2 3 par",
        "PROC par.1.1 KILLED 6 0 2 par.1", "CPU 0 8 4",
    ]


def test_parent_frees_its_memory_before_its_children():
    # Memory of 10 units, first fit, strict order. par gets 0-3, par.1 gets 4-7 at t2; www needs 6 and waits at t3.
    # KILL par at t4: the clean-up of par frees 0-3 first, but the holes 0-3 and 8-9 are too small for www. Then, in
    # the last step, par.1 is killed: its clean-up frees 4-7, the hole 0-9 is large enough, and www gets address 0.
    out = run(orphans_spec("KILL", kill={"blocked": "NOW"},
                           memory={"size": 10, "fit": "FIRST", "order": "STRICT"}), """
        SPAWN at=0 name=par prio=5 prog=C2,F,C5 mem=4
        SPAWN at=3 name=www prio=5 prog=C1 mem=6
        KILL at=4 name=par
    """)
    assert out == [
        "0 ARRIVE par", "0 ALLOC par 0", "0 DISPATCH par 0", "2 FORK par par.1", "2 ALLOC par.1 4",
        "3 ARRIVE www", "3 MEM_WAIT www", "4 KILLED par", "4 KILLED par.1", "4 ALLOC www 0", "4 DISPATCH www 0",
        "5 EXIT www",
        "END 5", "PROC par KILLED 4 4 0 - 0", "PROC par.1 KILLED 4 0 2 par 4", "PROC www EXITED 5 1 0 - 0",
        "CPU 0 5 2",
    ]


def test_child_with_a_pending_kill_is_killed_at_once():
    # kill ON_WAKE: par.1 blocks on I5 at t3 (until t8), and KILL at t4 makes its kill pending. par wakes from I5 at
    # t7 and exits at t8 in the completion step, before the wakeups: par.1 is killed at once in that clean-up.
    out = run(orphans_spec("KILL", kill={"blocked": "ON_WAKE"}), """
        SPAWN at=0 name=par prio=5 prog=C1,F,C1,I5,C1
        KILL at=4 name=par.1
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "2 BLOCK par IO", "2 DISPATCH par.1 0",
        "3 BLOCK par.1 IO", "4 KILL_PENDING par.1", "7 WAKE par", "7 DISPATCH par 0", "8 EXIT par", "8 KILLED par.1",
        "END 8", "PROC par EXITED 8 3 0 -", "PROC par.1 KILLED 8 1 1 par", "CPU 0 4 3",
    ]


def test_killed_vfork_parent():
    # vfork: par blocks after its F. KILL par at t2 kills it at once in its wait. KILL: the clean-up kills par.1,
    # which runs on CPU 0; nothing is left, END 3. ADOPT: par.1 gets no parent and runs its C3 to the end.
    workload = """
        SPAWN at=0 name=par prio=5 prog=C1,F,C3
        KILL at=2 name=par
    """
    head = ["0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
            "2 KILLED par"]
    features = {"vfork": {"until": "TERMINATE"}, "kill": {"blocked": "NOW"}}
    assert run(orphans_spec("KILL", **features), workload) == head + [
        "2 KILLED par.1", "END 3", "PROC par KILLED 2 1 0 -", "PROC par.1 KILLED 2 1 0 par", "CPU 0 2 2"]
    assert run(orphans_spec("ADOPT", **features), workload) == head + [
        "2 REPARENT par.1 -", "4 EXIT par.1", "END 4", "PROC par KILLED 2 1 0 -", "PROC par.1 EXITED 4 3 0 -",
        "CPU 0 4 2"]


def test_cascade_at_the_start_of_the_tick():
    # CPU time limit 3, checked before the completion step. par.1 (C2) runs on CPU 1 in t1-t2. par reaches its limit
    # in t2 and is killed at the start of t3, before it takes its next instruction. KILL: the clean-up kills par.1,
    # which ended its C2 in t2; the completion step does not handle CPU 1, so par.1 does not exit. ADOPT: par.1 loses
    # its parent and exits in the completion step.
    workload = "SPAWN at=0 name=par prio=5 prog=C1,F,C2"
    head = ["0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 DISPATCH par.1 1", "3 LIMIT par",
            "3 KILLED par"]
    features = {"cpulimit": {"limit": 3, "check": "BEFORE"}}
    assert run(orphans_spec("KILL", cpus=2, **features), workload) == head + [
        "3 KILLED par.1", "END 3", "PROC par KILLED 3 3 0 -", "PROC par.1 KILLED 3 2 0 par", "CPU 0 3 1",
        "CPU 1 2 1"]
    assert run(orphans_spec("ADOPT", cpus=2, **features), workload) == head + [
        "3 REPARENT par.1 -", "3 EXIT par.1", "END 3", "PROC par KILLED 3 3 0 -", "PROC par.1 EXITED 3 2 0 -",
        "CPU 0 3 1", "CPU 1 2 1"]


def test_smoke_and_witnesses():
    smoke(["orphans"], n_specs=10, n_workloads=10)
    smoke(["orphans", "vfork", "wait", "kill", "cpulimit", "deadlock", "memory", "maxprocs", "stats", "stop"],
          n_specs=8, n_workloads=10, seed=3)
    found = witnessed_changes("orphans")
    assert found.get("add", 0) >= 8
    assert found.get("The live children of a process that terminates", 0) + found.get(
        "The live children of a process that terminates are", 0) >= 8
