"""The rule SLACK on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

DUEDATES = {"ties": "QUEUE", "preempt": False}


def test_slack_reads_work_remaining_and_puts_jobs_without_due_date_last():
    spec = spec_of(stations=(1, 1), rule="SLACK", features={"duedates": DUEDATES, "slack": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1 due=10
        RELEASE at=0 name=bbb prio=5 route=A1,B5 due=12
        RELEASE at=0 name=ccc prio=5 route=A2
        RELEASE at=0 name=ddd prio=5 route=A2 due=3
        RELEASE at=1 name=eee prio=5 route=A3 due=2
    """)
    # Slack d − t − w at 0: aaa 10 − 1 = 9, bbb 12 − 6 = 6, ddd 3 − 2 = 1, ccc has no due date: ddd starts. At 2:
    # aaa 7, bbb 4, eee 2 − 2 − 3 = −3: eee starts. At 5: bbb 12 − 5 − 6 = 1 comes before aaa 10 − 5 − 1 = 4,
    # although its due date is later, as its later operation B5 counts. ccc goes last. eee's tardiness is 5 − 2 = 3.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START ddd A1",
        "1 RELEASE eee", "1 QUEUE eee A",
        "2 FINISH ddd A1", "2 DONE ddd", "2 START eee A1",
        "5 FINISH eee A1", "5 DONE eee", "5 START bbb A1",
        "6 FINISH bbb A1", "6 QUEUE bbb B", "6 START aaa A1", "6 START bbb B1",
        "7 FINISH aaa A1", "7 DONE aaa", "7 START ccc A1",
        "9 FINISH ccc A1", "9 DONE ccc",
        "11 FINISH bbb B1", "11 DONE bbb",
        "END 11", "JOB aaa DONE 7 1 6 0", "JOB bbb DONE 11 6 5 0", "JOB ccc DONE 9 2 7 -", "JOB ddd DONE 2 2 0 0",
        "JOB eee DONE 5 3 1 3", "MACHINE A1 9 5", "MACHINE B1 5 1",
    ]


def test_slack_jobs_without_due_date_by_creation():
    spec = spec_of(stations=(1, 1), rule="SLACK", ties="CREATION", features={"duedates": DUEDATES, "slack": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B2,A1
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=1 name=ccc prio=5 route=A1
        RELEASE at=1 name=ddd prio=5 route=A1 due=9
        RELEASE at=1 name=eee prio=5 route=B1,A2 due=11
    """)
    # bbb holds A1 until 2. At 2 the queue of A holds ccc and ddd (queued at 1) and aaa (queued at 2 after B2):
    # ddd has the slack 9 − 2 − 1 = 6 and starts. At 3, eee (11 − 3 − 2 = 6) joins the queue and starts. At 5, aaa
    # and ccc have no due date and rank equal: aaa was created first and starts first, although ccc is ahead of it
    # in queue order.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START bbb A1", "0 START aaa B1",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A", "1 RELEASE eee", "1 QUEUE eee B",
        "2 FINISH bbb A1", "2 DONE bbb", "2 FINISH aaa B1", "2 QUEUE aaa A", "2 START ddd A1", "2 START eee B1",
        "3 FINISH ddd A1", "3 DONE ddd", "3 FINISH eee B1", "3 QUEUE eee A", "3 START eee A1",
        "5 FINISH eee A1", "5 DONE eee", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa", "6 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc",
        "END 7", "JOB aaa DONE 6 3 3 -", "JOB bbb DONE 2 2 0 -", "JOB ccc DONE 7 1 5 -", "JOB ddd DONE 3 1 1 0",
        "JOB eee DONE 5 3 1 0", "MACHINE A1 7 5", "MACHINE B1 3 2",
    ]


def test_slack_smoke_and_witnesses():
    smoke(["slack"], n_specs=10, n_workloads=10)
    smoke(["slack", "critratio", "workrules", "lotsize", "alternates", "inspection", "split", "replace"], n_specs=10,
          n_workloads=10)
    found = witnessed_changes("slack", n_specs=8)
    assert found.get("add", 0) >= 7, found
