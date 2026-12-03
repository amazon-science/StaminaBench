"""The process limit on hand-checked workloads: holding, admission order, held time, memory, children and kills."""

import random

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec

LIMIT_WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C2
    SPAWN at=0 name=bbb prio=5 prog=C1
    SPAWN at=0 name=ccc prio=3 prog=C1
    SPAWN at=1 name=ddd prio=9 prog=C1
"""


def test_fifo_admission():
    spec = spec_of(cpus=1, policy="FCFS", features={"maxprocs": {"limit": 2, "pick": "FIFO"}})
    out = run(spec, LIMIT_WORKLOAD)
    # aaa and bbb are admitted; ccc and ddd are held. Each exit admits the first held process. ccc is held during
    # ticks 0 and 1, ddd during 1 and 2.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 HOLD ccc", "0 DISPATCH aaa 0",
        "1 ARRIVE ddd", "1 HOLD ddd",
        "2 EXIT aaa", "2 ADMIT ccc", "2 DISPATCH bbb 0",
        "3 EXIT bbb", "3 ADMIT ddd", "3 DISPATCH ccc 0",
        "4 EXIT ccc", "4 DISPATCH ddd 0",
        "5 EXIT ddd",
        "END 5", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 3 1 2 0", "PROC ccc EXITED 4 1 1 2",
        "PROC ddd EXITED 5 1 1 2", "CPU 0 5 4",
    ]


def test_priority_admission():
    spec = spec_of(cpus=1, policy="FCFS", features={"maxprocs": {"limit": 2, "pick": "PRIORITY"}})
    out = run(spec, LIMIT_WORKLOAD)
    # A larger number is more urgent: at 2 ddd (9) is admitted before ccc (3), which stays held until 3.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ARRIVE ccc", "0 HOLD ccc", "0 DISPATCH aaa 0",
        "1 ARRIVE ddd", "1 HOLD ddd",
        "2 EXIT aaa", "2 ADMIT ddd", "2 DISPATCH bbb 0",
        "3 EXIT bbb", "3 ADMIT ccc", "3 DISPATCH ddd 0",
        "4 EXIT ddd", "4 DISPATCH ccc 0",
        "5 EXIT ccc",
        "END 5", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 3 1 2 0", "PROC ccc EXITED 5 1 1 3",
        "PROC ddd EXITED 4 1 1 1", "CPU 0 5 4",
    ]


def test_memory_first_children_and_kill_of_held():
    spec = spec_of(cpus=1, policy="FCFS", features={
        "fork": {"child_queue": "TAIL", "child_prio": "SAME"}, "kill": {"blocked": "NOW"},
        "memory": {"size": 8, "fit": "FIRST", "order": "STRICT"}, "maxprocs": {"limit": 1, "pick": "FIFO"}})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C5
        SPAWN at=0 name=bbb prio=5 prog=C1 mem=6
        SPAWN at=0 name=ccc prio=5 prog=C1,F,C1 mem=4
        KILL at=2 name=bbb
    """)
    # bbb gets its block (0-5) before the limit holds it; ccc waits for memory, and is neither admitted nor held.
    # The kill of the held bbb frees its block: ccc gets address 0 and is then held, as aaa is admitted. When aaa
    # exits, ccc is admitted. Its child ccc.1 gets the hole 4-7 and is held until ccc exits.
    assert out == [
        "0 ARRIVE aaa", "0 ARRIVE bbb", "0 ALLOC bbb 0", "0 HOLD bbb", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 DISPATCH aaa 0",
        "2 KILLED bbb", "2 ALLOC ccc 0", "2 HOLD ccc",
        "5 EXIT aaa", "5 ADMIT ccc", "5 DISPATCH ccc 0",
        "6 FORK ccc ccc.1", "6 ALLOC ccc.1 4", "6 HOLD ccc.1",
        "7 EXIT ccc", "7 ADMIT ccc.1", "7 DISPATCH ccc.1 0",
        "8 EXIT ccc.1",
        "END 8", "PROC aaa EXITED 5 5 0 - - 0", "PROC bbb KILLED 2 0 0 - 0 2", "PROC ccc EXITED 7 2 0 - 0 3",
        "PROC ccc.1 EXITED 8 1 0 ccc 4 1", "CPU 0 8 3",
    ]


def test_held_process_goes_before_one_that_gets_memory():
    workload = """
        SPAWN at=0 name=aaa prio=5 prog=C3 mem=4
        SPAWN at=0 name=bbb prio=2 prog=C1
        SPAWN at=0 name=ccc prio=8 prog=C1 mem=6
    """
    features = {"memory": {"size": 8, "fit": "FIRST", "order": "FIT"}}
    # When aaa exits at 3, its block goes to ccc first (the memory clean-up comes before the process limit's).
    # Fewer than 1 process is admitted then, but bbb is held, so ccc is held too. Under FIFO bbb is admitted;
    # under PRIORITY ccc (8) is, at once, and is never held during a run step.
    spec = spec_of(cpus=1, policy="FCFS", features=dict(features, maxprocs={"limit": 1, "pick": "FIFO"}))
    assert run(spec, workload) == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 HOLD bbb", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 DISPATCH aaa 0",
        "3 EXIT aaa", "3 ALLOC ccc 0", "3 HOLD ccc", "3 ADMIT bbb", "3 DISPATCH bbb 0",
        "4 EXIT bbb", "4 ADMIT ccc", "4 DISPATCH ccc 0",
        "5 EXIT ccc",
        "END 5", "PROC aaa EXITED 3 3 0 0 0", "PROC bbb EXITED 4 1 0 - 3", "PROC ccc EXITED 5 1 0 0 1", "CPU 0 5 3",
    ]
    spec = spec_of(cpus=1, policy="FCFS", features=dict(features, maxprocs={"limit": 1, "pick": "PRIORITY"}))
    assert run(spec, workload) == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 HOLD bbb", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 DISPATCH aaa 0",
        "3 EXIT aaa", "3 ALLOC ccc 0", "3 HOLD ccc", "3 ADMIT ccc", "3 DISPATCH ccc 0",
        "4 EXIT ccc", "4 ADMIT bbb", "4 DISPATCH bbb 0",
        "5 EXIT bbb",
        "END 5", "PROC aaa EXITED 3 3 0 0 0", "PROC bbb EXITED 5 1 0 - 4", "PROC ccc EXITED 4 1 0 0 0", "CPU 0 5 3",
    ]


def test_maxprocs_smoke():
    smoke(["maxprocs"], n_specs=10, n_workloads=10)
    smoke(["maxprocs", "memory", "fork", "kill", "mutex"], n_specs=10, n_workloads=10, seed=5)


def test_maxprocs_changes_have_witnesses():
    found = witnessed_changes("maxprocs", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("The process limit is", 0) >= 6, found
    assert found.get("When a process terminates, the first held process is", 0) + found.get(
        "When a process terminates, the most urgent held process is", 0) >= 4, found


def test_maxprocs_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["maxprocs"] + rnd.sample(['fork', 'kill', 'memory'], rnd.randint(0, 3))
        spec = with_features(sample_initial_spec(rnd), names, rnd)
        text = describe_spec(spec)
        assert "{" not in text and "}" not in text
