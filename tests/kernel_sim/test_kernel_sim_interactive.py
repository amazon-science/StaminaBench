"""The interactivity bonus on hand-checked workloads: +1 at every BLOCK, −1 at every EXPIRE, within −bound to bound,
raising or lowering the effective priority by as many levels, and a PROC field with the bonus at the end."""

import random

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes, with_features

from staminabench.benchmarks.kernel_sim.changes import telling_workload


def test_an_expiry_lowers_the_process_so_that_it_is_preempted():
    # PRIORITY with preemption and a slice of 2, a larger number more urgent, bound 2. b (6) runs alone and expires
    # at 2: its bonus becomes −1, so it is 5. a (6) arrives at 3, is more urgent and preempts it. a exits at 5. b
    # expires again at 7 (bonus −2) and at 9 (still −2, the bound) and exits at 10.
    spec = spec_of(policy="PRIORITY", slice_=2, preempt=True, features={"interactive": {"bound": 2, "child": "ZERO"}})
    workload = """
        SPAWN at=0 name=b prio=6 prog=C8
        SPAWN at=3 name=a prio=6 prog=C2
    """
    assert run(spec, workload) == [
        "0 ARRIVE b", "0 DISPATCH b 0", "2 EXPIRE b", "2 DISPATCH b 0", "3 ARRIVE a", "3 PREEMPT b",
        "3 DISPATCH a 0", "5 EXIT a", "5 DISPATCH b 0", "7 EXPIRE b", "7 DISPATCH b 0", "9 EXPIRE b",
        "9 DISPATCH b 0", "10 EXIT b",
        "END 10", "PROC b EXITED 10 8 2 -2", "PROC a EXITED 5 2 0 0", "CPU 0 10 6",
    ]
    spec = spec_of(policy="PRIORITY", slice_=2, preempt=True, features={"interactive": {"bound": 1, "child": "ZERO"}})
    assert run(spec, workload)[-3:-1] == ["PROC b EXITED 10 8 2 -1", "PROC a EXITED 5 2 0 0"]


def test_blocks_raise_the_process_up_to_the_bound():
    # A smaller number more urgent, slice 8, bound 3. a (5) blocks at 1, 3 and 5, and its bonus becomes 1, 2 and 3,
    # so it is 4, 3 and 2. At 4 it wakes as 3 before b (4) arrives, and is dispatched first. At 5 it blocks, b runs,
    # and at 6 a wakes as 2 and preempts b. a runs its C4 and exits at 10; b runs its last 2 ticks.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, urgent="LOW",
                   features={"interactive": {"bound": 3, "child": "ZERO"}})
    workload = """
        SPAWN at=0 name=a prio=5 prog=C1,I1,C1,I1,C1,I1,C4
        SPAWN at=4 name=b prio=4 prog=C3
    """
    assert run(spec, workload) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 BLOCK a IO", "2 WAKE a", "2 DISPATCH a 0", "3 BLOCK a IO", "4 WAKE a",
        "4 ARRIVE b", "4 DISPATCH a 0", "5 BLOCK a IO", "5 DISPATCH b 0", "6 WAKE a", "6 PREEMPT b", "6 DISPATCH a 0",
        "10 EXIT a", "10 DISPATCH b 0", "12 EXIT b",
        "END 12", "PROC a EXITED 10 7 0 3", "PROC b EXITED 12 3 5 0", "CPU 0 10 6",
    ]
    # With bound 1, a is never more urgent than 4: at 6 it does not preempt b, which runs on and exits at 8.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, urgent="LOW",
                   features={"interactive": {"bound": 1, "child": "ZERO"}})
    assert run(spec, workload)[11:14] == ["6 WAKE a", "8 EXIT b", "8 DISPATCH a 0"]


def test_a_child_starts_with_zero_or_with_the_bonus_of_its_parent():
    # Children enter the ready queue at its head. a (5) blocks at 1 (bonus 1, so 6) and wakes at 2 before b (6)
    # arrives; it is first in queue order and runs. At 3 its F creates a.1 at the head of the ready queue. When a
    # exits at 5, a.1 is first: with the bonus of its parent it is 6, as urgent as b, and it runs first; with 0 it
    # is 5 and b runs first.
    workload = """
        SPAWN at=0 name=a prio=5 prog=C1,I1,C1,F,C2
        SPAWN at=2 name=b prio=6 prog=C4
    """
    fork = {"child_prio": "SAME", "child_queue": "HEAD"}
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True,
                   features={"fork": fork, "interactive": {"bound": 2, "child": "PARENT"}})
    assert run(spec, workload) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 BLOCK a IO", "2 WAKE a", "2 ARRIVE b", "2 DISPATCH a 0", "3 FORK a a.1",
        "5 EXIT a", "5 DISPATCH a.1 0", "7 EXIT a.1", "7 DISPATCH b 0", "11 EXIT b",
        "END 11", "PROC a EXITED 5 4 0 - 1", "PROC b EXITED 11 4 5 - 0", "PROC a.1 EXITED 7 2 2 a 1", "CPU 0 10 4",
    ]
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True,
                   features={"fork": fork, "interactive": {"bound": 2, "child": "ZERO"}})
    assert run(spec, workload) == [
        "0 ARRIVE a", "0 DISPATCH a 0", "1 BLOCK a IO", "2 WAKE a", "2 ARRIVE b", "2 DISPATCH a 0", "3 FORK a a.1",
        "5 EXIT a", "5 DISPATCH b 0", "9 EXIT b", "9 DISPATCH a.1 0", "11 EXIT a.1",
        "END 11", "PROC a EXITED 5 4 0 - 1", "PROC b EXITED 9 4 3 - 0", "PROC a.1 EXITED 11 2 6 a 0", "CPU 0 10 4",
    ]


def test_a_throttled_ready_process_gets_the_bonus_too():
    # CPU quotas: group 1 has a budget of 1 per period of 4 ticks. On 1 CPU, x of group 1 runs tick 0. Right before
    # the dispatch step of tick 1, x is throttled while it runs, and then y, which is ready: both write BLOCK QUOTA
    # and get a bonus of 1. Both wake at 4, x runs tick 4 and exits at 5, and then y, ready again, is throttled a
    # second time and gets a bonus of 2. It wakes at 8, runs and exits at 9.
    spec = spec_of(policy="RR", slice_=4, features={"interactive": {"bound": 2, "child": "ZERO"},
                                                     "quota": {"period": 4, "budgets": (1, 9)}})
    out = run(spec, """
        SPAWN at=0 name=x prio=5 prog=C2 group=1
        SPAWN at=0 name=y prio=5 prog=C1 group=1
    """)
    assert out[:13] == [
        "0 ARRIVE x", "0 ARRIVE y", "0 DISPATCH x 0", "1 BLOCK x QUOTA", "1 BLOCK y QUOTA", "4 WAKE x", "4 WAKE y",
        "4 DISPATCH x 0", "5 EXIT x", "5 BLOCK y QUOTA", "8 WAKE y", "8 DISPATCH y 0", "9 EXIT y",
    ]
    assert out[14:16] == ["PROC x EXITED 5 2 0 1", "PROC y EXITED 9 1 2 2"]


def test_interactive_smoke():
    smoke(["interactive"], n_specs=10, n_workloads=10)
    smoke(["interactive", "decay", "aging", "wakeboost", "slices", "mlfq", "fork", "quota", "kill", "stop"],
          n_specs=10, n_workloads=10)


def test_interactive_changes_have_witnesses():
    found = witnessed_changes("interactive")
    assert found.get("add", 0) >= 5 and found.get("The interactivity bonus", 0) >= 3, found
    rnd = random.Random(1)
    hits = 0
    for _ in range(5):
        spec = with_features(spec_of(cpus=rnd.choice((1, 2)), policy="PRIORITY"), ["fork", "interactive"], rnd)
        child = "PARENT" if spec.param("interactive", "child") == "ZERO" else "ZERO"
        changed = spec.with_param("interactive", "child", child)
        hits += telling_workload(changed, spec, ("fork", "interactive"), rnd) is not None
    assert hits >= 2, hits
