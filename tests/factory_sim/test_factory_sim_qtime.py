"""Queue-time limits on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_scrap_at_the_end_of_the_completion_step():
    spec = spec_of(stations=(1, 1), features={"qtime": {"limit": 5, "mode": "SCRAP"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A6
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=B6
        RELEASE at=0 name=ddd prio=5 route=B1
        RELEASE at=1 name=eee prio=5 route=A1
    """)
    # bbb and ddd queue at 0 and reach the queue age 5 at 5: the check takes A's queue, then B's. eee queues at 1 and
    # is 5 at 6: the check comes after the completion step, so it is scrapped although A1 was freed in that step.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 RELEASE ddd", "0 QUEUE ddd B", "0 START aaa A1", "0 START ccc B1",
        "1 RELEASE eee", "1 QUEUE eee A",
        "5 QTIME bbb A", "5 SCRAPPED bbb", "5 QTIME ddd B", "5 SCRAPPED ddd",
        "6 FINISH aaa A1", "6 DONE aaa", "6 FINISH ccc B1", "6 DONE ccc", "6 QTIME eee A", "6 SCRAPPED eee",
        "END 6", "JOB aaa DONE 6 6 0 0", "JOB bbb SCRAPPED 5 0 5 1", "JOB ccc DONE 6 6 0 0",
        "JOB ddd SCRAPPED 5 0 5 1", "JOB eee SCRAPPED 6 0 5 1", "MACHINE A1 6 1", "MACHINE B1 6 1",
    ]


def test_expedite_moves_to_the_head_and_holds_the_machine():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH",
                   features={"qtime": {"limit": 5, "mode": "EXPEDITE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A9
        RELEASE at=0 name=bbb prio=2 route=A1
        RELEASE at=0 name=ccc prio=3 route=A1
        RELEASE at=1 name=ddd prio=4 route=A1
    """)
    # At 5, bbb and ccc are overdue and get priority 9. bbb, first among equals in queue order, preempts aaa (5);
    # ccc (9) cannot preempt bbb, which stays expedited on the machine. At 6 ddd is overdue and moves to the head,
    # ahead of ccc: both are 9, so ddd starts first. ccc is not overdue again, as it did not enter a queue since.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 RELEASE ddd", "1 QUEUE ddd A",
        "5 QTIME bbb A", "5 QTIME ccc A", "5 PREEMPT aaa A1", "5 QUEUE aaa A", "5 START bbb A1",
        "6 FINISH bbb A1", "6 DONE bbb", "6 QTIME ddd A", "6 START ddd A1",
        "7 FINISH ddd A1", "7 DONE ddd", "7 START ccc A1",
        "8 FINISH ccc A1", "8 DONE ccc", "8 START aaa A1",
        "12 FINISH aaa A1", "12 DONE aaa",
        "END 12", "JOB aaa DONE 12 9 3 0", "JOB bbb DONE 6 1 5 1", "JOB ccc DONE 8 1 7 1", "JOB ddd DONE 7 1 5 1",
        "MACHINE A1 12 5",
    ]


def test_expedited_job_keeps_its_priority_when_rerouted():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False,
                   features={"reroute": {"mode": "NOW"}, "qtime": {"limit": 5, "mode": "EXPEDITE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A8
        RELEASE at=0 name=bbb prio=1 route=A1
        RELEASE at=0 name=ccc prio=5 route=B9
        RELEASE at=6 name=eee prio=4 route=B1
        REROUTE at=6 name=bbb route=B1
    """)
    # bbb is overdue at 5. Rerouted at 6, it leaves A's queue and, having started no operation, enters B's at once,
    # behind eee. It is still expedited (9), so it starts before eee (4) when B1 is free at 9.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "5 QTIME bbb A",
        "6 RELEASE eee", "6 QUEUE eee B", "6 REROUTE bbb", "6 QUEUE bbb B",
        "8 FINISH aaa A1", "8 DONE aaa",
        "9 FINISH ccc B1", "9 DONE ccc", "9 START bbb B1",
        "10 FINISH bbb B1", "10 DONE bbb", "10 START eee B1",
        "11 FINISH eee B1", "11 DONE eee",
        "END 11", "JOB aaa DONE 8 8 0 0", "JOB bbb DONE 10 1 9 1", "JOB ccc DONE 9 9 0 0", "JOB eee DONE 11 1 4 0",
        "MACHINE A1 8 1", "MACHINE B1 11 3",
    ]


def test_a_job_in_a_setup_is_not_checked_and_the_replacement_queues_anew():
    spec = spec_of(stations=(1,), features={"replace": {"route": "REST", "queue": "TAIL"},
                                            "qtime": {"limit": 5, "mode": "SCRAP"},
                                            "setups": {"ticks": 3, "first": True}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A4 fam=1
        RELEASE at=0 name=bbb prio=5 route=A1 fam=2
    """)
    # aaa is on A1 from 0 to 7, three ticks of setup and four of work: it is never checked. bbb is overdue at 5 and
    # replaced by bbbr (route A1, family 2), whose queue age starts at 5; it starts at 7 with a setup for family 2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1", "0 SETUP A1 1",
        "5 QTIME bbb A", "5 SCRAPPED bbb", "5 REPLACE bbb bbbr", "5 QUEUE bbbr A",
        "7 FINISH aaa A1", "7 DONE aaa", "7 START bbbr A1", "7 SETUP A1 2",
        "11 FINISH bbbr A1", "11 DONE bbbr",
        "END 11", "JOB aaa DONE 7 4 0 0", "JOB bbb SCRAPPED 5 0 5 1", "JOB bbbr DONE 11 1 2 0",
        "MACHINE A1 5 2", "SETUPS A1 2 2",
    ]


def test_qtime_smoke_and_witnesses():
    smoke(["qtime", "inspection", "replace", "reroute", "fixtures", "cancel", "setups"], n_specs=20, n_workloads=15)
    found = witnessed_changes("qtime", n_specs=8)
    assert found.get("add", 0) >= 7, found
    for key in ("A job that is overdue in its queue is", "The queue-time limit is"):
        assert found.get(key, 0) >= 6, (key, found)
