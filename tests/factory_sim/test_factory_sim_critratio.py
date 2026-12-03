"""The rule CR on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

DUEDATES = {"ties": "QUEUE", "preempt": False}


def test_cr_equal_ratios_negative_ratios_and_no_due_date():
    spec = spec_of(stations=(1,), rule="CR", features={"duedates": DUEDATES, "critratio": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2 due=8
        RELEASE at=0 name=ccc prio=5 route=A1 due=4
        RELEASE at=0 name=ddd prio=5 route=A2
        RELEASE at=1 name=fff prio=5 route=A3 due=1
        RELEASE at=1 name=eee prio=5 route=A1 due=1
    """)
    # At 0: aaa 8 / 2 and ccc 4 / 1 are equal (8 × 1 = 4 × 2) and keep their queue order: aaa starts. At 2: ccc
    # (4 − 2) / 1 = 2, fff (1 − 2) / 3, eee (1 − 2) / 1; eee is the smallest, as −1 × 3 < −1 × 1, then fff, then
    # ccc. At 3: fff (−2) / 3 before ccc 1 / 1. ddd has no due date and goes last. Tardiness: eee 3 − 1, fff 6 − 1,
    # ccc 7 − 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE ccc", "0 QUEUE ccc A", "0 RELEASE ddd", "0 QUEUE ddd A",
        "0 START aaa A1",
        "1 RELEASE fff", "1 QUEUE fff A", "1 RELEASE eee", "1 QUEUE eee A",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START eee A1",
        "3 FINISH eee A1", "3 DONE eee", "3 START fff A1",
        "6 FINISH fff A1", "6 DONE fff", "6 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc", "7 START ddd A1",
        "9 FINISH ddd A1", "9 DONE ddd",
        "END 9", "JOB aaa DONE 2 2 0 0", "JOB ccc DONE 7 1 6 3", "JOB ddd DONE 9 2 7 -", "JOB fff DONE 6 3 2 5",
        "JOB eee DONE 3 1 1 2", "MACHINE A1 9 5",
    ]


def test_cr_counts_later_operations():
    spec = spec_of(stations=(1, 1), rule="CR", features={"duedates": DUEDATES, "critratio": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=5 route=A1 due=7
        RELEASE at=0 name=ccc prio=5 route=A1,B4 due=13
    """)
    # At 0, bbb has the ratio 7 / 1 and ccc 13 / 5, as its later operation B4 counts: ccc is smaller, as
    # 13 × 1 < 7 × 5, and starts although its due date is later. At 1, bbb starts before aaa, which has no due date.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START ccc A1",
        "1 FINISH ccc A1", "1 QUEUE ccc B", "1 START bbb A1", "1 START ccc B1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa", "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 5 3 2 -", "JOB bbb DONE 2 1 1 0", "JOB ccc DONE 5 5 0 0",
        "MACHINE A1 5 3", "MACHINE B1 4 1",
    ]


def test_critratio_smoke_and_witnesses():
    smoke(["critratio"], n_specs=10, n_workloads=10)
    smoke(["critratio", "workrules", "lotsize", "alternates", "inspection", "split", "replace"], n_specs=10,
          n_workloads=10)
    found = witnessed_changes("critratio", n_specs=8)
    assert found.get("add", 0) >= 7, found
