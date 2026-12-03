"""Wake boosts on hand-checked workloads: a process that wakes is raised by `levels` levels until it has run `ticks`
ticks or blocks again."""

import random

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

from staminabench.benchmarks.kernel_sim.changes import add_feature_step, apply_all, telling_workload

WORKLOAD = """
    SPAWN at=0 name=b prio=5 prog=C1,I2,C3
    SPAWN at=1 name=a prio=6 prog=C6
"""


def test_boost_preempts_and_ends_after_its_ticks():
    # b blocks at 1 until 3; a runs from 1. At 3 b wakes with a boost of 2 ticks: 5 + 3 = 8, more urgent than a (6),
    # so it preempts a. b runs ticks 3 and 4; after the run step of tick 4 the boost ends, b is 5 again, and at 5 a
    # preempts it. a runs 4 more ticks (5 to 8) and exits at 9, then b runs its last tick.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, features={"wakeboost": {"levels": 3, "ticks": 2}})
    assert run(spec, WORKLOAD) == [
        "0 ARRIVE b", "0 DISPATCH b 0", "1 BLOCK b IO", "1 ARRIVE a", "1 DISPATCH a 0", "3 WAKE b", "3 PREEMPT a",
        "3 DISPATCH b 0", "5 PREEMPT b", "5 DISPATCH a 0", "9 EXIT a", "9 DISPATCH b 0", "10 EXIT b",
        "END 10", "PROC b EXITED 10 4 4", "PROC a EXITED 9 6 2", "CPU 0 10 5",
    ]
    # With a boost of 1 tick, it ends after tick 3, and a preempts b at 4.
    spec = spec_of(policy="PRIORITY", slice_=8, preempt=True, features={"wakeboost": {"levels": 3, "ticks": 1}})
    assert run(spec, WORKLOAD)[8:13] == ["4 PREEMPT b", "4 DISPATCH a 0", "8 EXIT a", "8 DISPATCH b 0", "10 EXIT b"]


def test_boost_ends_when_the_process_blocks():
    # Mutex hand-over by urgency. h holds mutex 1 from tick 0. w (prio 4) wakes from I/O at 2 with a boost of 3
    # ticks (4 + 3 = 7), runs at once on CPU 1 and blocks on mutex 1 at 3: the BLOCK ends its boost, so it waits as
    # 4. v (prio 6) blocks on mutex 1 at 4. When h unlocks at 6, v (6) is more urgent than w (4) and takes it.
    spec = spec_of(cpus=2, policy="PRIORITY", slice_=8, preempt=False,
                   features={"mutex": {"handoff": "PRIORITY"}, "wakeboost": {"levels": 3, "ticks": 3}})
    out = run(spec, """
        SPAWN at=0 name=h prio=1 prog=C1,L1,C5,U1,C1
        SPAWN at=0 name=w prio=4 prog=C1,I1,C1,L1,C1
        SPAWN at=3 name=v prio=6 prog=C1,L1,C1
    """)
    assert out[:16] == [
        "0 ARRIVE h", "0 ARRIVE w", "0 DISPATCH w 0", "0 DISPATCH h 1",
        "1 BLOCK w IO", "1 LOCK h 1",
        "2 WAKE w", "2 DISPATCH w 0",
        "3 BLOCK w MUTEX", "3 ARRIVE v", "3 DISPATCH v 0",
        "4 BLOCK v MUTEX",
        "6 UNLOCK h 1", "6 LOCK v 1", "6 WAKE v", "6 DISPATCH v 0",
    ]


def test_wakeboost_smoke():
    smoke(["wakeboost"], n_specs=10, n_workloads=10)
    smoke(["wakeboost", "aging", "mutex", "fork", "kill"], n_specs=10, n_workloads=10)


def test_wakeboost_changes_have_witnesses():
    found = witnessed_changes("wakeboost")
    assert found.get("add", 0) >= 1 and found.get("A wake boost", 0) >= 1, found
    # Wake boosts show under PRIORITY, where the add step and both changes have a witness in most specs.
    rnd = random.Random(0)
    hits = {"add": 0, "levels": 0, "ticks": 0}
    for _ in range(6):
        spec = spec_of(cpus=rnd.choice((1, 2)), policy="PRIORITY", preempt=rnd.random() < 0.5)
        step = add_feature_step(spec, "wakeboost", rnd)
        after = apply_all(spec, [step])
        hits["add"] += telling_workload(after, spec, step.focus, rnd) is not None
        for key in ("levels", "ticks"):
            changed = after.with_param("wakeboost", key, after.param("wakeboost", key) + 1)
            hits[key] += telling_workload(changed, after, ("wakeboost",), rnd) is not None
    assert min(hits.values()) >= 2, hits
