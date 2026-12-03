"""Progress: the progress of a job by its FINISH events (OPERATIONS) or by the stations of these events (STATIONS),
the progress of the lots of a split, and outsourced operations, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def progress(per, cap, count):
    return {"progress": {"per": per, "cap": cap, "count": count}}


def test_a_job_that_ended_an_operation_is_more_urgent():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=progress(1, 2, "OPERATIONS"))
    out = run(spec, """
        RELEASE at=0 name=aaa prio=4 route=A1,B1
        RELEASE at=0 name=bbb prio=4 route=B2
        RELEASE at=0 name=ccc prio=4 route=B1
    """)
    # At 0, bbb and ccc are equally urgent and bbb, first in the queue, starts. aaa ends A1 at 1 and has the progress
    # 1, so 4 + 1 = 5 at B: at 2 it starts before ccc (4), although ccc entered the queue first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 QUEUE aaa B",
        "2 FINISH bbb B1", "2 DONE bbb", "2 START aaa B1",
        "3 FINISH aaa B1", "3 DONE aaa", "3 START ccc B1",
        "4 FINISH ccc B1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 3 2 1", "JOB bbb DONE 2 2 0", "JOB ccc DONE 4 1 3", "MACHINE A1 1 1",
        "MACHINE B1 4 3",
    ]


REVISIT = """
    RELEASE at=0 name=aaa prio=4 route=A1,A1,B1
    RELEASE at=0 name=bbb prio=4 route=B3
    RELEASE at=0 name=ccc prio=4 route=B1
"""


def test_operations_and_stations_count_a_revisit_differently():
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=progress(2, 2, "OPERATIONS"))
    # aaa ends two operations at A, at 1 and 2. With OPERATIONS its progress is 2 at 3, so 4 + ⌊2 / 2⌋ = 5, and it
    # starts at B before ccc (4).
    assert run(spec, REVISIT) == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 QUEUE aaa A", "1 START aaa A1",
        "2 FINISH aaa A1", "2 QUEUE aaa B",
        "3 FINISH bbb B1", "3 DONE bbb", "3 START aaa B1",
        "4 FINISH aaa B1", "4 DONE aaa", "4 START ccc B1",
        "5 FINISH ccc B1", "5 DONE ccc",
        "END 5", "JOB aaa DONE 4 3 1", "JOB bbb DONE 3 3 0", "JOB ccc DONE 5 1 4", "MACHINE A1 2 2",
        "MACHINE B1 5 3",
    ]
    # With STATIONS, both operations are at A: its progress is 1, ⌊1 / 2⌋ = 0, so aaa (4) and ccc (4) keep their
    # queue order and ccc starts first.
    stations = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=progress(2, 2, "STATIONS"))
    assert run(stations, REVISIT)[13:] == [
        "3 FINISH bbb B1", "3 DONE bbb", "3 START ccc B1",
        "4 FINISH ccc B1", "4 DONE ccc", "4 START aaa B1",
        "5 FINISH aaa B1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2", "JOB bbb DONE 3 3 0", "JOB ccc DONE 4 1 3", "MACHINE A1 2 2",
        "MACHINE B1 5 3",
    ]


def test_a_child_starts_with_the_progress_of_its_job():
    features = {"split": {"first": "JOB", "prio": "SAME", "queue": "TAIL"}, **progress(1, 3, "OPERATIONS")}
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=features)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=4 route=A1,S2,B1
        RELEASE at=0 name=bbb prio=4 route=B2
        RELEASE at=0 name=ccc prio=5 route=B1
    """)
    # aaa ends A1 at 1 (progress 1) and splits: aaa.1 starts with the progress 1. At B, aaa and aaa.1 have 4 + 1 = 5
    # and bbb 4: aaa starts at 1, then aaa.1 at 2 before bbb, which entered the queue first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc B",
        "0 START aaa A1", "0 START ccc B1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa B", "1 QUEUE aaa.1 B", "1 FINISH ccc B1", "1 DONE ccc",
        "1 START aaa B1",
        "2 FINISH aaa B1", "2 DONE aaa", "2 START aaa.1 B1",
        "3 FINISH aaa.1 B1", "3 DONE aaa.1", "3 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 2 2 0", "JOB bbb DONE 5 2 3", "JOB ccc DONE 1 1 0", "JOB aaa.1 DONE 3 1 1",
        "MACHINE A1 1 1", "MACHINE B1 5 4",
    ]


def test_an_outsourced_operation_does_not_count():
    features = {"outsourcing": {"limit": 2, "extra": 1, "pick": "ARRIVING"}, **progress(1, 3, "OPERATIONS")}
    spec = spec_of(stations=(1, 1), rule="PRIORITY", preempt=False, features=features)
    out = run(spec, """
        RELEASE at=0 name=aaa prio=9 route=A3
        RELEASE at=0 name=bbb prio=9 route=A1
        RELEASE at=0 name=ccc prio=5 route=A1,B1
        RELEASE at=0 name=ddd prio=5 route=B4
        RELEASE at=0 name=eee prio=5 route=B1
    """)
    # ccc finds two jobs in the queue of A and is outsourced for 1 + 1 ticks, until 2, without a FINISH: its progress
    # stays 0 and at B it has 5, as eee, which entered the queue of B first and starts first at 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc",
        "0 OUTSOURCE ccc A", "0 WAIT ccc OUTSOURCED", "0 RELEASE ddd", "0 QUEUE ddd B", "0 RELEASE eee",
        "0 QUEUE eee B", "0 START aaa A1", "0 START ddd B1",
        "2 WAKE ccc", "2 QUEUE ccc B",
        "3 FINISH aaa A1", "3 DONE aaa", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb", "4 FINISH ddd B1", "4 DONE ddd", "4 START eee B1",
        "5 FINISH eee B1", "5 DONE eee", "5 START ccc B1",
        "6 FINISH ccc B1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 3 3 0 0", "JOB bbb DONE 4 1 3 0", "JOB ccc DONE 6 1 3 1", "JOB ddd DONE 4 4 0 0",
        "JOB eee DONE 5 1 4 0", "MACHINE A1 4 2", "MACHINE B1 6 3",
    ]


def test_progress_smoke_and_witnesses():
    smoke(["progress"], n_specs=8, n_workloads=10)
    smoke(["progress", "split", "join", "inspection", "replace", "outsourcing", "alternates", "reroute"], n_specs=8,
          n_workloads=10, seed=3)
    # Progress only changes the urgency of jobs, which the core reads under the rule PRIORITY alone.
    found = witnessed_changes("progress", n_specs=10)
    assert found.get("add", 0) >= 4, found
    assert found.get("The progress of a job is", 0) >= 3, found
