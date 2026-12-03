"""Priority decay on hand-checked workloads: the effective priority is lowered by ⌊d / every⌋ levels, at most `max`
levels, where the decay count d counts the ticks run since the process last blocked or was created."""

import random

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.changes import add_feature_step, apply_all, telling_workload

WORKLOAD = """
    SPAWN at=0 name=a prio=5 prog=C6
    SPAWN at=1 name=b prio=4 prog=C4
"""


def test_a_running_process_decays_until_it_is_preempted():
    # PRIORITY with preemption, a larger number more urgent, every 2, max 2. a runs from 0; after the run step of
    # tick k its count is k + 1. b (4) arrives at 1: a is 5 − ⌊1/2⌋ = 5 at 1, 4 at 2 and 3, and 5 − 2 = 3 at 4, so
    # b preempts it at 4. While a waits it keeps its count 4, so it stays 3. b decays too (4, 4, 3, 3 at ticks 4 to
    # 7), never below a, and exits at 8. a then runs its last 2 ticks.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, features={"decay": {"every": 2, "max": 2}})
    assert run(spec, WORKLOAD) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 ARRIVE b", "4 PREEMPT a", "4 DISPATCH b 0", "8 EXIT b", "8 DISPATCH a 0",
        "10 EXIT a",
        "END 10", "PROC a EXITED 10 6 4", "PROC b EXITED 8 4 3", "CPU 0 10 3",
    ]
    # With at most 1 level, a never goes below 4, b is never more urgent, and they run one after the other.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, features={"decay": {"every": 2, "max": 1}})
    assert run(spec, WORKLOAD)[:6] == ["0 ARRIVE a", "0 DISPATCH a 0", "1 ARRIVE b", "6 EXIT a", "6 DISPATCH b 0",
                                       "10 EXIT b"]


def test_the_count_goes_back_to_0_when_the_process_blocks():
    # A smaller number more urgent, every 1, max 3. a (3) runs ticks 0 and 1 (count 2, so 3 + 2 = 5 at 2) and blocks
    # at 2: its count goes back to 0. b (4) runs tick 2 (count 1, so 5). a wakes at 3 as 3 and preempts b. a runs 3
    # to 5: at 4 it is 4 and b is 5, at 5 both are 5, so a is never preempted, and it exits at 6. Without the reset,
    # a would wake as 5, as urgent as b, and would not preempt.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, urgent="LOW", features={"decay": {"every": 1, "max": 3}})
    assert run(spec, """
        SPAWN at=0 name=a prio=3 prog=C2,I1,C3
        SPAWN at=0 name=b prio=4 prog=C5
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "2 BLOCK a IO", "2 DISPATCH b 0", "3 WAKE a", "3 PREEMPT b",
        "3 DISPATCH a 0", "6 EXIT a", "6 DISPATCH b 0", "10 EXIT b",
        "END 10", "PROC a EXITED 6 5 0", "PROC b EXITED 10 5 5", "CPU 0 10 4",
    ]


def test_the_slice_length_follows_the_decay_at_the_check():
    # RR with 3 ticks; slices adds 0 for 7 to 9 and 2 for 4 to 6; every 2, max 3. a (7) runs from 0. At the check of
    # tick 1 its count is 1 (7, slice 3); from tick 2 on it is 6 or 5, with a slice of 5, so it expires at 5 instead
    # of 3. b runs 5 and 6 and exits at 7; a keeps its count 5 while it waits, so its new slice is 5 again, and it
    # runs its last 3 ticks.
    spec = spec_of(policy="RR", slice_=3, features={"decay": {"every": 2, "max": 3}, "slices": {"extra": (0, 2, 2)}})
    assert run(spec, """
        SPAWN at=0 name=a prio=7 prog=C8
        SPAWN at=0 name=b prio=7 prog=C2
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "5 EXPIRE a", "5 DISPATCH b 0", "7 EXIT b", "7 DISPATCH a 0",
        "10 EXIT a",
        "END 10", "PROC a EXITED 10 8 2", "PROC b EXITED 7 2 5", "CPU 0 10 3",
    ]


def test_the_run_step_sees_the_count_of_the_start_of_the_tick():
    # FAIR with weights 1 for 7 to 9, 3 for 4 to 6 and 5 for 1 to 3, a granularity of 3; every 1, max 1. a and b (7)
    # arrive at 0 with virtual runtime 0, and a runs first. In the run step of tick 0 a still has count 0, so it is
    # 7 and adds 1; in that of tick 1 it has count 1, is 6 and adds 3. At 1 the difference is 1 − 0 < 3; at 2 it is
    # 4 − 0 ≥ 3, so b preempts a at 2. (Had the count grown before the weight, a would have added 3 at tick 0 and b
    # would have preempted it at 1.)
    spec = spec_of(policy="FAIR", features={"fair": {"weights": (1, 3, 5), "gran": 3, "wake": "KEEP"},
                                            "decay": {"every": 1, "max": 1}})
    assert run(spec, """
        SPAWN at=0 name=a prio=7 prog=C3
        SPAWN at=0 name=b prio=7 prog=C1
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "2 PREEMPT a", "2 DISPATCH b 0", "3 EXIT b", "3 DISPATCH a 0",
        "4 EXIT a",
        "END 4", "PROC a EXITED 4 3 1", "PROC b EXITED 3 1 2", "CPU 0 4 3",
    ]


def test_decay_smoke():
    smoke(["decay"], n_specs=10, n_workloads=10)
    smoke(["decay", "interactive", "aging", "wakeboost", "inherit", "slices", "fair", "lottery", "quota", "fork"],
          n_specs=10, n_workloads=10)


def test_decay_changes_have_witnesses():
    found = witnessed_changes("decay")
    assert found.get("add", 0) >= 3 and found.get("Decay", 0) >= 3, found
    # Decay shows best under PRIORITY, where the add step and both changes have a witness in most specs.
    rnd = random.Random(0)
    hits = {"add": 0, "every": 0, "max": 0}
    for _ in range(6):
        spec = spec_of(cpus=rnd.choice((1, 2)), policy="PRIORITY", preempt=rnd.random() < 0.5)
        step = add_feature_step(spec, "decay", rnd)
        after = apply_all(spec, [step])
        hits["add"] += telling_workload(after, spec, step.focus, rnd) is not None
        for key in ("every", "max"):
            changed = after.with_param("decay", key, after.param("decay", key) + 1)
            hits[key] += telling_workload(changed, after, ("decay",), rnd) is not None
    assert min(hits.values()) >= 2, hits
