"""The MLFQ policy on hand-checked workloads: levels with their slices, demotion at expiry, the boost, and preemption
by a process of a lower level number."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec


def mlfq(slices, boost, **core):
    return spec_of(policy="MLFQ", features={"mlfq": {"slices": slices, "boost": boost}}, **core)


def test_demotion_and_level_order():
    # Slices 1, 2, 4. a expires at 1 (level 1); b arrives at 1 at level 0 and goes first. b expires at 2 (level 1)
    # and enters behind a. a runs 2 and 3 and expires at 4 (level 2); b (level 1) runs tick 4 and ends at 5; a ends
    # at 7.
    assert run(mlfq((1, 2, 4), 20), """
        SPAWN at=0 name=a prio=5 prog=C5
        SPAWN at=1 name=b prio=5 prog=C2
    """) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 EXPIRE a", "1 ARRIVE b", "1 DISPATCH b 0", "2 EXPIRE b", "2 DISPATCH a 0",
        "4 EXPIRE a", "4 DISPATCH b 0", "5 EXIT b", "5 DISPATCH a 0", "7 EXIT a",
        "END 7", "PROC a EXITED 7 5 2", "PROC b EXITED 5 2 2", "CPU 0 7 5",
    ]


def test_boost_and_preemption():
    # Slices 2, 3, 6, boost every 6 ticks. a expires at 2 (level 1) and 5 (level 2). The boost at 6 puts it at level
    # 0 with 1 tick run of its slice, so it expires at 7 (level 1). b arrives at 9 at level 0 and preempts a. a goes
    # on at 10 with a new slice at level 1; the boost at 12 puts it at level 0 with 2 ticks run, so it expires at 12
    # and ends at 13.
    assert run(mlfq((2, 3, 6), 6), """
        SPAWN at=0 name=a prio=5 prog=C12
        SPAWN at=9 name=b prio=5 prog=C1
    """) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "2 EXPIRE a", "2 DISPATCH a 0", "5 EXPIRE a", "5 DISPATCH a 0",
        "7 EXPIRE a", "7 DISPATCH a 0", "9 ARRIVE b", "9 PREEMPT a", "9 DISPATCH b 0", "10 EXIT b",
        "10 DISPATCH a 0", "12 EXPIRE a", "12 DISPATCH a 0", "13 EXIT a",
        "END 13", "PROC a EXITED 13 12 1", "PROC b EXITED 10 1 0", "CPU 0 13 7",
    ]


def test_texts():
    text = describe_spec(mlfq((2, 3, 6), 6, keep_slice=True, preempted_to="HEAD"))
    assert "The scheduling policy is `MLFQ`" in text and "The preempted process enters the ready queue at its head" in text
    assert "`EXPIRE`" in text and "`PREEMPT`" in text


def test_mlfq_smoke():
    smoke(["mlfq"], n_specs=10, n_workloads=10)
    smoke(["mlfq", "fair", "lottery", "edf", "mutex", "fork", "kill"], n_specs=10, n_workloads=10)


def test_mlfq_changes_have_witnesses():
    found = witnessed_changes("mlfq")
    assert found.get("add", 0) >= 8 and found.get("The MLFQ boost", 0) >= 6, found
    assert sum(n for key, n in found.items() if key.startswith("The time slice of MLFQ")) >= 5, found
