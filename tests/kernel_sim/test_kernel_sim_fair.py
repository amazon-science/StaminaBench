"""The FAIR policy on hand-checked workloads: virtual runtimes that grow by a weight per tick run, the least first,
the rules for new and waking processes, and preemption with a granularity."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes


def fair(weights, gran, wake, **core):
    return spec_of(policy="FAIR", features={"fair": {"weights": weights, "gran": gran, "wake": wake}}, **core)


def test_weights_and_granularity():
    # Weights 1 (7 to 9), 2 (4 to 6), 4 (1 to 3); granularity 3. a and b start at 0, a first in queue order. a (8)
    # grows by 1 per tick: at 3 it has 3, b has 0, 3 − 0 ≥ 3, so b preempts a. b (5) grows by 2: at 6 it has 6 and a
    # has 3, so a preempts b. a runs its last 3 ticks (4, 5, 6 at the end) and ends at 9; then b ends at 10.
    assert run(fair((1, 2, 4), 3, "KEEP"), """
        SPAWN at=0 name=a prio=8 prog=C6
        SPAWN at=0 name=b prio=5 prog=C4
    """) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "3 PREEMPT a", "3 DISPATCH b 0", "6 PREEMPT b",
        "6 DISPATCH a 0", "9 EXIT a", "9 DISPATCH b 0", "10 EXIT b",
        "END 10", "PROC a EXITED 9 6 3", "PROC b EXITED 10 4 6", "CPU 0 10 4",
    ]


WAKE = """
    SPAWN at=0 name=a prio=5 prog=C1,I4,C2
    SPAWN at=0 name=b prio=5 prog=C8
"""


def test_wake_keep_and_catch_up():
    # Weight 2 for both, granularity 2. a runs tick 0 (2) and blocks until 5; b runs ticks 1 to 4 (8). At 5 a wakes.
    # KEEP: a has 2, 8 − 2 ≥ 2, so a preempts b at once, runs 5 and 6 and ends at 7; b ends at 11.
    assert run(fair((1, 2, 3), 2, "KEEP"), WAKE) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "1 BLOCK a IO", "1 DISPATCH b 0", "5 WAKE a", "5 PREEMPT b",
        "5 DISPATCH a 0", "7 EXIT a", "7 DISPATCH b 0", "11 EXIT b",
        "END 11", "PROC a EXITED 7 3 0", "PROC b EXITED 11 8 3", "CPU 0 11 4",
    ]
    # CATCH_UP: a gets max(2, 8) = 8, no preemption at 5. b runs tick 5 (10), and at 6, 10 − 8 ≥ 2: a preempts b,
    # runs 6 and 7 and ends at 8; b ends at 11.
    assert run(fair((1, 2, 3), 2, "CATCH_UP"), WAKE) == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "1 BLOCK a IO", "1 DISPATCH b 0", "5 WAKE a", "6 PREEMPT b",
        "6 DISPATCH a 0", "8 EXIT a", "8 DISPATCH b 0", "11 EXIT b",
        "END 11", "PROC a EXITED 8 3 1", "PROC b EXITED 11 8 3", "CPU 0 11 4",
    ]


def test_a_new_process_starts_at_the_least_virtual_runtime():
    # Weight 1, granularity 2, 2 CPUs. a and b run from 0. c arrives at 3: a and b have 3, so c gets 3 and cannot
    # preempt (3 − 3 < 2). At 5, a and b have 5: 5 − 3 ≥ 2, so c preempts the one on the highest-numbered CPU, b.
    out = run(fair((1, 1, 1), 2, "KEEP", cpus=2), """
        SPAWN at=0 name=a prio=5 prog=C8
        SPAWN at=0 name=b prio=5 prog=C8
        SPAWN at=3 name=c prio=5 prog=C1
    """)
    assert out[:8] == ["0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "0 DISPATCH b 1", "3 ARRIVE c", "5 PREEMPT b",
                       "5 DISPATCH c 1", "6 EXIT c"]


def test_fair_smoke():
    smoke(["fair"], n_specs=10, n_workloads=10)
    smoke(["fair", "aging", "wakeboost", "edf", "mutex", "fork", "kill"], n_specs=10, n_workloads=10)


def test_fair_changes_have_witnesses():
    found = witnessed_changes("fair")
    assert found.get("add", 0) >= 8, found
    assert found.get("Under the `FAIR` policy, a process that wakes", 0) >= 6, found
    assert found.get("Under the `FAIR` policy, a process", 0) >= 6, found  # the granularity
    assert sum(n for key, n in found.items() if "weight" in key) >= 5, found
