"""Lot sizes: the ticks of an operation for a quantity (n + q - 1 or n x q), SPT on those ticks left, a preempted job
that loses its progress, and the quantities of the lots of a split and of a join, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

SPLIT = {"queue": "TAIL", "prio": "SAME", "first": "CHILDREN"}
WORKLOAD = """
    RELEASE at=0 name=aaa prio=5 route=A2 qty=3
    RELEASE at=0 name=bbb prio=5 route=A3
    RELEASE at=0 name=ccc prio=5 route=A1 qty=4
"""


def test_spt_on_ticks_left_by_quantity_add():
    spec = spec_of(stations=(1,), rule="SPT", features={"lotsize": {"mode": "ADD"}})
    out = run(spec, WORKLOAD)
    # n + q - 1: aaa gets 2 + 3 - 1 = 4 ticks left, bbb 3, ccc 1 + 4 - 1 = 4. SPT starts bbb at 0; at 3 aaa and ccc
    # tie at 4 and keep their queue order, so aaa runs 3..6 and ccc 7..10.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1",
        "7 FINISH aaa A1", "7 DONE aaa", "7 START ccc A1",
        "11 FINISH ccc A1", "11 DONE ccc",
        "END 11", "JOB aaa DONE 7 4 3 3", "JOB bbb DONE 3 3 0 1", "JOB ccc DONE 11 4 7 4", "MACHINE A1 11 3",
    ]


def test_spt_on_ticks_left_by_quantity_mul():
    spec = spec_of(stations=(1,), rule="SPT", features={"lotsize": {"mode": "MUL"}})
    out = run(spec, WORKLOAD)
    # n x q: aaa gets 2 x 3 = 6 ticks left, bbb 3, ccc 1 x 4 = 4: the order is bbb, ccc, aaa.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1",
        "7 FINISH ccc A1", "7 DONE ccc", "7 START aaa A1",
        "13 FINISH aaa A1", "13 DONE aaa",
        "END 13", "JOB aaa DONE 13 6 7 3", "JOB bbb DONE 3 3 0 1", "JOB ccc DONE 7 4 3 4", "MACHINE A1 13 3",
    ]


def test_preempted_job_gets_all_ticks_of_its_quantity_again():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, resume=False,
                   features={"lotsize": {"mode": "ADD"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=2 route=A2 qty=2
        RELEASE at=1 name=bbb prio=8 route=A1
    """)
    # aaa gets 2 + 2 - 1 = 3 ticks and is processed at 0. bbb preempts it at 1; aaa loses its progress and has all 3
    # ticks left again, so it runs 2, 3 and 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 RELEASE bbb", "1 QUEUE bbb A", "1 PREEMPT aaa A1", "1 QUEUE aaa A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 4 1 2", "JOB bbb DONE 2 1 0 1", "MACHINE A1 5 3",
    ]


def test_quantity_divided_among_the_lots_of_a_split():
    spec = spec_of(stations=(1, 1), features={"lotsize": {"mode": "ADD"}, "split": SPLIT})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S3,B2 qty=4
        RELEASE at=5 name=bbb prio=5 route=A1,S2,B1
    """)
    # aaa (4) takes 1 + 4 - 1 = 4 ticks at A. At S3, floor(4 / 3) = 1: each child gets 1 and aaa keeps
    # 4 - 2 x 1 = 2, so the children get 2 ticks of B2 and aaa 3. bbb (1) splits with floor(1 / 2) = 0: its child gets
    # 1, and bbb keeps 1 - 1 x 0 = 1; the children go on first, so bbb.1 is ahead of bbb at B.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "4 FINISH aaa A1", "4 SPLIT aaa aaa.1", "4 SPLIT aaa aaa.2", "4 QUEUE aaa.1 B", "4 QUEUE aaa.2 B",
        "4 QUEUE aaa B", "4 START aaa.1 B1",
        "5 RELEASE bbb", "5 QUEUE bbb A", "5 START bbb A1",
        "6 FINISH bbb A1", "6 SPLIT bbb bbb.1", "6 QUEUE bbb.1 B", "6 QUEUE bbb B", "6 FINISH aaa.1 B1",
        "6 DONE aaa.1", "6 START aaa.2 B1",
        "8 FINISH aaa.2 B1", "8 DONE aaa.2", "8 START aaa B1",
        "11 FINISH aaa B1", "11 DONE aaa", "11 START bbb.1 B1",
        "12 FINISH bbb.1 B1", "12 DONE bbb.1", "12 START bbb B1",
        "13 FINISH bbb B1", "13 DONE bbb",
        "END 13", "JOB aaa DONE 11 7 4 2", "JOB aaa.1 DONE 6 2 0 1", "JOB aaa.2 DONE 8 2 2 1",
        "JOB bbb DONE 13 2 6 1", "JOB bbb.1 DONE 12 1 5 1", "MACHINE A1 5 2", "MACHINE B1 9 5",
    ]


def test_join_sums_the_quantities():
    spec = spec_of(stations=(1, 1), features={"lotsize": {"mode": "MUL"}, "split": SPLIT, "join": {"late": "NONE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B1,J,A2 qty=3
    """)
    # A1 takes 1 x 3 = 3 ticks. At S2 the child gets floor(3 / 2) = 1 and aaa keeps 3 - 1 = 2: B1 takes 1 tick for
    # aaa.1 and 2 for aaa. aaa.1 waits at J from 4; aaa reaches J at 6, gets 2 + 1 = 3 and takes 2 x 3 = 6 ticks
    # of A2.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "3 FINISH aaa A1", "3 SPLIT aaa aaa.1", "3 QUEUE aaa.1 B", "3 QUEUE aaa B", "3 START aaa.1 B1",
        "4 FINISH aaa.1 B1", "4 WAIT aaa.1 JOIN", "4 START aaa B1",
        "6 FINISH aaa B1", "6 MERGED aaa.1", "6 QUEUE aaa A", "6 START aaa A1",
        "12 FINISH aaa A1", "12 DONE aaa",
        "END 12", "JOB aaa DONE 12 11 1 3", "JOB aaa.1 MERGED 6 1 0 1", "MACHINE A1 9 2", "MACHINE B1 3 2",
    ]


def test_lotsize_smoke_and_witnesses():
    smoke(["lotsize", "split", "join", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("lotsize", n_specs=10)
    assert found.get("add", 0) >= 9, found
    assert found.get("An operation of n ticks", 0) >= 7, found
