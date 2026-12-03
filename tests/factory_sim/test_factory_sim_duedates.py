"""Due dates and the rule EDD: the order, jobs without a due date, urgent ties, preemption, the tardiness, and the
due dates of lots and replacements, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def duedates(preempt=False, ties="QUEUE"):
    return {"duedates": {"preempt": preempt, "ties": ties}}


def test_edd_order_and_tardiness():
    spec = spec_of(stations=(1,), rule="EDD", features=duedates())
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2 due=10
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=0 name=ccc prio=5 route=A2 due=3
    """)
    # ccc (3) comes before aaa (10), and bbb, without a due date, last. Tardiness: ccc ends at 2, before 3: 0; aaa at
    # 4: 0; bbb has none.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb",
        "END 6", "JOB aaa DONE 4 2 2 0", "JOB bbb DONE 6 2 4 -", "JOB ccc DONE 2 2 0 0", "MACHINE A1 6 3",
    ]


PREEMPT = """
    RELEASE at=0 name=aaa prio=5 route=A3 due=20
    RELEASE at=1 name=bbb prio=5 route=A1 due=8
    RELEASE at=1 name=ccc prio=7 route=A1 due=8
    RELEASE at=1 name=ddd prio=9 route=A1
"""


def test_edd_preempts_and_breaks_ties_by_urgency():
    spec = spec_of(stations=(1,), rule="EDD", preempted_to="TAIL", resume=False,
                   features=duedates(preempt=True, ties="URGENT"))
    # At 1, bbb and ccc are due at 8 and ccc, more urgent, comes first; ddd, without a due date, last. ccc (8) has an
    # earlier due date than aaa (20) on A1 and preempts it; aaa loses its progress. Then bbb (8) does not preempt
    # ccc (8). aaa (20) comes before ddd, which has no due date. Tardiness: aaa 6 − 20 < 0: 0.
    assert run(spec, PREEMPT) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A", "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A",
        "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 DONE ccc", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa", "6 START ddd A1",
        "7 FINISH ddd A1", "7 DONE ddd",
        "END 7", "JOB aaa DONE 6 4 2 0", "JOB bbb DONE 3 1 1 0", "JOB ccc DONE 2 1 0 0", "JOB ddd DONE 7 1 5 -",
        "MACHINE A1 7 5",
    ]
    # Without preemption and with the queue order among equal due dates: aaa ends at 3, then bbb before ccc.
    plain = spec_of(stations=(1,), rule="EDD", features=duedates(preempt=False, ties="QUEUE"))
    assert run(plain, PREEMPT)[9:] == [
        "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc", "5 START ddd A1",
        "6 FINISH ddd A1", "6 DONE ddd",
        "END 6", "JOB aaa DONE 3 3 0 0", "JOB bbb DONE 4 1 2 0", "JOB ccc DONE 5 1 3 0", "JOB ddd DONE 6 1 4 -",
        "MACHINE A1 6 4",
    ]


def test_a_job_without_a_due_date_never_preempts_and_is_preempted():
    spec = spec_of(stations=(1,), rule="EDD", features=duedates(preempt=True))
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=1 name=bbb prio=5 route=A1
        RELEASE at=2 name=ccc prio=5 route=A1 due=50
    """)
    # bbb has no due date, as aaa, and does not preempt it. ccc has one and preempts aaa, which keeps its progress
    # (1 tick left) and enters the queue at its tail, after bbb. Tardiness: ccc 3 − 50 < 0: 0.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A",
        "2 RELEASE ccc", "2 QUEUE ccc A", "2 PREEMPT aaa A1", "2 QUEUE aaa A", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2 -", "JOB bbb DONE 4 1 2 -", "JOB ccc DONE 3 1 0 0", "MACHINE A1 5 4",
    ]


def test_lots_take_the_due_date_and_replacements_have_none():
    features = {"split": {"first": "JOB", "prio": "SAME", "queue": "TAIL"},
                "replace": {"queue": "TAIL", "route": "WHOLE"}, "cancel": {"mode": "NOW"}, **duedates()}
    spec = spec_of(stations=(1, 1), rule="EDD", features=features)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B2 due=2
        RELEASE at=0 name=bbb prio=5 route=A3 due=9
        RELEASE at=0 name=ccc prio=5 route=B1 due=30
        CANCEL at=1 name=bbb
        RELEASE at=1 name=ddd prio=5 route=A1 due=40
    """)
    # aaa splits at 1, and aaa.1 gets its due date 2: they keep their queue order at B. bbb is cancelled at 1 and
    # replaced by bbbr, which has no due date, so ddd (40) starts before it. Tardiness: aaa 3 − 2, aaa.1 5 − 2, bbb
    # is cancelled at 1, before 9: 0; bbbr has none.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa B", "1 QUEUE aaa.1 B", "1 FINISH ccc B1", "1 DONE ccc",
        "1 CANCELLED bbb", "1 REPLACE bbb bbbr", "1 QUEUE bbbr A", "1 RELEASE ddd", "1 QUEUE ddd A",
        "1 START ddd A1", "1 START aaa B1",
        "2 FINISH ddd A1", "2 DONE ddd", "2 START bbbr A1",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START aaa.1 B1",
        "5 FINISH bbbr A1", "5 DONE bbbr", "5 FINISH aaa.1 B1", "5 DONE aaa.1",
        "END 5", "JOB aaa DONE 3 3 0 1", "JOB bbb CANCELLED 1 0 1 0", "JOB ccc DONE 1 1 0 0",
        "JOB aaa.1 DONE 5 2 2 3", "JOB bbbr DONE 5 3 1 -", "JOB ddd DONE 2 1 0 0",
        "MACHINE A1 5 3", "MACHINE B1 5 3",
    ]


def test_duedates_smoke_and_witnesses():
    smoke(["duedates"], n_specs=8, n_workloads=10)
    smoke(["duedates", "split", "join", "replace", "cancel", "eligibility", "hold", "qtime"], n_specs=8,
          n_workloads=10, seed=3)
    found = witnessed_changes("duedates", n_specs=10)
    assert found.get("add", 0) >= 9, found
