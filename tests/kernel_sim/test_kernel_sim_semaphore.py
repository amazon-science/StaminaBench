"""Semaphores on hand-checked workloads, derived from the texts of the Semaphores section."""

from kernel_sim_helpers import run, smoke, spec_of, witnessed_changes

CONTENTION = """
    SPAWN at=0 name=a prio=5 prog=C1,P1,C3,V1,C1
    SPAWN at=0 name=b prio=5 prog=C1,P1,C1,V1,C1
    SPAWN at=0 name=c prio=9 prog=C1,P1,C1
"""


def sem_spec(cpus, wake, undo, counts=(1, 1, 1), kill=None):
    features = {"semaphore": {"counts": counts, "wake": wake, "undo": undo}}
    if kill:
        features["kill"] = {"blocked": kill}
    return spec_of(cpus=cpus, policy="FCFS", features=features)


def test_fifo_wake_and_units_kept_at_exit():
    # a takes the only unit of semaphore 1 at t1; b blocks at t1 and c at t2. At t4 a gives the unit to b, the first
    # of the wait queue; at t5 b gives it to c. c exits at t6 holding it and does not give it back, so the count
    # stays 0.
    out = run(sem_spec(2, "FIFO", False), CONTENTION)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "0 DISPATCH b 1",
        "1 SEM_DOWN a 1", "1 BLOCK b SEM", "1 DISPATCH c 1",
        "2 BLOCK c SEM",
        "4 SEM_UP a 1", "4 SEM_DOWN b 1", "4 WAKE b", "4 DISPATCH b 1",
        "5 EXIT a", "5 SEM_UP b 1", "5 SEM_DOWN c 1", "5 WAKE c", "5 DISPATCH c 0",
        "6 EXIT c", "6 EXIT b",
        "END 6", "PROC a EXITED 5 5 0", "PROC b EXITED 6 3 0", "PROC c EXITED 6 2 1", "CPU 0 6 2", "CPU 1 4 3",
        "SEM 1 0 -", "SEM 2 1 -", "SEM 3 1 -",
    ]


def test_priority_wake_and_units_given_back_at_exit():
    # At t4 the most urgent waiter, c (9), takes the unit. c exits at t5 and gives it back, so b takes it then. b's V1
    # at t6 finds an empty wait queue, so the count grows back to 1.
    out = run(sem_spec(2, "PRIORITY", True), CONTENTION)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "0 DISPATCH b 1",
        "1 SEM_DOWN a 1", "1 BLOCK b SEM", "1 DISPATCH c 1",
        "2 BLOCK c SEM",
        "4 SEM_UP a 1", "4 SEM_DOWN c 1", "4 WAKE c", "4 DISPATCH c 1",
        "5 EXIT a", "5 EXIT c", "5 SEM_UP c 1", "5 SEM_DOWN b 1", "5 WAKE b", "5 DISPATCH b 0",
        "6 SEM_UP b 1",
        "7 EXIT b",
        "END 7", "PROC a EXITED 5 5 0", "PROC b EXITED 7 3 0", "PROC c EXITED 5 2 1", "CPU 0 7 2", "CPU 1 3 3",
        "SEM 1 1 -", "SEM 2 1 -", "SEM 3 1 -",
    ]


def test_unit_handed_to_a_process_whose_kill_is_pending():
    # b and c wait for semaphore 1 when the KILL of b at t3 becomes pending. At t4 a gives its unit to b, whose wait
    # ends with the kill instead of a wakeup; b then gives the unit back at its termination, and c takes it.
    out = run(sem_spec(3, "FIFO", True, kill="ON_WAKE"), """
        SPAWN at=0 name=a prio=5 prog=C1,P1,C3,V1,C1
        SPAWN at=0 name=b prio=5 prog=C2,P1,C1
        SPAWN at=0 name=c prio=5 prog=C3,P1,C1
        KILL at=3 name=b
    """)
    assert out == [
        "0 ARRIVE a", "0 ARRIVE b", "0 ARRIVE c", "0 DISPATCH a 0", "0 DISPATCH b 1", "0 DISPATCH c 2",
        "1 SEM_DOWN a 1",
        "2 BLOCK b SEM",
        "3 BLOCK c SEM", "3 KILL_PENDING b",
        "4 SEM_UP a 1", "4 SEM_DOWN b 1", "4 KILLED b", "4 SEM_UP b 1", "4 SEM_DOWN c 1", "4 WAKE c",
        "4 DISPATCH c 1",
        "5 EXIT a", "5 EXIT c", "5 SEM_UP c 1",
        "END 5", "PROC a EXITED 5 5 0", "PROC b KILLED 4 2 0", "PROC c EXITED 5 4 0",
        "CPU 0 5 1", "CPU 1 3 2", "CPU 2 3 1",
        "SEM 1 1 -", "SEM 2 1 -", "SEM 3 1 -",
    ]


def test_report_lists_the_waiting_processes_and_v_without_a_unit():
    # x keeps the unit of semaphore 2 until the horizon; y and z wait for it in this order. w gives a unit to
    # semaphore 3 without holding one, so its count grows to 2.
    spec = sem_spec(4, "FIFO", False).set(horizon=10)
    out = run(spec, """
        SPAWN at=0 name=x prio=5 prog=C1,P2,C20
        SPAWN at=0 name=y prio=5 prog=C2,P2,C1
        SPAWN at=0 name=z prio=5 prog=C3,P2,C1
        SPAWN at=0 name=w prio=5 prog=C1,V3,C1
    """)
    assert out[-3:] == ["SEM 1 1 -", "SEM 2 0 y,z", "SEM 3 2 -"]
    assert "1 SEM_UP w 3" in out and "2 BLOCK y SEM" in out and "3 BLOCK z SEM" in out


def test_smoke():
    smoke(["semaphore"])
    smoke(["semaphore", "inherit", "fork", "kill"], n_specs=10, seed=1)


def test_changes_have_witnesses():
    found = witnessed_changes("semaphore", n_specs=10)
    counts = sum(n for key, n in found.items() if key.startswith("Semaphore "))
    undo = sum(n for key, n in found.items() if key.startswith("A process that terminates"))
    assert found.get("add", 0) >= 8, found
    assert counts >= 6 and undo >= 6, found
    assert found.get("A unit given to a semaphore with waiting processes", 0) >= 5, found
