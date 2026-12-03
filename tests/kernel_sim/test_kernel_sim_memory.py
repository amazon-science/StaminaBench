"""Memory on hand-checked workloads: fits, holes, the memory queue in both orders, children and kills."""

import random

import pytest

from kernel_sim_helpers import run, smoke, spec_of, with_features, witnessed_changes

from staminabench.benchmarks.kernel_sim.describe import describe_spec
from staminabench.benchmarks.kernel_sim.sampling import sample_initial_spec


def memory(size=12, fit="FIRST", order="STRICT"):
    return {"size": size, "fit": fit, "order": order}


QUEUE_WORKLOAD = """
    SPAWN at=0 name=aaa prio=5 prog=C2 mem=5
    SPAWN at=0 name=bbb prio=5 prog=C3 mem=4
    SPAWN at=0 name=ccc prio=5 prog=C1 mem=6
    SPAWN at=0 name=ddd prio=5 prog=C1 mem=2
    SPAWN at=1 name=eee prio=5 prog=C1
"""


def test_strict_queue_order():
    spec = spec_of(cpus=1, policy="FCFS", features={"memory": memory(order="STRICT")})
    out = run(spec, QUEUE_WORKLOAD)
    # aaa gets 0-4 and bbb 5-8; the hole 9-11 (3 units) is too small for ccc, which waits. ddd would fit there, but
    # under STRICT a new process waits while another one waits. At 2 aaa exits: holes 0-4 and 9-11, none large enough
    # for ccc, so ddd keeps waiting behind it. At 5 bbb exits: the hole 0-11 gives ccc address 0, then ddd 6.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 5", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 ARRIVE ddd", "0 MEM_WAIT ddd", "0 DISPATCH aaa 0",
        "1 ARRIVE eee",
        "2 EXIT aaa", "2 DISPATCH bbb 0",
        "5 EXIT bbb", "5 ALLOC ccc 0", "5 ALLOC ddd 6", "5 DISPATCH eee 0",
        "6 EXIT eee", "6 DISPATCH ccc 0",
        "7 EXIT ccc", "7 DISPATCH ddd 0",
        "8 EXIT ddd",
        "END 8", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 5 3 2 5", "PROC ccc EXITED 7 1 1 0",
        "PROC ddd EXITED 8 1 2 6", "PROC eee EXITED 6 1 4 -", "CPU 0 8 5",
    ]


def test_fit_queue_order():
    spec = spec_of(cpus=1, policy="FCFS", features={"memory": memory(order="FIT")})
    out = run(spec, QUEUE_WORKLOAD)
    # Under FIT, ddd takes the hole 9-11 at once although ccc waits. ccc gets address 0 when bbb exits at 5: the holes
    # are then 0-8 and 11.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 5", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 ARRIVE ddd", "0 ALLOC ddd 9", "0 DISPATCH aaa 0",
        "1 ARRIVE eee",
        "2 EXIT aaa", "2 DISPATCH bbb 0",
        "5 EXIT bbb", "5 ALLOC ccc 0", "5 DISPATCH ddd 0",
        "6 EXIT ddd", "6 DISPATCH eee 0",
        "7 EXIT eee", "7 DISPATCH ccc 0",
        "8 EXIT ccc",
        "END 8", "PROC aaa EXITED 2 2 0 0", "PROC bbb EXITED 5 3 2 5", "PROC ccc EXITED 8 1 2 0",
        "PROC ddd EXITED 6 1 5 9", "PROC eee EXITED 7 1 5 -", "CPU 0 8 5",
    ]


@pytest.mark.parametrize("fit,address", [("FIRST", 0), ("BEST", 4), ("WORST", 7)])
def test_fits(fit, address):
    spec = spec_of(cpus=4, policy="FCFS", features={"memory": memory(fit=fit)})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1 mem=3
        SPAWN at=0 name=bbb prio=5 prog=C9 mem=1
        SPAWN at=0 name=ccc prio=5 prog=C1 mem=2
        SPAWN at=0 name=ddd prio=5 prog=C9 mem=1
        SPAWN at=2 name=eee prio=5 prog=C1 mem=2
    """)
    # With one hole, every fit takes it: aaa 0-2, bbb 3, ccc 4-5, ddd 6. When aaa and ccc exit at 1, the holes are
    # 0-2 (3 units), 4-5 (2 units) and 7-11 (5 units). eee needs 2: FIRST takes 0, BEST 4 and WORST 7.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 3", "0 ARRIVE ccc", "0 ALLOC ccc 4",
        "0 ARRIVE ddd", "0 ALLOC ddd 6",
        "0 DISPATCH aaa 0", "0 DISPATCH bbb 1", "0 DISPATCH ccc 2", "0 DISPATCH ddd 3",
        "1 EXIT aaa", "1 EXIT ccc",
        "2 ARRIVE eee", f"2 ALLOC eee {address}", "2 DISPATCH eee 0",
        "3 EXIT eee",
        "9 EXIT bbb", "9 EXIT ddd",
        "END 9", "PROC aaa EXITED 1 1 0 0", "PROC bbb EXITED 9 9 0 3", "PROC ccc EXITED 1 1 0 4",
        "PROC ddd EXITED 9 9 0 6", f"PROC eee EXITED 3 1 0 {address}",
        "CPU 0 2 2", "CPU 1 9 1", "CPU 2 1 1", "CPU 3 9 1",
    ]


def test_child_and_kills():
    spec = spec_of(cpus=1, policy="FCFS", features={
        "fork": {"child_queue": "HEAD", "child_prio": "SAME"}, "kill": {"blocked": "ON_WAKE"}, "memory": memory()})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,F,C2 mem=5
        SPAWN at=0 name=bbb prio=5 prog=C1 mem=6
        SPAWN at=0 name=ccc prio=5 prog=C1 mem=12
        SPAWN at=0 name=ddd prio=5 prog=C1 mem=1
        KILL at=1 name=ccc
        KILL at=2 name=bbb
    """)
    # aaa 0-4, bbb 5-10; ccc waits, and ddd waits behind it (STRICT). The child aaa.1 needs 5 units too and waits.
    # The kill of ccc, which is in the state MEMWAIT, is at once even under ON_WAKE: ccc leaves the queue, and ddd gets
    # the hole 11. The kill of bbb frees 5-10, so aaa.1 gets address 5 and enters the ready queue at its tail,
    # behind ddd, although new children go to the head.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 5", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 ARRIVE ddd", "0 MEM_WAIT ddd", "0 DISPATCH aaa 0",
        "1 FORK aaa aaa.1", "1 MEM_WAIT aaa.1", "1 KILLED ccc", "1 ALLOC ddd 11",
        "2 KILLED bbb", "2 ALLOC aaa.1 5",
        "3 EXIT aaa", "3 DISPATCH ddd 0",
        "4 EXIT ddd", "4 DISPATCH aaa.1 0",
        "6 EXIT aaa.1",
        "END 6", "PROC aaa EXITED 3 3 0 - 0", "PROC bbb KILLED 2 0 2 - 5", "PROC ccc KILLED 1 0 0 - -",
        "PROC ddd EXITED 4 1 2 - 11", "PROC aaa.1 EXITED 6 2 2 aaa 5", "CPU 0 6 3",
    ]


def test_waiting_at_the_horizon_keeps_state():
    spec = spec_of(cpus=1, policy="RR", slice_=1, features={"mutex": {"handoff": "FIFO"}, "memory": memory(size=4)})
    out = run(spec, """
        SPAWN at=0 name=aaa prio=5 prog=C1,L1,C1,L2,C1 mem=2
        SPAWN at=0 name=bbb prio=5 prog=C1,L2,C1,L1,C1 mem=2
        SPAWN at=0 name=ccc prio=5 prog=C1 mem=1
    """)
    # aaa and bbb take the whole memory and deadlock on the mutexes, so ccc waits for memory until the horizon and
    # ends in the state MEMWAIT.
    assert out == [
        "0 ARRIVE aaa", "0 ALLOC aaa 0", "0 ARRIVE bbb", "0 ALLOC bbb 2", "0 ARRIVE ccc", "0 MEM_WAIT ccc",
        "0 DISPATCH aaa 0",
        "1 LOCK aaa 1", "1 EXPIRE aaa", "1 DISPATCH bbb 0",
        "2 LOCK bbb 2", "2 EXPIRE bbb", "2 DISPATCH aaa 0",
        "3 BLOCK aaa MUTEX", "3 DISPATCH bbb 0",
        "4 BLOCK bbb MUTEX",
        "END 400", "PROC aaa BLOCKED - 2 1 0", "PROC bbb BLOCKED - 2 2 2", "PROC ccc MEMWAIT - 0 0 -",
        "CPU 0 4 4", "MUTEX 1 aaa 1", "MUTEX 2 bbb 1", "MUTEX 3 - 0",
    ]


def test_memory_smoke():
    smoke(["memory"], n_specs=10, n_workloads=10)
    smoke(["memory", "fork", "kill", "maxprocs", "mutex"], n_specs=10, n_workloads=10, seed=2)


def test_memory_changes_have_witnesses():
    found = witnessed_changes("memory", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert found.get("A process", 0) >= 6, found  # the fit changes, two per spec
    order = found.get("A process that waits for memory", 0) + found.get("The processes that wait for memory", 0)
    assert order >= 4, found


def test_memory_texts_render_without_placeholders():
    rnd = random.Random(0)
    for _ in range(10):
        names = ["memory"] + rnd.sample(['fork', 'kill', 'maxprocs'], rnd.randint(0, 3))
        spec = with_features(sample_initial_spec(rnd), names, rnd)
        text = describe_spec(spec)
        assert "{" not in text and "}" not in text
