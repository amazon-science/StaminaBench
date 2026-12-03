"""Barriers on hand-checked workloads, derived from the texts of the Barriers section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

THREE = """
    SPAWN at=0 name=a prio=2 prog=C1,B1,C1
    SPAWN at=0 name=b prio=7 prog=C2,B1,C1
    SPAWN at=0 name=c prio=5 prog=C3,B1,C1
"""


def bar_spec(cpus, sizes, order="ARRIVAL", timeout=10, kill=None):
    features = {"barrier": {"sizes": sizes, "order": order, "timeout": timeout}}
    if kill:
        features["kill"] = {"blocked": kill}
    return spec_of(cpus=cpus, policy="FCFS", features=features)


def test_open_wakes_in_urgency_order():
    # Barrier 1 has size 3: a waits at t1, b at t2, and c opens it at t3 and goes on. The waiters wake the most urgent
    # first, b (7) before a (2), and are dispatched in this order on the idle CPUs 0 and 1.
    out = run(bar_spec(3, (3, 2), order="URGENCY"), THREE)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "0 DISPATCH b 1", "0 DISPATCH c 2",
        "1 BLOCK a BARRIER",
        "2 BLOCK b BARRIER",
        "3 BARRIER_OPEN c 1", "3 WAKE b", "3 WAKE a", "3 DISPATCH b 0", "3 DISPATCH a 1",
        "4 EXIT b", "4 EXIT a", "4 EXIT c",
        "END 4", "PROC a EXITED 4 2 0", "PROC b EXITED 4 3 0", "PROC c EXITED 4 4 0",
        "CPU 0 2 2", "CPU 1 3 2", "CPU 2 4 1",
        "BARRIER 1 0 1", "BARRIER 2 0 0",
    ]


def test_open_wakes_in_arrival_order():
    out = run(bar_spec(3, (3, 2), order="ARRIVAL"), THREE)
    assert out[8:13] == ["3 BARRIER_OPEN c 1", "3 WAKE a", "3 WAKE b", "3 DISPATCH a 0", "3 DISPATCH b 1"]


def test_timeout_then_open():
    # a waits at barrier 2 (size 3) at t1 and times out at t1 + 3 = 4. At t5 a waits at barrier 1 (size 2) and b,
    # in the same completion step on CPU 1, opens it.
    out = run(bar_spec(2, (2, 3), timeout=3), """
        SPAWN at=0 name=a prio=5 prog=C1,B2,C1,B1,C1
        SPAWN at=0 name=b prio=5 prog=C5,B1,C1
    """)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "0 DISPATCH b 1",
        "1 BLOCK a BARRIER",
        "4 BARRIER_TIMEOUT a 2", "4 WAKE a", "4 DISPATCH a 0",
        "5 BLOCK a BARRIER", "5 BARRIER_OPEN b 1", "5 WAKE a", "5 DISPATCH a 0",
        "6 EXIT a", "6 EXIT b",
        "END 6", "PROC a EXITED 6 3 0", "PROC b EXITED 6 6 0", "CPU 0 3 3", "CPU 1 6 1",
        "BARRIER 1 0 1", "BARRIER 2 0 0",
    ]


def test_a_process_whose_kill_is_pending_counts_and_dies_at_the_open():
    # a waits at t1, its KILL at t2 is pending, and it still counts: b opens barrier 1 (size 2) at t3, and a's wait
    # ends with its kill.
    out = run(bar_spec(2, (2, 2), kill="ON_WAKE"), """
        SPAWN at=0 name=a prio=5 prog=C1,B1,C1
        SPAWN at=0 name=b prio=5 prog=C3,B1,C1
        KILL at=2 name=a
    """)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 DISPATCH a 0", "0 DISPATCH b 1",
        "1 BLOCK a BARRIER",
        "2 KILL_PENDING a",
        "3 BARRIER_OPEN b 1", "3 KILLED a",
        "4 EXIT b",
        "END 4", "PROC a KILLED 3 1 0", "PROC b EXITED 4 4 0", "CPU 0 1 1", "CPU 1 4 1",
        "BARRIER 1 0 1", "BARRIER 2 0 0",
    ]


def test_killed_waiter_leaves_the_barrier():
    # With KILL at once, a leaves the list at t2, so b waits alone at t3 until the horizon.
    spec = bar_spec(2, (2, 2), kill="NOW").set(horizon=8)
    out = run(spec, """
        SPAWN at=0 name=a prio=5 prog=C1,B1,C1
        SPAWN at=0 name=b prio=5 prog=C3,B1,C1
        KILL at=2 name=a
    """)
    assert "3 BLOCK b BARRIER" in out and out[-2:] == ["BARRIER 1 1 0", "BARRIER 2 0 0"]


def test_smoke():
    smoke(["barrier"])
    smoke(["barrier", "fork", "kill", "semaphore"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("barrier", n_specs=10)
    sizes = sum(n for key, n in found.items() if key.startswith("Barrier "))
    assert found.get("add", 0) >= 8, found
    assert sizes >= 6, found
    assert found.get("The processes that wait at a barrier that opens", 0) >= 5, found
    assert found.get("A process", 0) >= 6, found
