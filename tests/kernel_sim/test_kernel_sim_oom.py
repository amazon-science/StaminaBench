"""Out of memory on hand-checked workloads: the wait limit, both victims, repeated kills in one start step, and
kills of running, ready and blocked processes."""

import random

import pytest

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def spec(limit, victim, size=12, order="STRICT", kill=None):
    features = {"memory": {"size": size, "fit": "FIRST", "order": order}, "oom": {"limit": limit, "victim": victim}}
    if kill:
        features["kill"] = {"blocked": kill}
    return spec_of(cpus=1, policy="FCFS", features=features)


WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C9 mem=6
    SPAWN at=0 name=bbb prio=5 prog=C9 mem=4
    SPAWN at=1 name=ccc prio=5 prog=C1 mem=5
    SPAWN at=2 name=ddd prio=5 prog=C1 mem=1
"""


@pytest.mark.parametrize("victim,expected", [
    ("LARGEST", [
        "4 OOM aaa", "4 KILLED aaa", "4 ALLOC ccc 0", "4 ALLOC ddd 5", "4 DISPATCH bbb 0",
        "13 EXIT bbb", "13 DISPATCH ccc 0",
        "14 EXIT ccc", "14 DISPATCH ddd 0",
        "15 EXIT ddd",
        "END 15", "PROC aaa KILLED 4 4 0 0", "PROC bbb EXITED 13 9 4 6", "PROC ccc EXITED 14 1 9 0",
        "PROC ddd EXITED 15 1 10 5", "CPU 0 15 4",
    ]),
    ("NEWEST", [
        "4 OOM bbb", "4 KILLED bbb", "4 ALLOC ccc 6", "4 ALLOC ddd 11",
        "9 EXIT aaa", "9 DISPATCH ccc 0",
        "10 EXIT ccc", "10 DISPATCH ddd 0",
        "11 EXIT ddd",
        "END 11", "PROC aaa EXITED 9 9 0 0", "PROC bbb KILLED 4 0 4 6", "PROC ccc EXITED 10 1 5 6",
        "PROC ddd EXITED 11 1 6 11", "CPU 0 11 3",
    ]),
])
def test_victims(victim, expected):
    out = run(spec(limit=3, victim=victim), WORKLOAD)
    # ccc joins the memory queue at 1 and ddd behind it at 2 (STRICT). At the start of 3 ccc has waited 2 ticks; at
    # the start of 4 its MEM_WAIT is at 4 - 3 = 1 or earlier, so a victim is killed before the completion step.
    # LARGEST: aaa (6 units), which is RUNNING, leaves its CPU; ccc gets 0 and ddd the hole at 5. NEWEST: bbb, the
    # process created last among aaa and bbb, which is READY; ccc gets 6 and ddd 11. The queue is then empty.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 6", "0 DISPATCH aaa 0",
        "1 ARRIVE ccc", "1 MEM_WAIT ccc",
        "2 ARRIVE ddd", "2 MEM_WAIT ddd",
    ] + expected


def test_kills_repeat_and_are_never_pending():
    out = run(spec(limit=2, victim="LARGEST", size=8, order="FIT", kill="ON_WAKE"), """
        SPAWN at=0 name=aaa prio=5 prog=C1,I20,C1 mem=3
        SPAWN at=0 name=bbb prio=5 prog=C1,I20,C1 mem=3
        SPAWN at=0 name=ccc prio=5 prog=C1 mem=8
        KILL at=1 name=aaa
    """)
    # ccc waits from 0. At the start of 2 it has waited 2 ticks: aaa and bbb hold 3 units each, so the victim is the
    # one created last, bbb, RUNNING. Its 3 units are not enough, so the check repeats and kills aaa, which is BLOCKED
    # with a pending kill: the kill is at once. Then ccc gets the whole memory.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 3", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 DISPATCH aaa 0",
        "1 BLOCK aaa IO", "1 KILL_PENDING aaa", "1 DISPATCH bbb 0",
        "2 OOM bbb", "2 KILLED bbb", "2 OOM aaa", "2 KILLED aaa", "2 ALLOC ccc 0", "2 DISPATCH ccc 0",
        "3 EXIT ccc",
        "END 3", "PROC aaa KILLED 2 1 0 0", "PROC bbb KILLED 2 1 1 3", "PROC ccc EXITED 3 1 0 0", "CPU 0 3 3",
    ]


def test_oom_smoke():
    smoke(["oom"], n_specs=8, n_workloads=10)
    smoke(["oom", "swap", "compaction", "kill", "stop", "maxprocs", "fork", "deadlock", "cpulimit"], n_specs=8,
          n_workloads=10, seed=6)


def test_oom_changes_have_witnesses():
    found = witnessed_changes("oom", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("The first process of the memory queue", 0) >= 5, found
    assert found.get("Out of memory", 0) >= 5, found


def test_oom_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["oom"] + rnd.sample(["fork", "kill", "cpulimit", "deadlock", "swap"], rnd.randint(0, 5))
        text = describe_spec(with_features(sample_initial_spec(rnd), names, rnd))
        assert "{" not in text and "}" not in text and "OOM" in text
