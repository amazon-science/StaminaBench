"""Accounting (SPAWN key `user`) on hand-checked workloads. Every expected output was derived from the texts of the
specification, tick by tick, as written in the comments."""

import random

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.changes import param_steps, telling_workload

FORK_WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C2,F,C1 user=2
    SPAWN at=0 name=bbb prio=5 prog=C3
    SPAWN at=1 name=ccc prio=5 prog=C1 user=2
"""
# FCFS, one CPU. aaa runs ticks 0 and 1, forks aaa.1 at 2 (to the tail of the ready queue, after bbb and ccc), runs
# tick 2 and exits at 3. bbb runs 3 to 5, ccc runs 6, aaa.1 runs 7. Ready times: bbb 3 (t0 to t2), ccc 5 (t1 to t5),
# aaa.1 5 (t2 to t6).
FORK_EVENTS = ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "1 ARRIVE ccc", "2 FORK aaa aaa.1", "3 EXIT aaa",
               "3 DISPATCH bbb 0", "6 EXIT bbb", "6 DISPATCH ccc 0", "7 EXIT ccc", "7 DISPATCH aaa.1 0",
               "8 EXIT aaa.1", "END 8"]


@pytest.mark.parametrize("child,empty,users", [
    # PARENT: aaa.1 belongs to user 2 with aaa and ccc: 3 processes, cpu 3 + 1 + 1, ready 0 + 5 + 5. User 0 has bbb.
    ("PARENT", "SHOW", ["USER 0 1 3 3 1", "USER 1 0 0 0 0", "USER 2 3 5 10 3", "USER 3 0 0 0 0"]),
    ("PARENT", "HIDE", ["USER 0 1 3 3 1", "USER 2 3 5 10 3"]),
    # ZERO: aaa.1 belongs to user 0 with bbb.
    ("ZERO", "HIDE", ["USER 0 2 4 8 2", "USER 2 2 4 5 2"]),
])
def test_users_of_children_and_empty_users(child, empty, users):
    spec = spec_of(cpus=1, policy="FCFS", features={"fork": {"child_queue": "TAIL", "child_prio": "SAME"},
                                                    "accounting": {"empty": empty, "child": child}})
    child_user = 2 if child == "PARENT" else 0
    assert run(spec, FORK_WORKLOAD) == FORK_EVENTS + [
        "PROC aaa EXITED 3 3 0 - 2", "PROC bbb EXITED 6 3 3 - 0", "PROC ccc EXITED 7 1 5 - 2",
        f"PROC aaa.1 EXITED 8 1 5 aaa {child_user}", "CPU 0 8 4"] + users


def test_killed_and_live_processes():
    # FCFS, horizon 6. aaa runs ticks 0 and 1 and is killed at 2; bbb runs 2 and exits at 3; ccc runs 3 to 5 and is
    # still RUNNING at the end. User 1: aaa and bbb, cpu 3, ready 0 + 2, both terminated. User 3: ccc, not terminated.
    spec = spec_of(cpus=1, policy="FCFS", features={"kill": {"blocked": "NOW"},
                                                    "accounting": {"empty": "SHOW", "child": "PARENT"}}).set(horizon=6)
    assert run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C9 user=1
        SPAWN at=0 name=bbb prio=5 prog=C1 user=1
        KILL at=2 name=aaa
        SPAWN at=3 name=ccc prio=5 prog=C9 user=3
    """) == ["0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0", "2 KILLED aaa", "2 DISPATCH bbb 0", "3 EXIT bbb",
             "3 ARRIVE ccc", "3 DISPATCH ccc 0", "END 6", "PROC aaa KILLED 2 2 0 1", "PROC bbb EXITED 3 1 2 1",
             "PROC ccc RUNNING - 3 0 3", "CPU 0 6 3",
             "USER 0 0 0 0 0", "USER 1 2 3 2 2", "USER 2 0 0 0 0", "USER 3 1 3 0 0"]


def test_accounting_smoke_and_witnesses():
    smoke(["accounting"], n_specs=8, n_workloads=8)
    smoke(["accounting", "fork", "kill", "memory", "maxprocs"], n_specs=8, n_workloads=8, seed=4)
    found = witnessed_changes("accounting")
    assert found.get("add", 0) >= 8 and found.get("The report", 0) >= 6, found
    # The change of the user of children needs fork, and forking processes of users 1 to 3.
    spec = spec_of(cpus=2, policy="RR", features={"fork": {"child_queue": "TAIL", "child_prio": "SAME"},
                                                  "accounting": {"empty": "HIDE", "child": "PARENT"}})
    rnd = random.Random(0)
    steps = [s for s in param_steps(spec, rnd) if s.summary.startswith("A child process now")]
    assert len(steps) == 1
    assert telling_workload(steps[0].patch(spec), spec, steps[0].focus, rnd) is not None
