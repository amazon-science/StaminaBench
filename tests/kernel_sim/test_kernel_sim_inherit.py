"""Priority inheritance on hand-checked workloads, derived from the texts of the Priority inheritance section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

MUTEX = ["MUTEX 1 - 0", "MUTEX 2 - 0", "MUTEX 3 - 0"]


def inherit_spec(reach="DIRECT", mode="MOST", handoff="FIFO"):
    return spec_of(cpus=1, policy="PRIORITY", slice_=10, preempt=True, urgent="HIGH",
                   features={"mutex": {"handoff": handoff}, "inherit": {"reach": reach, "mode": mode}})


def test_holder_inherits_the_waiter_priority():
    # low locks 1 at t1 and is preempted by high. At t2 high blocks on mutex 1, so low inherits 9 and comes before
    # mid (5) in policy order. At t6 low unlocks: high takes mutex 1 and wakes, low drops back to 1 and high preempts
    # it. high exits at t7 still holding mutex 1, which it releases. Without inheritance, mid would
    # run at t2.
    out = run(inherit_spec(), """
        SPAWN at=0 name=low prio=1 prog=C1,L1,C4,U1,C1
        SPAWN at=1 name=high prio=9 prog=C1,L1,C1
        SPAWN at=1 name=mid prio=5 prog=C6
    """)
    assert out == [
        "0 ARRIVE low", "0 DISPATCH low 0",
        "1 LOCK low 1", "1 ARRIVE high", "1 ARRIVE mid", "1 PREEMPT low", "1 DISPATCH high 0",
        "2 BLOCK high MUTEX", "2 DISPATCH low 0",
        "6 UNLOCK low 1", "6 LOCK high 1", "6 WAKE high", "6 PREEMPT low", "6 DISPATCH high 0",
        "7 EXIT high", "7 UNLOCK high 1", "7 DISPATCH mid 0",
        "13 EXIT mid", "13 DISPATCH low 0",
        "14 EXIT low",
        "END 14", "PROC low EXITED 14 6 8", "PROC high EXITED 7 2 0", "PROC mid EXITED 13 6 6", "CPU 0 14 6",
    ] + MUTEX


CHAIN_WORKLOAD = """
    SPAWN at=0 name=x prio=1 prog=C1,L2,C6,U2,C1
    SPAWN at=1 name=y prio=2 prog=C1,L1,C1,L2,C1,U2,C1,U1,C1
    SPAWN at=4 name=z prio=9 prog=C1,L1,C1
    SPAWN at=4 name=w prio=5 prog=C8
"""


def test_chain_reaches_the_holder_of_the_holder():
    # x holds mutex 2; y holds mutex 1 and blocks on mutex 2 at t3; z blocks on mutex 1 at t5. With chains z waits
    # for x through y, so x has 9 at t5 and comes before w (5). At t10 x unlocks 2: y takes it, wakes with 9 (z waits
    # for y) and preempts x (1). At t12 y unlocks 1: z takes it and preempts y (2).
    out = run(inherit_spec(reach="CHAIN"), CHAIN_WORKLOAD)
    assert out == [
        "0 ARRIVE x", "0 DISPATCH x 0",
        "1 LOCK x 2", "1 ARRIVE y", "1 PREEMPT x", "1 DISPATCH y 0",
        "2 LOCK y 1",
        "3 BLOCK y MUTEX", "3 DISPATCH x 0",
        "4 ARRIVE z", "4 ARRIVE w", "4 PREEMPT x", "4 DISPATCH z 0",
        "5 BLOCK z MUTEX", "5 DISPATCH x 0",
        "10 UNLOCK x 2", "10 LOCK y 2", "10 WAKE y", "10 PREEMPT x", "10 DISPATCH y 0",
        "11 UNLOCK y 2",
        "12 UNLOCK y 1", "12 LOCK z 1", "12 WAKE z", "12 PREEMPT y", "12 DISPATCH z 0",
        "13 EXIT z", "13 UNLOCK z 1", "13 DISPATCH w 0",
        "21 EXIT w", "21 DISPATCH y 0",
        "22 EXIT y", "22 DISPATCH x 0",
        "23 EXIT x",
        "END 23", "PROC x EXITED 23 8 15", "PROC y EXITED 22 5 9", "PROC z EXITED 13 2 0", "PROC w EXITED 21 8 9",
        "CPU 0 23 10",
    ] + MUTEX


def test_direct_reach_stops_at_the_first_holder():
    # Without chains, x inherits only y's 2 at t5, so w (5) is dispatched first.
    out = run(inherit_spec(reach="DIRECT"), CHAIN_WORKLOAD)
    assert out[13:15] == ["5 BLOCK z MUTEX", "5 DISPATCH w 0"]


LEVELS_WORKLOAD = """
    SPAWN at=0 name=h prio=3 prog=C1,L1,C5,U1,C1
    SPAWN at=1 name=a prio=4 prog=C1,L1,C1
    SPAWN at=1 name=b prio=4 prog=C1,L1,C1
    SPAWN at=3 name=m prio=5 prog=C3
"""


def test_levels_raise_by_the_number_of_waiters():
    # a and b block on mutex 1 at t2 and t3, so h is raised by 2 levels to 5 and ties with m (5); h entered the ready
    # queue first, so it is dispatched at t3, and m never preempts it (not more urgent). At t8 h unlocks: a takes
    # mutex 1 and has 5 (b waits for it), m comes first among the equally urgent ready processes and preempts h (3).
    out = run(inherit_spec(mode="LEVELS"), LEVELS_WORKLOAD)
    assert out == [
        "0 ARRIVE h", "0 DISPATCH h 0",
        "1 LOCK h 1", "1 ARRIVE a", "1 ARRIVE b", "1 PREEMPT h", "1 DISPATCH a 0",
        "2 BLOCK a MUTEX", "2 DISPATCH b 0",
        "3 BLOCK b MUTEX", "3 ARRIVE m", "3 DISPATCH h 0",
        "8 UNLOCK h 1", "8 LOCK a 1", "8 WAKE a", "8 PREEMPT h", "8 DISPATCH m 0",
        "11 EXIT m", "11 DISPATCH a 0",
        "12 EXIT a", "12 UNLOCK a 1", "12 LOCK b 1", "12 WAKE b", "12 DISPATCH b 0",
        "13 EXIT b", "13 UNLOCK b 1", "13 DISPATCH h 0",
        "14 EXIT h",
        "END 14", "PROC h EXITED 14 7 7", "PROC a EXITED 12 2 3", "PROC b EXITED 13 2 1", "PROC m EXITED 11 3 5",
        "CPU 0 14 8",
    ] + MUTEX


def test_most_takes_the_most_urgent_waiter():
    # With MOST, h has only 4 at t3, so m (5) is dispatched instead.
    out = run(inherit_spec(mode="MOST"), LEVELS_WORKLOAD)
    assert out[9:12] == ["3 BLOCK b MUTEX", "3 ARRIVE m", "3 DISPATCH m 0"]


def test_smoke():
    smoke(["inherit"])
    smoke(["inherit", "fork", "kill", "condvar"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("inherit", n_specs=30, seed=3)
    assert found.get("add", 0) >= 15, found
    assert found.get("A process for which other processes wait", 0) >= 15, found
    # A change of the reach needs a chain of three processes and a fourth one that competes with the holder, so its
    # witnesses are rare.
    assert found.get("A process that holds a mutex", 0) >= 1, found
