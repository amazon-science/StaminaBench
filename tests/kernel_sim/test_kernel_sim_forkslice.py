"""The forkslice feature (a child takes a share of the ticks left of the time slice of its parent as its first time
slice) on hand-checked workloads. Every expected output was derived from the texts of the specification, tick by
tick, as written in the comments."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

FORK = {"child_queue": "TAIL", "child_prio": "SAME"}


def slice_spec(divisor=2, pays=True, policy="RR", slice_=4, fork=FORK, **kwargs):
    features = {"fork": fork, "forkslice": {"divisor": divisor, "pays": pays}}
    features.update(kwargs.pop("features", {}))
    return spec_of(cpus=1, policy=policy, slice_=slice_, features=features, **kwargs)


WORKLOAD = "SPAWN at=0 name=par prio=5 prog=C1,F,C6"  # par.1 gets C6


@pytest.mark.parametrize("divisor, pays, expected", [
    # Half, the parent pays. t1: par has run 1 tick of its slice of 4: r = 3, share ⌈3/2⌉ = 2, and par has run 3.
    # It runs t1 and expires at t2. par.1 runs its first slice of 2 ticks, t2-t3, and expires at t4. par runs t4-t7
    # (C6 left 1) and expires; par.1 runs a usual slice of 4, t8-t11, ends its C6 and exits at t12; par exits at t13.
    (2, True, ["0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "2 EXPIRE par", "2 DISPATCH par.1 0",
               "4 EXPIRE par.1", "4 DISPATCH par 0", "8 EXPIRE par", "8 DISPATCH par.1 0", "12 EXIT par.1",
               "12 DISPATCH par 0", "13 EXIT par",
               "END 13", "PROC par EXITED 13 7 6 -", "PROC par.1 EXITED 12 6 5 par", "CPU 0 13 5"]),
    # All, the parent pays. t1: share 3, par has run 4 = its whole slice, so it expires in the same completion step,
    # after the FORK, and enters the ready queue behind par.1. par.1 runs 3 ticks (t1-t3), par t4-t7 (C6 left 2),
    # par.1 t8-t10 (C6 ends), par t11-t12.
    (1, True, ["0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 EXPIRE par", "1 DISPATCH par.1 0",
               "4 EXPIRE par.1", "4 DISPATCH par 0", "8 EXPIRE par", "8 DISPATCH par.1 0", "11 EXIT par.1",
               "11 DISPATCH par 0", "13 EXIT par",
               "END 13", "PROC par EXITED 13 7 6 -", "PROC par.1 EXITED 11 6 4 par", "CPU 0 13 5"]),
    # A third, the parent does not pay. t1: share ⌈3/3⌉ = 1, par keeps its slice and runs t1-t3, expires at t4.
    # par.1 runs 1 tick (t4) and expires at t5. par ends its C6 in t5-t7 and exits at t8. par.1 (C6 left 5) runs a
    # usual slice t8-t11, expires at t12 and is dispatched again at once, as the only ready process.
    (3, False, ["0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "4 EXPIRE par", "4 DISPATCH par.1 0",
                "5 EXPIRE par.1", "5 DISPATCH par 0", "8 EXIT par", "8 DISPATCH par.1 0", "12 EXPIRE par.1",
                "12 DISPATCH par.1 0", "13 EXIT par.1",
                "END 13", "PROC par EXITED 8 7 1 -", "PROC par.1 EXITED 13 6 6 par", "CPU 0 13 5"]),
])
def test_share_and_parent(divisor, pays, expected):
    assert run(slice_spec(divisor, pays), WORKLOAD) == expected


def test_no_ticks_left_gives_no_share():
    # par runs C4 in t0-t3, a whole slice of 4, and takes F at t4: r = 0, so no share. par expires after the F. par.1
    # gets a usual slice of 4 and runs its C3 without expiring (a share of 1 would make it expire at t5).
    out = run(slice_spec(2, True), "SPAWN at=0 name=par prio=5 prog=C4,F,C3")
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "4 FORK par par.1", "4 EXPIRE par", "4 DISPATCH par.1 0",
        "7 EXIT par.1", "7 DISPATCH par 0", "10 EXIT par",
        "END 10", "PROC par EXITED 10 7 3 -", "PROC par.1 EXITED 7 3 0 par", "CPU 0 10 3",
    ]


def test_kept_first_slice_keeps_the_share():
    # PRIORITY with preemption, kept slices, preempted to the head; a larger number is more urgent. t1: share 2,
    # par has run 3 of 4, runs t1 and expires at t2. par.1 runs t2 (1 of its 2). t3: hhh (prio 9) preempts it; par.1
    # keeps its first slice and goes to the head. t4: hhh exits, par.1 goes on with that slice, whose length is still
    # the share: it runs t4 and expires at t5. Later slices are 4: par t5-t8, par.1 t9-t12, par t13.
    spec = slice_spec(2, True, policy="PRIORITY", preempt=True, keep_slice=True, preempted_to="HEAD")
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C6
        SPAWN at=3 name=hhh prio=9 prog=C1
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "2 EXPIRE par", "2 DISPATCH par.1 0",
        "3 ARRIVE hhh", "3 PREEMPT par.1", "3 DISPATCH hhh 0", "4 EXIT hhh", "4 DISPATCH par.1 0",
        "5 EXPIRE par.1", "5 DISPATCH par 0", "9 EXPIRE par", "9 DISPATCH par.1 0", "13 EXIT par.1",
        "13 DISPATCH par 0", "14 EXIT par",
        "END 14", "PROC par EXITED 14 7 7 -", "PROC par.1 EXITED 13 6 6 par", "PROC hhh EXITED 4 1 0 -",
        "CPU 0 14 7",
    ]


def test_slices_by_priority_use_the_share_as_s():
    # RR slice 3, slices extra (0, 2, −1); a larger number is more urgent; the child gets one level less. par (prio
    # 4, middle band) has slices of max(1, 3 + 2) = 5. t2: par has run 2: r = 3, share 2, par has run 4; it runs t2 and
    # expires at t3. par.1 (prio 3, least urgent band): first slice max(1, 2 − 1) = 1, so it runs t3 and expires at
    # t4. par ends its C3 in t4-t5 and exits at t6; par.1 (usual slice max(1, 3 − 1) = 2) runs t6-t7 and exits at t8.
    spec = slice_spec(2, True, slice_=3, fork={"child_queue": "TAIL", "child_prio": "LOWER"},
                      features={"slices": {"extra": (0, 2, -1)}})
    out = run(spec, "SPAWN at=0 name=par prio=4 prog=C2,F,C3")
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "2 FORK par par.1", "3 EXPIRE par", "3 DISPATCH par.1 0",
        "4 EXPIRE par.1", "4 DISPATCH par 0", "6 EXIT par", "6 DISPATCH par.1 0", "8 EXIT par.1",
        "END 8", "PROC par EXITED 6 5 1 -", "PROC par.1 EXITED 8 3 3 par", "CPU 0 8 4",
    ]


def test_mlfq_share_replaces_the_slice_of_the_level():
    # MLFQ slices 2, 4, 6. t1: par at level 0 has run 1 of 2: r = 1, share 1, par has run 2 and expires at once
    # (level 1). par.1 (level 0) runs a first slice of 1 tick, t1, and expires at t2 (level 1). Then the levels give
    # the slices: par t2-t5 (level 1, 4 ticks), par.1 t6-t9 (level 1), par t10-t11 (level 2, ends C6), par.1 t12.
    spec = slice_spec(2, True, policy="MLFQ", features={"mlfq": {"slices": (2, 4, 6), "boost": 25}})
    out = run(spec, WORKLOAD)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 EXPIRE par", "1 DISPATCH par.1 0",
        "2 EXPIRE par.1", "2 DISPATCH par 0", "6 EXPIRE par", "6 DISPATCH par.1 0", "10 EXPIRE par.1",
        "10 DISPATCH par 0", "12 EXIT par", "12 DISPATCH par.1 0", "13 EXIT par.1",
        "END 13", "PROC par EXITED 12 7 5 -", "PROC par.1 EXITED 13 6 6 par", "CPU 0 13 6",
    ]


def test_blocked_parent_gives_the_share_all_the_same():
    # vfork: par blocks after the F, but par.1 still gets the share 2: it runs t1-t2 and expires at t3, and is
    # dispatched again at once with a usual slice; it exits at t5, which wakes par.
    spec = slice_spec(2, True, features={"vfork": {"until": "TERMINATE"}})
    out = run(spec, "SPAWN at=0 name=par prio=5 prog=C1,F,C4")
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 BLOCK par VFORK", "1 DISPATCH par.1 0",
        "3 EXPIRE par.1", "3 DISPATCH par.1 0", "5 EXIT par.1", "5 WAKE par", "5 DISPATCH par 0", "9 EXIT par",
        "END 9", "PROC par EXITED 9 5 0 -", "PROC par.1 EXITED 5 4 0 par", "CPU 0 9 4",
    ]


def test_child_stopped_before_its_first_dispatch_keeps_its_share():
    # t1: share 2 for par.1, and par has run 3 of 4. STOP at t1 finds par.1 READY: it leaves the ready queue. par
    # runs t1, expires at t2 and is dispatched again (t2-t5). CONT at t3: par.1 enters the tail. t6: par expires,
    # par.1 is dispatched for the first time and starts its first time slice, of the share 2: t6-t7, expires at t8.
    # par ends its C6 at t8 and exits at t9; par.1 runs a usual slice t9-t12 and exits at t13.
    spec = slice_spec(2, True, features={"stop": {"cont_queue": "TAIL", "slice": "NEW"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C6
        STOP at=1 name=par.1
        CONT at=3 name=par.1
    """)
    assert out == [
        "0 ARRIVE par", "0 DISPATCH par 0", "1 FORK par par.1", "1 STOPPED par.1", "2 EXPIRE par",
        "2 DISPATCH par 0", "3 CONTINUED par.1", "6 EXPIRE par", "6 DISPATCH par.1 0", "8 EXPIRE par.1",
        "8 DISPATCH par 0", "9 EXIT par", "9 DISPATCH par.1 0", "13 EXIT par.1",
        "END 13", "PROC par EXITED 9 7 2 -", "PROC par.1 EXITED 13 6 4 par", "CPU 0 13 5",
    ]


def test_load_slice_counts_the_load_before_the_child():
    # RR slice 6, load slices min(6, max(1, ⌊12 / n⌋)) (CAP). t1: par has run 1 tick; the load counts par and bbb but
    # not the child: s = 6, r = 5, share 3, and par has run 4. Its check after the F counts 3 processes: length 4, so
    # par expires at once (with the child in the load, the share would be 2 and par would not expire). bbb runs C2 in
    # t1-t2. par.1 runs its first slice of min(3, 6) = 3 in t3-t5 and expires; par runs C6 in t6-t11 and exits at t12;
    # par.1 runs the rest of its C6 in t12-t14.
    spec = slice_spec(2, True, slice_=6, features={"dynslice": {"target": 12, "min": 1, "mode": "CAP"}})
    out = run(spec, """
        SPAWN at=0 name=par prio=5 prog=C1,F,C6
        SPAWN at=0 name=bbb prio=5 prog=C2
    """)
    assert out == [
        "0 ARRIVE par", "0 ARRIVE bbb", "0 DISPATCH par 0", "1 FORK par par.1", "1 EXPIRE par", "1 DISPATCH bbb 0",
        "3 EXIT bbb", "3 DISPATCH par.1 0", "6 EXPIRE par.1", "6 DISPATCH par 0", "12 EXIT par",
        "12 DISPATCH par.1 0", "15 EXIT par.1",
        "END 15", "PROC par EXITED 12 7 5 -", "PROC bbb EXITED 3 2 1 -", "PROC par.1 EXITED 15 6 8 par",
        "CPU 0 15 5",
    ]


def test_smoke_and_witnesses():
    smoke(["forkslice"], n_specs=10, n_workloads=10)
    smoke(["forkslice", "slices", "mlfq", "stop", "hotplug", "switchcost", "lottery"], n_specs=8, n_workloads=10,
          seed=2)
    found = witnessed_changes("forkslice")
    assert found.get("add", 0) >= 7
    assert found.get("The share of a new child in the time slice of its parent is", 0) >= 10
    assert found.get("A process that creates a child", 0) >= 6
