"""Starvation: a job whose queue stay reaches the limit comes first, the two orders among starving jobs, a queue stay
that starts again when a preempted job enters its queue again, and starving jobs before hot ones, on hand-checked
workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

STARVATION = {"limit": 6, "order": "LONGEST"}


def test_starving_job_comes_first_under_spt():
    spec = spec_of(stations=(1,), rule="SPT", features={"starvation": STARVATION})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A5
        RELEASE at=1 name=bbb prio=5 route=A4
        RELEASE at=2 name=ccc prio=5 route=A1
        RELEASE at=5 name=ddd prio=5 route=A1
        RELEASE at=7 name=eee prio=5 route=A1
    """)
    # bbb enters at 1. At 5 and 6 its queue stay is 4 and 5, so SPT starts the shorter ccc and ddd. At 7 its stay is
    # 7 - 1 = 6: it starves and starts before eee, which SPT puts first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A",
        "2 RELEASE ccc", "2 QUEUE ccc A",
        "5 FINISH aaa A1", "5 DONE aaa", "5 RELEASE ddd", "5 QUEUE ddd A", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc", "6 START ddd A1",
        "7 FINISH ddd A1", "7 DONE ddd", "7 RELEASE eee", "7 QUEUE eee A", "7 START bbb A1",
        "11 FINISH bbb A1", "11 DONE bbb", "11 START eee A1",
        "12 FINISH eee A1", "12 DONE eee",
        "END 12", "JOB aaa DONE 5 5 0", "JOB bbb DONE 11 4 6", "JOB ccc DONE 6 1 3", "JOB ddd DONE 7 1 1",
        "JOB eee DONE 12 1 4", "MACHINE A1 12 5",
    ]


WORKLOAD_TWO_ORDERS = """
    RELEASE at=0 name=aaa prio=5 route=A8
    RELEASE at=0 name=bbb prio=2 route=A1
    RELEASE at=1 name=ccc prio=4 route=A1
    RELEASE at=1 name=ddd prio=9 route=A1
"""


def test_longest_stay_first_among_starving_jobs():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, urgent="HIGH",
                   features={"starvation": STARVATION})
    out = run(spec, WORKLOAD_TWO_ORDERS)
    # At 8 all three starve (stays 8, 7, 7). bbb entered first and starts; ddd and ccc have equal stays and keep their
    # PRIORITY order: ddd, then ccc.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A",
        "8 FINISH aaa A1", "8 DONE aaa", "8 START bbb A1",
        "9 FINISH bbb A1", "9 DONE bbb", "9 START ddd A1",
        "10 FINISH ddd A1", "10 DONE ddd", "10 START ccc A1",
        "11 FINISH ccc A1", "11 DONE ccc",
        "END 11", "JOB aaa DONE 8 8 0", "JOB bbb DONE 9 1 8", "JOB ccc DONE 11 1 9", "JOB ddd DONE 10 1 8",
        "MACHINE A1 11 4",
    ]


def test_rule_order_among_starving_jobs():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, urgent="HIGH",
                   features={"starvation": {"limit": 6, "order": "RULE"}})
    out = run(spec, WORKLOAD_TWO_ORDERS)
    # All three starve at 8 and keep their PRIORITY order: ddd, ccc, bbb.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 RELEASE ddd", "1 QUEUE ddd A",
        "8 FINISH aaa A1", "8 DONE aaa", "8 START ddd A1",
        "9 FINISH ddd A1", "9 DONE ddd", "9 START ccc A1",
        "10 FINISH ccc A1", "10 DONE ccc", "10 START bbb A1",
        "11 FINISH bbb A1", "11 DONE bbb",
        "END 11", "JOB aaa DONE 8 8 0", "JOB bbb DONE 11 1 10", "JOB ccc DONE 10 1 8", "JOB ddd DONE 9 1 7",
        "MACHINE A1 11 4",
    ]


def test_a_preempted_job_stays_from_its_new_queue_event():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="HIGH", preempted_to="TAIL", resume=True,
                   features={"starvation": STARVATION})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=1 route=A1
        RELEASE at=1 name=ccc prio=9 route=A5
    """)
    # ccc preempts aaa at 1, so aaa's last QUEUE event is at 1. At 6 bbb's stay is 6 and it starves, aaa's is 5: bbb
    # comes first and starts. The dispatch step goes on: aaa, now first, is more urgent than bbb and preempts it by
    # PRIORITY, and bbb enters its queue again with a stay of 0. Had aaa's stay counted from 0, both would starve
    # with equal stays and aaa would start first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 RELEASE ccc", "1 QUEUE ccc A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc", "6 START bbb A1", "6 PREEMPT bbb A1", "6 QUEUE bbb A", "6 START aaa A1",
        "8 FINISH aaa A1", "8 DONE aaa", "8 START bbb A1",
        "9 FINISH bbb A1", "9 DONE bbb",
        "END 9", "JOB aaa DONE 8 3 5", "JOB bbb DONE 9 1 8", "JOB ccc DONE 6 5 0", "MACHINE A1 9 5",
    ]


WORKLOAD_HOT = """
    RELEASE at=0 name=aaa prio=5 route=A6
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=5 name=ccc prio=5 route=A1 hot=1
"""


def test_starving_job_comes_before_a_hot_job():
    spec = spec_of(stations=(1,), rule="FIFO", features={"hotlots": {"preempt": False, "victim": "URGENCY"},
                                                         "starvation": {"limit": 6, "order": "RULE"}})
    out = run(spec, WORKLOAD_HOT)
    # At 6 the hot ccc comes before bbb, but bbb's stay is 6, so bbb starves and comes first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "5 RELEASE ccc", "5 QUEUE ccc A",
        "6 FINISH aaa A1", "6 DONE aaa", "6 START bbb A1",
        "7 FINISH bbb A1", "7 DONE bbb", "7 START ccc A1",
        "8 FINISH ccc A1", "8 DONE ccc",
        "END 8", "JOB aaa DONE 6 6 0", "JOB bbb DONE 7 1 6", "JOB ccc DONE 8 1 2", "MACHINE A1 8 3",
    ]
    # With a limit of 7, bbb does not starve at 6, and the hot ccc starts first.
    spec = spec_of(stations=(1,), rule="FIFO", features={"hotlots": {"preempt": False, "victim": "URGENCY"},
                                                         "starvation": {"limit": 7, "order": "RULE"}})
    assert run(spec, WORKLOAD_HOT)[7:11] == ["6 FINISH aaa A1", "6 DONE aaa", "6 START ccc A1", "7 FINISH ccc A1"]


def test_starvation_smoke_and_witnesses():
    smoke(["starvation", "hold", "expedite", "qtime", "breakdowns", "recall", "tooling", "buffers"],
          n_specs=12, n_workloads=12, seed=5)
    found = witnessed_changes("starvation", n_specs=10)
    assert found.get("add", 0) >= 5, found
    for key in ("A queued job", "Starving jobs"):
        assert found.get(key, 0) >= 4, (key, found)
