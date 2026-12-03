"""Lookahead: clear jobs first, the job itself left out of the count at its own station, jobs without a next
operation (both values of `final`), and clear jobs before hot ones, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_clear_job_comes_first():
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", features={"lookahead": {"limit": 1, "final": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B4
        RELEASE at=0 name=bbb prio=5 route=B3
        RELEASE at=0 name=ccc prio=5 route=A1,B1
        RELEASE at=0 name=ddd prio=5 route=A1,C1
    """)
    # When A is served at 0, B's queue holds aaa and bbb, so ccc is not clear; C's queue is empty, so ddd is clear
    # and starts first. At 4 neither bbb nor ccc has a next operation, so neither is clear: FIFO order.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START ddd A1", "0 START aaa B1",
        "1 FINISH ddd A1", "1 QUEUE ddd C", "1 START ccc A1", "1 START ddd C1",
        "2 FINISH ccc A1", "2 QUEUE ccc B", "2 FINISH ddd C1", "2 DONE ddd",
        "4 FINISH aaa B1", "4 DONE aaa", "4 START bbb B1",
        "7 FINISH bbb B1", "7 DONE bbb", "7 START ccc B1",
        "8 FINISH ccc B1", "8 DONE ccc",
        "END 8", "JOB aaa DONE 4 4 0", "JOB bbb DONE 7 3 4", "JOB ccc DONE 8 2 6", "JOB ddd DONE 2 2 0",
        "MACHINE A1 2 2", "MACHINE B1 8 3", "MACHINE C1 1 1",
    ]


def test_the_job_itself_is_not_counted_at_its_own_station():
    spec = spec_of(stations=(1,), rule="FIFO", features={"lookahead": {"limit": 2, "final": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A2
        RELEASE at=0 name=bbb prio=5 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1,A1
    """)
    # At 0, A's queue holds aaa and bbb besides ccc: 2 jobs, not fewer than 2. At 2 it holds only bbb besides ccc, so
    # ccc is clear and starts before bbb. At 3 ccc is back for its last operation, has no next operation and is not
    # clear: bbb starts first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START ccc A1",
        "3 FINISH ccc A1", "3 QUEUE ccc A", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 START ccc A1",
        "5 FINISH ccc A1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 2 2 0", "JOB bbb DONE 4 1 3", "JOB ccc DONE 5 2 3", "MACHINE A1 5 4",
    ]


WORKLOAD_FINAL = """
    RELEASE at=0 name=aaa prio=5 route=B3
    RELEASE at=0 name=bbb prio=5 route=A1,B1
    RELEASE at=0 name=ccc prio=5 route=A1
"""


def test_a_job_without_a_next_operation_is_clear_with_final():
    spec = spec_of(stations=(1, 1), rule="FIFO", features={"lookahead": {"limit": 1, "final": True}})
    out = run(spec, WORKLOAD_FINAL)
    # At 0 B's queue holds aaa, so bbb is not clear, and ccc, without a next operation, is: ccc starts first. At 1
    # aaa is on B1 and B's queue is empty, so bbb is clear.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START ccc A1", "0 START aaa B1",
        "1 FINISH ccc A1", "1 DONE ccc", "1 START bbb A1",
        "2 FINISH bbb A1", "2 QUEUE bbb B",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 2 2", "JOB ccc DONE 1 1 0", "MACHINE A1 2 2",
        "MACHINE B1 4 2",
    ]
    # Without final, neither bbb nor ccc is clear at 0, and bbb starts first in FIFO order.
    spec = spec_of(stations=(1, 1), rule="FIFO", features={"lookahead": {"limit": 1, "final": False}})
    assert run(spec, WORKLOAD_FINAL)[6:8] == ["0 START bbb A1", "0 START aaa B1"]


def test_clear_job_comes_before_a_hot_job():
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", features={"hotlots": {"preempt": False, "victim": "URGENCY"},
                                                              "lookahead": {"limit": 1, "final": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B3
        RELEASE at=0 name=bbb prio=5 route=A1,B1 hot=1
        RELEASE at=0 name=ccc prio=5 route=A1,C1
    """)
    # At 0 the hot bbb comes first by Hot lots, but B's queue holds aaa, so bbb is not clear, while ccc is (C's queue
    # is empty): ccc starts first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START ccc A1", "0 START aaa B1",
        "1 FINISH ccc A1", "1 QUEUE ccc C", "1 START bbb A1", "1 START ccc C1",
        "2 FINISH bbb A1", "2 QUEUE bbb B", "2 FINISH ccc C1", "2 DONE ccc",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START bbb B1",
        "4 FINISH bbb B1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 3 3 0", "JOB bbb DONE 4 2 2", "JOB ccc DONE 2 2 0", "MACHINE A1 2 2",
        "MACHINE B1 4 2", "MACHINE C1 1 1",
    ]


def test_clear_job_comes_before_a_starving_job():
    spec = spec_of(stations=(1, 1, 1), rule="FIFO", features={"starvation": {"limit": 6, "order": "RULE"},
                                                              "lookahead": {"limit": 1, "final": False}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A6
        RELEASE at=0 name=bbb prio=5 route=A1,B1
        RELEASE at=0 name=zzz prio=5 route=B8
        RELEASE at=0 name=yyy prio=5 route=B1
        RELEASE at=5 name=ccc prio=5 route=A1,C1
    """)
    # At 6 bbb starves (stay 6) and comes first by Starvation, but B's queue holds yyy, so bbb is not clear; ccc is
    # (C's queue is empty) and starts first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE zzz", "0 QUEUE zzz B",
        "0 RELEASE yyy", "0 QUEUE yyy B", "0 START aaa A1", "0 START zzz B1",
        "5 RELEASE ccc", "5 QUEUE ccc A",
        "6 FINISH aaa A1", "6 DONE aaa", "6 START ccc A1",
        "7 FINISH ccc A1", "7 QUEUE ccc C", "7 START bbb A1", "7 START ccc C1",
        "8 FINISH bbb A1", "8 QUEUE bbb B", "8 FINISH zzz B1", "8 DONE zzz", "8 FINISH ccc C1", "8 DONE ccc",
        "8 START yyy B1",
        "9 FINISH yyy B1", "9 DONE yyy", "9 START bbb B1",
        "10 FINISH bbb B1", "10 DONE bbb",
        "END 10", "JOB aaa DONE 6 6 0", "JOB bbb DONE 10 2 8", "JOB zzz DONE 8 8 0", "JOB yyy DONE 9 1 8",
        "JOB ccc DONE 8 2 1", "MACHINE A1 8 3", "MACHINE B1 10 3", "MACHINE C1 1 1",
    ]


def test_lookahead_smoke_and_witnesses():
    smoke(["lookahead", "hold", "buffers", "alternates", "reroute", "kanban", "transport", "inspection", "split"],
          n_specs=12, n_workloads=12, seed=6)
    found = witnessed_changes("lookahead", n_specs=10)
    assert found.get("add", 0) >= 7, found
    for key in ("A queued job is", "A job without a next operation is"):
        assert found.get(key, 0) >= 4, (key, found)
