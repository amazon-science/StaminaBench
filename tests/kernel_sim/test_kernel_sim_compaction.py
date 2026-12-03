"""Compaction on hand-checked workloads: both directions, the moves, the trigger under both orders of the memory
queue, and the block field."""

import random

import pytest

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def spec(direction="DOWN", order="STRICT"):
    return spec_of(cpus=4, policy="FCFS", features={"memory": {"size": 12, "fit": "FIRST", "order": order},
                                                    "compaction": {"direction": direction}})


@pytest.mark.parametrize("direction,moves,address", [
    ("DOWN", ["2 MOVE bbb 0", "2 MOVE ddd 3"], 5),
    ("UP", ["2 MOVE bbb 7", "2 MOVE ddd 10"], 0),
])
def test_directions(direction, moves, address):
    out = run(spec(direction), """
        SPAWN at=0 name=aaa prio=5 prog=C1 mem=3
        SPAWN at=0 name=bbb prio=5 prog=C9 mem=3
        SPAWN at=0 name=ccc prio=5 prog=C1 mem=3
        SPAWN at=0 name=ddd prio=5 prog=C9 mem=2
        SPAWN at=2 name=eee prio=5 prog=C1 mem=6
    """)
    # Blocks aaa 0-2, bbb 3-5, ccc 6-8, ddd 9-10. aaa and ccc exit at 1: holes 0-2, 6-8 and 11, 7 free units. eee
    # needs 6: no hole is large enough, but 7 >= 6, so the memory is compacted. DOWN: bbb moves to 0 and ddd to 3, the
    # hole is 5-11. UP: ddd ends at 11 (10-11), bbb ends right before it (7-9), the hole is 0-6. The block field
    # keeps the address of the ALLOC event: bbb 3, ddd 9.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 3", "0 ARRIVE ccc", "0 ALLOC ccc 6",
        "0 ARRIVE ddd", "0 ALLOC ddd 9",
        "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2", "0 DISPATCH ddd 3",
        "1 EXIT aaa", "1 EXIT ccc",
        "2 ARRIVE eee", "2 COMPACT eee", *moves, f"2 ALLOC eee {address}", "2 DISPATCH eee 0",
        "3 EXIT eee",
        "9 EXIT bbb", "9 EXIT ddd",
        "END 9", "PROC aaa EXITED 1 1 0 0", "PROC bbb EXITED 9 9 0 3", "PROC ccc EXITED 1 1 0 6",
        "PROC ddd EXITED 9 9 0 9", f"PROC eee EXITED 3 1 0 {address}",
        "CPU 0 2 2", "CPU 1 9 1", "CPU 2 1 1", "CPU 3 9 1",
    ]


QUEUE_WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C2 mem=4
    SPAWN at=0 name=bbb prio=5 prog=C9 mem=4
    SPAWN at=0 name=ccc prio=5 prog=C2 mem=4
    SPAWN at=1 name=ddd prio=5 prog=C1 mem=6
    SPAWN at=1 name=eee prio=5 prog=C1 mem=1
"""


def test_strict_compacts_for_the_first_waiting_process():
    out = run(spec(order="STRICT"), QUEUE_WORKLOAD)
    # The memory is full (aaa 0-3, bbb 4-7, ccc 8-11): ddd and eee wait. At 2 aaa exits first (CPU 0): ddd needs 6,
    # only 4 units are free, no compaction. Then ccc exits: holes 0-3 and 8-11, 8 free units, so the first process of
    # the queue causes a compaction: bbb moves to 0, the hole is 4-11, ddd gets 4. Then eee, the next first, gets 10.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 4", "0 ARRIVE ccc", "0 ALLOC ccc 8",
        "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2",
        "1 ARRIVE ddd", "1 MEM_WAIT ddd", "1 ARRIVE eee", "1 MEM_WAIT eee",
        "2 EXIT aaa", "2 EXIT ccc", "2 COMPACT ddd", "2 MOVE bbb 0", "2 ALLOC ddd 4", "2 ALLOC eee 10",
        "2 DISPATCH ddd 0", "2 DISPATCH eee 2",
        "3 EXIT ddd", "3 EXIT eee",
        "9 EXIT bbb",
        "END 9", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 9 9 0 4", "PROC ccc EXITED 2 2 0 8",
        "PROC ddd EXITED 3 1 0 4", "PROC eee EXITED 3 1 0 10",
        "CPU 0 3 2", "CPU 1 9 1", "CPU 2 3 2", "CPU 3 0 0",
    ]


def test_fit_order_compacts_after_a_later_process_got_its_block():
    out = run(spec(order="FIT"), QUEUE_WORKLOAD)
    # Under FIT, eee takes the hole 0-3 at its try when aaa exits, at address 0. When ccc exits, ddd (holes 1-3 and
    # 8-11, 7 free units) causes a compaction: eee's block stays at 0 and writes no MOVE, bbb moves to 1, ddd gets 5.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 4", "0 ARRIVE ccc", "0 ALLOC ccc 8",
        "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2",
        "1 ARRIVE ddd", "1 MEM_WAIT ddd", "1 ARRIVE eee", "1 MEM_WAIT eee",
        "2 EXIT aaa", "2 ALLOC eee 0", "2 EXIT ccc", "2 COMPACT ddd", "2 MOVE bbb 1", "2 ALLOC ddd 5",
        "2 DISPATCH eee 0", "2 DISPATCH ddd 2",
        "3 EXIT eee", "3 EXIT ddd",
        "9 EXIT bbb",
        "END 9", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 9 9 0 4", "PROC ccc EXITED 2 2 0 8",
        "PROC ddd EXITED 3 1 0 5", "PROC eee EXITED 3 1 0 0",
        "CPU 0 3 2", "CPU 1 9 1", "CPU 2 3 2", "CPU 3 0 0",
    ]


def test_compaction_smoke():
    smoke(["compaction"], n_specs=8, n_workloads=10)
    smoke(["compaction", "fork", "kill", "maxprocs", "stop", "swap", "oom"], n_specs=8, n_workloads=10, seed=4)


def test_compaction_changes_have_witnesses():
    found = witnessed_changes("compaction", n_specs=8)
    assert found.get("add", 0) >= 6, found
    assert found.get("Compaction", 0) >= 6, found


def test_compaction_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["compaction"] + rnd.sample(["fork", "kill", "maxprocs", "swap"], rnd.randint(0, 4))
        text = describe_spec(with_features(sample_initial_spec(rnd), names, rnd))
        assert "{" not in text and "}" not in text and "COMPACT" in text
