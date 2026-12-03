"""Late boost: the LATE events at the start of a tick, the FLAT and GROW boosts, a child that is created late, and
the order with expiries, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

DUEDATES = {"duedates": {"preempt": False, "ties": "QUEUE"}}


def late(levels, mode):
    return {**DUEDATES, "lateboost": {"levels": levels, "mode": mode}}


def test_a_late_job_is_raised():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=late(2, "FLAT"))
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A4
        RELEASE at=0 name=bbb prio=4 route=A1 due=2
        RELEASE at=0 name=ccc prio=5 route=A1
    """)
    # bbb is due at 2 and becomes late at the start of 3, with its LATE event. At 4 it has 4 + 2 = 6 and starts before
    # ccc (5). Tardiness 5 − 2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "3 LATE bbb",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 4 4 0 -", "JOB bbb DONE 5 1 4 3", "JOB ccc DONE 6 1 5 -", "MACHINE A1 6 3",
    ]


GROW = """
    RELEASE at=0 name=aaa prio=5 route=A4
    RELEASE at=0 name=bbb prio=3 route=A1 due=2
    RELEASE at=1 name=ddd prio=6 route=A1
"""


def test_grow_raises_one_level_per_tick():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=late(3, "GROW"))
    # At 4, bbb is raised by 4 − 2 = 2 levels to 5, less urgent than ddd (6), which starts first.
    assert run(spec, GROW) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ddd", "1 QUEUE ddd A",
        "3 LATE bbb",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START ddd A1",
        "5 FINISH ddd A1", "5 DONE ddd", "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 4 4 0 -", "JOB bbb DONE 6 1 5 4", "JOB ddd DONE 5 1 3 -", "MACHINE A1 6 3",
    ]
    # With FLAT, bbb has 3 + 3 = 6 at 4, as ddd, and comes first in queue order.
    flat = spec_of(stations=(1,), rule="PRIORITY", preempt=False, features=late(3, "FLAT"))
    assert run(flat, GROW)[8:14] == [
        "4 FINISH aaa A1", "4 DONE aaa", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START ddd A1",
    ]


def test_a_child_created_late_has_no_late_event():
    features = {"split": {"first": "JOB", "prio": "SAME", "queue": "TAIL"}, **late(2, "FLAT")}
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=features)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3,S2,B1 due=1
        RELEASE at=0 name=bbb prio=1 route=B4
        RELEASE at=3 name=ccc prio=6 route=B1
    """)
    # aaa becomes late at 2. Its child aaa.1, created at 3, gets the due date 1 and is late from its creation, without
    # a LATE event, and created before ccc. Both have 5 + 2 = 7 at B and start before ccc (6). Tardiness: aaa 5 − 1,
    # aaa.1 6 − 1.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "2 LATE aaa",
        "3 FINISH aaa A1", "3 SPLIT aaa aaa.1", "3 QUEUE aaa B", "3 QUEUE aaa.1 B", "3 RELEASE ccc", "3 QUEUE ccc B",
        "4 FINISH bbb B1", "4 DONE bbb", "4 START aaa B1",
        "5 FINISH aaa B1", "5 DONE aaa", "5 START aaa.1 B1",
        "6 FINISH aaa.1 B1", "6 DONE aaa.1", "6 START ccc B1",
        "7 FINISH ccc B1", "7 DONE ccc",
        "END 7", "JOB aaa DONE 5 4 1 4", "JOB bbb DONE 4 4 0 -", "JOB aaa.1 DONE 6 1 2 5", "JOB ccc DONE 7 1 3 -",
        "MACHINE A1 3 1", "MACHINE B1 7 4",
    ]


def test_late_events_come_after_expiries_and_in_creation_order():
    features = {"maxflow": {"limit": 25, "mode": "AFTER", "point": "START"}, **late(1, "FLAT")}
    spec = spec_of(stations=(1,), rule="FIFO", features=features)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A30 due=30
        RELEASE at=0 name=bbb prio=5 route=A1 due=24
        RELEASE at=1 name=ccc prio=5 route=A1 due=24
        RELEASE at=1 name=ddd prio=5 route=A1 due=24
    """)
    # At the start of 25, the jobs created at 0 expire first: aaa stays on its machine and bbb is cancelled. Then the
    # jobs due at 24 that have not terminated become late, in creation order: ccc and ddd, not bbb. Tardiness: bbb
    # 25 − 24, ccc and ddd 26 − 24, aaa 30 − 30.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A",
        "25 EXPIRED aaa", "25 EXPIRED bbb", "25 CANCELLED bbb", "25 LATE ccc", "25 LATE ddd",
        "26 EXPIRED ccc", "26 CANCELLED ccc", "26 EXPIRED ddd", "26 CANCELLED ddd",
        "30 FINISH aaa A1", "30 CANCELLED aaa",
        "END 30", "JOB aaa CANCELLED 30 30 0 0", "JOB bbb CANCELLED 25 0 25 1", "JOB ccc CANCELLED 26 0 25 2",
        "JOB ddd CANCELLED 26 0 25 2", "MACHINE A1 30 1",
    ]


def test_lateboost_smoke_and_witnesses():
    smoke(["lateboost"], n_specs=8, n_workloads=10)
    smoke(["lateboost", "split", "join", "maxflow", "shifts", "cadence", "replace", "cancel"], n_specs=8,
          n_workloads=10, seed=3)
    found = witnessed_changes("lateboost", n_specs=10)
    assert found.get("add", 0) >= 9, found
