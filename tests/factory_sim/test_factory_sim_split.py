"""Splitting: the children of an S step, their names, the order in which the lots go on, the head or tail of the
queue, their priority, a move with transfer, fixtures held at a split and cancels of a job and its lots, on
hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

TWO_STATIONS = """
    RELEASE at=0 name=aaa prio=5 route=A1,S3,B1
    RELEASE at=0 name=bbb prio=5 route=B3
"""
START = [
    "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
    "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 SPLIT aaa aaa.2",
]


def split(queue="TAIL", prio="SAME", first="CHILDREN"):
    return {"queue": queue, "prio": prio, "first": first}


def test_children_first_at_the_tail():
    spec = spec_of(stations=(1, 1), features={"split": split()})
    out = run(spec, TWO_STATIONS)
    # The children go on first, in creation order, and then aaa: all three enter the tail of B's queue, where they
    # wait for bbb, which holds B1 until 3.
    assert out == START + [
        "1 QUEUE aaa.1 B", "1 QUEUE aaa.2 B", "1 QUEUE aaa B",
        "3 FINISH bbb B1", "3 DONE bbb", "3 START aaa.1 B1",
        "4 FINISH aaa.1 B1", "4 DONE aaa.1", "4 START aaa.2 B1",
        "5 FINISH aaa.2 B1", "5 DONE aaa.2", "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 2 4", "JOB bbb DONE 3 3 0", "JOB aaa.1 DONE 4 1 2", "JOB aaa.2 DONE 5 1 3",
        "MACHINE A1 1 1", "MACHINE B1 6 4",
    ]


def test_job_first_and_children_at_the_head():
    spec = spec_of(stations=(1, 1), features={"split": split(queue="HEAD", first="JOB")})
    out = run(spec, TWO_STATIONS)
    # aaa goes on first and enters the tail; then aaa.1 and aaa.2 each enter the head, so the queue of B is aaa.2,
    # aaa.1, aaa.
    assert out == START + [
        "1 QUEUE aaa B", "1 QUEUE aaa.1 B", "1 QUEUE aaa.2 B",
        "3 FINISH bbb B1", "3 DONE bbb", "3 START aaa.2 B1",
        "4 FINISH aaa.2 B1", "4 DONE aaa.2", "4 START aaa.1 B1",
        "5 FINISH aaa.1 B1", "5 DONE aaa.1", "5 START aaa B1",
        "6 FINISH aaa B1", "6 DONE aaa",
        "END 6", "JOB aaa DONE 6 2 4", "JOB bbb DONE 3 3 0", "JOB aaa.1 DONE 5 1 3", "JOB aaa.2 DONE 4 1 2",
        "MACHINE A1 1 1", "MACHINE B1 6 4",
    ]


TRANSFER = """
    RELEASE at=0 name=aaa prio=4 route=A1,S2,B2
    RELEASE at=1 name=ccc prio=4 route=B1
"""


def test_child_enters_at_once_and_gets_a_less_urgent_priority():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, urgent="LOW", transfer=1,
                   features={"split": split(prio="LOWER")})
    out = run(spec, TRANSFER)
    # A smaller number is more urgent: aaa.1 gets 4 + 1 = 5. It has not started an operation, so it enters B's queue
    # at once, while aaa waits 1 tick for its move. ccc (4) is more urgent than aaa.1 (5) and starts first; at 2
    # aaa (4) wakes into the queue and is more urgent than aaa.1. aaa.1 is created before ccc.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 B", "1 WAIT aaa MOVE", "1 RELEASE ccc",
        "1 QUEUE ccc B", "1 START ccc B1",
        "2 FINISH ccc B1", "2 DONE ccc", "2 WAKE aaa", "2 QUEUE aaa B", "2 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa", "4 START aaa.1 B1",
        "6 FINISH aaa.1 B1", "6 DONE aaa.1",
        "END 6", "JOB aaa DONE 4 3 0", "JOB aaa.1 DONE 6 2 3", "JOB ccc DONE 2 1 0",
        "MACHINE A1 1 1", "MACHINE B1 5 3",
    ]
    # With the same priority, aaa.1 (4) and ccc (4) tie, and aaa.1 is first in queue order.
    same = run(spec.with_param("split", "prio", "SAME"), TRANSFER)
    assert "1 START aaa.1 B1" in same


def test_names_count_over_all_s_steps_and_cancels_of_lots():
    spec = spec_of(stations=(1, 1, 1), features={"cancel": {"mode": "NOW"}, "split": split()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B1,S2,C1
        CANCEL at=1 name=aaa.5
        CANCEL at=3 name=aaa.2
    """)
    # aaa creates aaa.1 at its first S step and aaa.2 at its second; aaa.1 creates aaa.1.1. No job aaa.5 exists. The
    # cancel of the queued aaa.2 at 3 does not touch aaa, which goes on.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 B", "1 QUEUE aaa B", "1 CANCEL_FAILED aaa.5",
        "1 START aaa.1 B1",
        "2 FINISH aaa.1 B1", "2 SPLIT aaa.1 aaa.1.1", "2 QUEUE aaa.1.1 C", "2 QUEUE aaa.1 C", "2 START aaa B1",
        "2 START aaa.1.1 C1",
        "3 FINISH aaa B1", "3 SPLIT aaa aaa.2", "3 QUEUE aaa.2 C", "3 QUEUE aaa C", "3 FINISH aaa.1.1 C1",
        "3 DONE aaa.1.1", "3 CANCELLED aaa.2", "3 START aaa.1 C1",
        "4 FINISH aaa.1 C1", "4 DONE aaa.1", "4 START aaa C1",
        "5 FINISH aaa C1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2", "JOB aaa.1 DONE 4 2 1", "JOB aaa.1.1 DONE 3 1 0", "JOB aaa.2 CANCELLED 3 0 0",
        "MACHINE A1 1 1", "MACHINE B1 2 2", "MACHINE C1 3 3",
    ]


def test_children_hold_no_fixture():
    spec = spec_of(stations=(1, 1), features={"fixtures": {"counts": [1, 1], "handoff": "FIFO"}, "split": split()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,F1,B1,S2,A1,R1,B1
        RELEASE at=0 name=bbb prio=5 route=A3,F1,B1
    """)
    # aaa holds fixture 1 when it splits; aaa.1 holds none, so its R1 does nothing, and bbb gets the fixture only when
    # aaa returns it at 6.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 TAKE aaa 1", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH aaa B1", "2 SPLIT aaa aaa.1", "2 QUEUE aaa.1 A", "2 QUEUE aaa A",
        "4 FINISH bbb A1", "4 WAIT bbb FIXTURE", "4 START aaa.1 A1",
        "5 FINISH aaa.1 A1", "5 QUEUE aaa.1 B", "5 START aaa A1", "5 START aaa.1 B1",
        "6 FINISH aaa A1", "6 RETURN aaa 1", "6 TAKE bbb 1", "6 WAKE bbb", "6 QUEUE bbb B", "6 QUEUE aaa B",
        "6 FINISH aaa.1 B1", "6 DONE aaa.1", "6 START bbb B1",
        "7 FINISH bbb B1", "7 DONE bbb", "7 RETURN bbb 1", "7 START aaa B1",
        "8 FINISH aaa B1", "8 DONE aaa",
        "END 8", "JOB aaa DONE 8 4 4", "JOB bbb DONE 7 4 1", "JOB aaa.1 DONE 6 2 2",
        "MACHINE A1 6 4", "MACHINE B1 4 4", "FIXTURE 1 1 0", "FIXTURE 2 1 0",
    ]


def test_split_smoke_and_witnesses():
    smoke(["split", "lotsize", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("split", n_specs=10)
    assert found.get("add", 0) >= 9, found
    assert found.get("At an S step, the job", 0) + found.get("At an S step, the children", 0) >= 8, found
    assert found.get("A child that an S step creates", 0) >= 8, found
