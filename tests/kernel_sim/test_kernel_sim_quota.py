"""CPU quotas on hand-checked workloads: throttling of running and ready processes, periods, children."""

import random

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def test_running_process_throttled_until_next_period():
    spec = spec_of(cpus=1, policy="FCFS", features={"quota": {"period": 6, "budgets": (2, 4)}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C5 group=1
        SPAWN at=0 name=bbb prio=5 prog=C3
    """)
    # aaa runs ticks 0 and 1, so group 1 has used up its budget of 2 at tick 2: aaa blocks until 6, the next multiple
    # of 6. bbb, in no group, runs meanwhile. At 6 the use is 0 again; aaa runs 6 and 7 and is throttled at 8 until
    # 12, with 1 tick of its C5 left.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 DISPATCH aaa 0",
        "2 BLOCK aaa QUOTA", "2 DISPATCH bbb 0",
        "5 EXIT bbb",
        "6 WAKE aaa", "6 DISPATCH aaa 0",
        "8 BLOCK aaa QUOTA",
        "12 WAKE aaa", "12 DISPATCH aaa 0",
        "13 EXIT aaa",
        "END 13", "PROC aaa EXITED 13 5 0", "PROC bbb EXITED 5 3 2", "CPU 0 8 4", "GROUP 1 5 2", "GROUP 2 0 0",
    ]


def test_ready_processes_throttled_in_queue_order():
    spec = spec_of(cpus=2, policy="RR", slice_=2, wake_first=False,
                   features={"quota": {"period": 8, "budgets": (3, 5)}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C4 group=1
        SPAWN at=0 name=bbb prio=5 prog=C4 group=1
        SPAWN at=0 name=ccc prio=5 prog=C2 group=1
        SPAWN at=1 name=ddd prio=5 prog=C3 group=2
    """)
    # aaa and bbb run ticks 0 and 1 on two CPUs: group 1 has used 4 of 3 at tick 2. They expire at 2 and enter the
    # ready queue behind ccc and ddd; then, right before the dispatch step, the ready processes of group 1 are
    # throttled in queue order: ccc, aaa, bbb. At 8 they wake in that order, the order in which they blocked. aaa and
    # ccc run 8 and 9 (use 4 again), so bbb, still ready, is throttled at 10 until 16.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 DISPATCH aaa 0", "0 DISPATCH bbb 1",
        "1 ARRIVE ddd",
        "2 EXPIRE aaa", "2 EXPIRE bbb", "2 BLOCK ccc QUOTA", "2 BLOCK aaa QUOTA", "2 BLOCK bbb QUOTA",
        "2 DISPATCH ddd 0",
        "4 EXPIRE ddd", "4 DISPATCH ddd 0",
        "5 EXIT ddd",
        "8 WAKE ccc", "8 WAKE aaa", "8 WAKE bbb", "8 DISPATCH ccc 0", "8 DISPATCH aaa 1",
        "10 EXIT ccc", "10 EXIT aaa", "10 BLOCK bbb QUOTA",
        "16 WAKE bbb", "16 DISPATCH bbb 0",
        "18 EXIT bbb",
        "END 18", "PROC aaa EXITED 10 4 0", "PROC bbb EXITED 18 4 2", "PROC ccc EXITED 10 2 2",
        "PROC ddd EXITED 5 3 1", "CPU 0 9 5", "CPU 1 4 2", "GROUP 1 10 4", "GROUP 2 3 0",
    ]


def test_child_in_parent_group():
    spec = spec_of(cpus=1, policy="FCFS", features={"fork": {"child_queue": "TAIL", "child_prio": "SAME"},
                                                    "quota": {"period": 4, "budgets": (1, 3)}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,F,C1 group=1
    """)
    # The child aaa.1 is in group 1. At 1 the group has used its budget of 1: the running aaa is throttled first,
    # then the ready aaa.1. At 4 aaa runs, so at 5 aaa.1, still ready, is throttled again until 8.
    assert out == [
        "0 ARRIVE aaa", "0 DISPATCH aaa 0",
        "1 FORK aaa aaa.1", "1 BLOCK aaa QUOTA", "1 BLOCK aaa.1 QUOTA",
        "4 WAKE aaa", "4 WAKE aaa.1", "4 DISPATCH aaa 0",
        "5 EXIT aaa", "5 BLOCK aaa.1 QUOTA",
        "8 WAKE aaa.1", "8 DISPATCH aaa.1 0",
        "9 EXIT aaa.1",
        "END 9", "PROC aaa EXITED 5 2 0 -", "PROC aaa.1 EXITED 9 1 1 aaa", "CPU 0 3 3",
        "GROUP 1 3 3", "GROUP 2 0 0",
    ]


def test_quota_smoke():
    smoke(["quota"], n_specs=10, n_workloads=10)
    smoke(["quota", "mutex", "fork", "kill", "devices"], n_specs=10, n_workloads=10, seed=4)


def test_quota_changes_have_witnesses():
    found = witnessed_changes("quota", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A quota period", 0) >= 4, found
    assert found.get("Group 1", 0) + found.get("Group 2", 0) >= 10, found


def test_quota_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["quota"] + rnd.sample(['fork', 'kill'], rnd.randint(0, 2))
        spec = with_features(sample_initial_spec(rnd), names, rnd)
        text = describe_spec(spec)
        assert "{" not in text and "}" not in text
