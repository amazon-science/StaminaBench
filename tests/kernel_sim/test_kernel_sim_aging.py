"""Aging on hand-checked workloads: the age grows in the ready queue, goes back to 0 at dispatch, and raises the
effective priority by ⌊age / period⌋ levels, at most `cap` levels."""

import random

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.changes import add_feature_step, apply_all, telling_workload

WORKLOAD = """
    SPAWN at=0 name=a prio=5 prog=C6
    SPAWN at=0 name=b prio=3 prog=C2
    SPAWN at=1 name=c prio=4 prog=C2
"""


def test_age_and_cap_decide_the_order():
    # a (5) runs from 0 to 6. At tick 6, b has waited the run steps 0 to 5 (age 6) and c the run steps 1 to 5 (age
    # 5). Period 2, cap 3: b is 3 + min(3, 3) = 6 and c is 4 + min(3, 2) = 6, equal, so b goes first by queue order.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=False, features={"aging": {"period": 2, "cap": 3}})
    assert run(spec, WORKLOAD) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "1 ARRIVE c", "6 EXIT a", "6 DISPATCH b 0", "8 EXIT b",
        "8 DISPATCH c 0", "10 EXIT c",
        "END 10", "PROC a EXITED 6 6 0", "PROC b EXITED 8 2 6", "PROC c EXITED 10 2 7", "CPU 0 10 3",
    ]
    # Cap 2: b is 3 + 2 = 5 and c is 4 + 2 = 6, so c goes first.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=False, features={"aging": {"period": 2, "cap": 2}})
    assert run(spec, WORKLOAD)[5:9] == ["6 DISPATCH c 0", "8 EXIT c", "8 DISPATCH b 0", "10 EXIT b"]


def test_aging_preempts_and_the_running_process_does_not_age():
    # Period 1, cap 4. At tick t, b has age t and is 3 + min(4, t); a runs with age 0 and stays 6. At tick 3, b is
    # 6, not more urgent; at tick 4 it is 7 and preempts a. a waits tick 4 and runs again from tick 5.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, features={"aging": {"period": 1, "cap": 4}})
    assert run(spec, """
        SPAWN at=0 name=a prio=6 prog=C10
        SPAWN at=0 name=b prio=3 prog=C1
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "4 PREEMPT a", "4 DISPATCH b 0", "5 EXIT b", "5 DISPATCH a 0",
        "11 EXIT a", "END 11", "PROC a EXITED 11 10 1", "PROC b EXITED 5 1 4", "CPU 0 11 3",
    ]


def test_aging_with_smaller_numbers_more_urgent():
    # Smaller is more urgent; period 2, cap 4. a (3) expires at tick 6 and enters the ready queue behind b with
    # age 0. b has age 6: max(1, 6 − 3) = 3, as urgent as a, and first in queue order.
    spec = spec_of(policy="PRIORITY", slice_=6, preempt=True, urgent="LOW", features={"aging": {"period": 2, "cap": 4}})
    assert run(spec, """
        SPAWN at=0 name=a prio=3 prog=C12
        SPAWN at=0 name=b prio=6 prog=C1
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "6 EXPIRE a", "6 DISPATCH b 0", "7 EXIT b", "7 DISPATCH a 0",
        "13 EXIT a", "END 13", "PROC a EXITED 13 12 1", "PROC b EXITED 7 1 6", "CPU 0 13 3",
    ]


def test_aging_smoke():
    smoke(["aging"], n_specs=10, n_workloads=10)
    smoke(["aging", "mutex", "fork", "kill"], n_specs=10, n_workloads=10)


def test_aging_changes_have_witnesses():
    found = witnessed_changes("aging")
    assert found.get("add", 0) >= 1 and found.get("Aging", 0) >= 1, found
    # Aging shows under PRIORITY, where the add step and both changes have a witness in most specs.
    rnd = random.Random(0)
    hits = {"add": 0, "period": 0, "cap": 0}
    for _ in range(6):
        spec = spec_of(cpus=rnd.choice((1, 2)), policy="PRIORITY", preempt=rnd.random() < 0.5)
        step = add_feature_step(spec, "aging", rnd)
        after = apply_all(spec, [step])
        hits["add"] += telling_workload(after, spec, step.focus, rnd) is not None
        for key in ("period", "cap"):
            changed = after.with_param("aging", key, after.param("aging", key) + 1)
            hits[key] += telling_workload(changed, after, ("aging",), rnd) is not None
    assert min(hits.values()) >= 4, hits
