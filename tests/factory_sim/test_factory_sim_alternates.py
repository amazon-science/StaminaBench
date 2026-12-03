"""Alternates on hand-checked workloads: a job that moves to the alternate of a station with a longer queue, with or
without the extra tick, a move to an alternate that takes time, and an alternate whose buffer has no room."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A2
    RELEASE at=0 name=ccc prio=5 route=A2
"""


def test_job_moves_to_the_alternate_with_one_more_tick():
    spec = spec_of(stations=(1, 1), features={"alternates": {"alt": ["B", "A"], "extra": True}})
    # bbb finds 1 job in the queue of A and none in that of B: it moves to B, where its operation has 2 + 1 ticks.
    # ccc finds 1 job in each queue and stays at A.
    assert run(spec, WORKLOAD) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 ALTERNATE bbb B", "0 QUEUE bbb B", "0 RELEASE ccc",
        "0 QUEUE ccc A", "0 START aaa A1", "0 START bbb B1",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START ccc A1",
        "3 FINISH bbb B1", "3 DONE bbb",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 3 0", "JOB ccc DONE 4 2 2", "MACHINE A1 4 2",
        "MACHINE B1 3 1",
    ]


def test_job_moves_to_the_alternate_with_the_ticks_of_its_step():
    spec = spec_of(stations=(1, 1), features={"alternates": {"alt": ["B", "A"], "extra": False}})
    assert run(spec, WORKLOAD) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 ALTERNATE bbb B", "0 QUEUE bbb B", "0 RELEASE ccc",
        "0 QUEUE ccc A", "0 START aaa A1", "0 START bbb B1",
        "2 FINISH aaa A1", "2 DONE aaa", "2 FINISH bbb B1", "2 DONE bbb", "2 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 2 2 0", "JOB ccc DONE 4 2 2", "MACHINE A1 4 2",
        "MACHINE B1 2 1",
    ]


def test_move_to_an_alternate_takes_the_transfer():
    spec = spec_of(stations=(1, 1), transfer=1, features={"alternates": {"alt": ["B", "A"], "extra": True}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B3
        RELEASE at=0 name=bbb prio=5 route=B1,A1
        RELEASE at=0 name=ccc prio=5 route=A4
    """)
    # 0: bbb is sent from B to A (B holds aaa, A nothing) with 2 ticks. 2: bbb goes on to A, whose queue holds ccc
    # while that of B is empty: it moves to B instead, with 2 ticks, and this move from A takes 1 tick.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 ALTERNATE bbb A", "0 QUEUE bbb A", "0 RELEASE ccc",
        "0 QUEUE ccc A", "0 START bbb A1", "0 START aaa B1",
        "2 FINISH bbb A1", "2 ALTERNATE bbb B", "2 WAIT bbb MOVE", "2 START ccc A1",
        "3 FINISH aaa B1", "3 DONE aaa", "3 WAKE bbb", "3 QUEUE bbb B", "3 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb",
        "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 3 3 0", "JOB bbb DONE 5 4 0", "JOB ccc DONE 6 4 2", "MACHINE A1 6 2",
        "MACHINE B1 5 2",
    ]


def test_alternate_without_room_and_no_second_comparison():
    spec = spec_of(stations=(1, 1), features={"buffers": {"caps": [3, 1], "order": "FIFO"},
                                              "alternates": {"alt": ["B", "A"], "extra": True}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B2
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=0 name=ccc prio=5 route=A1
        RELEASE at=0 name=ddd prio=5 route=B1
        RELEASE at=0 name=eee prio=5 route=A1
    """)
    # 0: eee finds 2 jobs at A and 1 at B: it moves to B (2 ticks there), which is full, so it is blocked for B
    # behind ddd. 3: eee is unblocked into B, although the queue of A is empty by then: the queues are not compared
    # again.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 BLOCKED ddd B", "0 RELEASE eee", "0 ALTERNATE eee B", "0 BLOCKED eee B",
        "0 START bbb A1", "0 START aaa B1",
        "1 UNBLOCKED ddd", "1 QUEUE ddd B",
        "2 FINISH bbb A1", "2 DONE bbb", "2 FINISH aaa B1", "2 DONE aaa", "2 START ccc A1", "2 START ddd B1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 FINISH ddd B1", "3 DONE ddd", "3 UNBLOCKED eee", "3 QUEUE eee B",
        "3 START eee B1",
        "5 FINISH eee B1", "5 DONE eee",
        "END 5", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 2 2 0 0", "JOB ccc DONE 3 1 2 0", "JOB ddd DONE 3 1 1 1",
        "JOB eee DONE 5 2 0 3", "MACHINE A1 3 2", "MACHINE B1 5 3", "BUFFER A 0 0", "BUFFER B 2 0",
    ]


def test_alternates_smoke_and_witnesses():
    smoke(["alternates"], n_specs=8, n_workloads=10)
    smoke(["alternates", "fixtures", "cancel", "setups", "buffers", "transport"], n_specs=8, n_workloads=10, seed=6)
    found = witnessed_changes("alternates", n_specs=8)
    assert found.get("add", 0) >= 7, found
    assert sum(n for key, n in found.items() if key.startswith("The alternate of station")) >= 5, found
