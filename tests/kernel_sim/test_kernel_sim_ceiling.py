"""Priority ceilings on hand-checked workloads, derived from the texts of the Priority ceilings section."""

import pytest
from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

MUTEX = ["MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]


def ceiling_spec(ceilings, urgent="HIGH", policy="PRIORITY", cpus=1, handoff="FIFO", inherit=None):
    features = {"mutex": {"handoff": handoff}, "ceiling": {"ceilings": ceilings}}
    if inherit:
        features["inherit"] = inherit
    return spec_of(cpus=cpus, policy=policy, slice_=10, preempt=True, urgent=urgent, features=features)


HOLD = """
    SPAWN at=0 name=low prio={low} prog=C1,L1,C4,U1,C1
    SPAWN at=2 name=mid prio=5 prog=C3
"""


@pytest.mark.parametrize("urgent,low,ceiling", [("HIGH", 1, 8), ("LOW", 9, 2)])
def test_holder_runs_at_the_ceiling(urgent, low, ceiling):
    # low takes mutex 1 at t1 and has the effective priority of the ceiling, more urgent than mid (5), so mid does not
    # preempt it at t2. At t5 low unlocks mutex 1, drops back to its own priority, and mid preempts it.
    out = run(ceiling_spec((ceiling, 5, 5), urgent=urgent), HOLD.format(low=low))
    assert out == [
        "0 ARRIVE low", "0 DISPATCH low 0",
        "1 LOCK low 1",
        "2 ARRIVE mid",
        "5 UNLOCK low 1", "5 PREEMPT low", "5 DISPATCH mid 0",
        "8 EXIT mid", "8 DISPATCH low 0",
        "9 EXIT low",
        "END 9", "PROC low EXITED 9 6 3", "PROC mid EXITED 8 3 3", "CPU 0 9 3",
    ] + MUTEX


def test_a_less_urgent_ceiling_does_not_lower_the_priority():
    # low has priority 6 and mutex 1 the ceiling 2: the most urgent of 6 and 2 is 6, so mid (5) never preempts it.
    out = run(ceiling_spec((2, 5, 5)), HOLD.format(low=6))
    assert out == [
        "0 ARRIVE low", "0 DISPATCH low 0",
        "1 LOCK low 1",
        "2 ARRIVE mid",
        "5 UNLOCK low 1",
        "6 EXIT low", "6 DISPATCH mid 0",
        "9 EXIT mid",
        "END 9", "PROC low EXITED 6 6 0", "PROC mid EXITED 9 3 4", "CPU 0 9 2",
    ] + MUTEX


def test_hand_over_by_urgency_counts_the_ceilings_of_the_waiters():
    # FCFS on 3 CPUs, hand-over by urgency. h holds mutex 1 from t1 to t6. b (7) blocks on it at t1, a (2) at t2,
    # after a took mutex 2, whose ceiling is 9. At t6 the most urgent waiter is a (9), not b (7): a takes mutex 1 and
    # runs on CPU 1. At t7 a unlocks mutex 1, which passes to b, dispatched on CPU 0 after h exited. At t8 both exit,
    # CPU 0 first.
    out = run(ceiling_spec((1, 9, 1), policy="FCFS", cpus=3, handoff="PRIORITY"), """
        SPAWN at=0 name=h prio=5 prog=C1,L1,C5,U1,C1
        SPAWN at=0 name=a prio=2 prog=C1,L2,C1,L1,C1,U1,C1
        SPAWN at=0 name=b prio=7 prog=C1,L1,C1
    """)
    assert out == [
        "0 ARRIVE h", "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH h 0", "0 DISPATCH a 1", "0 DISPATCH b 2",
        "1 LOCK h 1", "1 LOCK a 2", "1 BLOCK b MUTEX",
        "2 BLOCK a MUTEX",
        "6 UNLOCK h 1", "6 LOCK a 1", "6 WAKE a", "6 DISPATCH a 1",
        "7 EXIT h", "7 UNLOCK a 1", "7 LOCK b 1", "7 WAKE b", "7 DISPATCH b 0",
        "8 EXIT b", "8 UNLOCK b 1", "8 EXIT a", "8 UNLOCK a 2",
        "END 8", "PROC h EXITED 7 7 0", "PROC a EXITED 8 4 0", "PROC b EXITED 8 2 0",
        "CPU 0 8 2", "CPU 1 4 2", "CPU 2 1 1",
    ] + MUTEX


def test_ceilings_do_not_pass_on_by_inheritance():
    # Inheritance MOST. h (1) holds mutex 1, whose ceiling 1 changes nothing. w (2) preempts h at t1, takes mutex 2
    # (ceiling 9) at t2 and blocks on mutex 1 at t3: h inherits the priority 2 of w, not the ceiling 9 of mutex 2,
    # so c (5), arriving at t3, is dispatched before h. At t9 h unlocks mutex 1: w takes it, wakes with 9 (it holds
    # mutex 2) and preempts h (1). At t10 w exits and releases mutexes 1 and 2 in ascending order.
    out = run(ceiling_spec((1, 9, 1), inherit={"reach": "DIRECT", "mode": "MOST"}), """
        SPAWN at=0 name=h prio=1 prog=C1,L1,C4,U1,C1
        SPAWN at=1 name=w prio=2 prog=C1,L2,C1,L1,C1
        SPAWN at=3 name=c prio=5 prog=C2
    """)
    assert out == [
        "0 ARRIVE h", "0 DISPATCH h 0",
        "1 LOCK h 1", "1 ARRIVE w", "1 PREEMPT h", "1 DISPATCH w 0",
        "2 LOCK w 2",
        "3 BLOCK w MUTEX", "3 ARRIVE c", "3 DISPATCH c 0",
        "5 EXIT c", "5 DISPATCH h 0",
        "9 UNLOCK h 1", "9 LOCK w 1", "9 WAKE w", "9 PREEMPT h", "9 DISPATCH w 0",
        "10 EXIT w", "10 UNLOCK w 1", "10 UNLOCK w 2", "10 DISPATCH h 0",
        "11 EXIT h",
        "END 11", "PROC h EXITED 11 6 5", "PROC w EXITED 10 3 0", "PROC c EXITED 5 2 0", "CPU 0 11 6",
    ] + MUTEX


def test_smoke():
    smoke(["ceiling"], n_specs=10)
    smoke(["ceiling", "inherit", "semaphore", "aging", "slices", "deadlock", "trylock"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("ceiling", n_specs=20, seed=1)
    assert found.get("add", 0) >= 12, found
    # The change names a random mutex, so it is counted over the three mutexes.
    assert sum(n for key, n in found.items() if key.startswith("The ceiling of mutex")) >= 12, found
