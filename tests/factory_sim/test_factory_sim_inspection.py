"""Inspection (the step Q) on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def inspection(every=2, retries=1, counter="FACTORY", rework="TAIL"):
    return {"every": every, "retries": retries, "counter": counter, "rework": rework}


def test_factory_counter_fails_every_second_and_scraps():
    spec = spec_of(stations=(1, 1, 1), features={"inspection": inspection()})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,Q,C1
        RELEASE at=0 name=bbb prio=5 route=B1,Q,A1
        RELEASE at=0 name=ccc prio=5 route=C1,Q,B2
    """)
    # The completion step of tick 1 handles A1, B1, C1 in machine order: aaa is inspection 1 (pass), bbb is 2 (fail,
    # its first: back to B1, tail of B's queue), ccc is 3 (pass, behind bbb at B). bbb ends B1 again at 2 and is
    # inspection 4: its second fail, more than once, so it is scrapped. ccc then starts B2 and ends it at 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc C",
        "0 START aaa A1", "0 START bbb B1", "0 START ccc C1",
        "1 FINISH aaa A1", "1 PASS aaa", "1 QUEUE aaa C", "1 FINISH bbb B1", "1 FAIL bbb", "1 QUEUE bbb B",
        "1 FINISH ccc C1", "1 PASS ccc", "1 QUEUE ccc B", "1 START bbb B1", "1 START aaa C1",
        "2 FINISH bbb B1", "2 FAIL bbb", "2 SCRAPPED bbb", "2 FINISH aaa C1", "2 DONE aaa", "2 START ccc B1",
        "4 FINISH ccc B1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0 0", "JOB bbb SCRAPPED 2 2 0 2", "JOB ccc DONE 4 3 1 0",
        "MACHINE A1 1 1", "MACHINE B1 4 3", "MACHINE C1 2 2",
    ]


def test_station_counter_and_rework_at_the_head():
    spec = spec_of(stations=(1, 1), features={"inspection": inspection(retries=2, counter="STATION", rework="HEAD")})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,Q,B1
        RELEASE at=0 name=bbb prio=5 route=B1,Q,A1
        RELEASE at=0 name=ccc prio=5 route=A1,Q,B1
        RELEASE at=0 name=ddd prio=5 route=A1
    """)
    # Each station counts its own inspections: at 1, aaa is the first of A and bbb the first of B, so both pass. At
    # 2, ccc is the second of A and fails; it goes back to A1 and, as a job that failed, enters A's queue at its head,
    # ahead of ddd and bbb, so it starts again at once. Its re-inspection is A's third and passes.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 PASS aaa", "1 QUEUE aaa B", "1 FINISH bbb B1", "1 PASS bbb", "1 QUEUE bbb A",
        "1 START ccc A1", "1 START aaa B1",
        "2 FINISH ccc A1", "2 FAIL ccc", "2 QUEUE ccc A", "2 FINISH aaa B1", "2 DONE aaa", "2 START ccc A1",
        "3 FINISH ccc A1", "3 PASS ccc", "3 QUEUE ccc B", "3 START ddd A1", "3 START ccc B1",
        "4 FINISH ddd A1", "4 DONE ddd", "4 FINISH ccc B1", "4 DONE ccc", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb",
        "END 5", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 5 2 3 0", "JOB ccc DONE 4 3 1 1", "JOB ddd DONE 4 1 3 0",
        "MACHINE A1 5 5", "MACHINE B1 3 3",
    ]


def test_rework_at_the_tail_and_a_transfer_free_return():
    spec = spec_of(stations=(1, 1), transfer=2, features={"inspection": inspection(every=3)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,Q,A1,Q,A1,Q,B1
        RELEASE at=0 name=bbb prio=5 route=A2
    """)
    # Every third inspection fails. aaa is inspected at 1 (1, pass) and 3 (2, pass); after its third A1 it is
    # inspection 3 at 6 and fails: it goes back to A, the station of its last operation, so no transfer, and enters
    # the tail of A's queue. Its fourth inspection at 7 passes, and its move to B takes 2 ticks.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 PASS aaa", "1 QUEUE aaa A", "1 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START aaa A1",
        "4 FINISH aaa A1", "4 PASS aaa", "4 QUEUE aaa A", "4 START aaa A1",
        "5 FINISH aaa A1", "5 FAIL aaa", "5 QUEUE aaa A", "5 START aaa A1",
        "6 FINISH aaa A1", "6 PASS aaa", "6 WAIT aaa MOVE",
        "8 WAKE aaa", "8 QUEUE aaa B", "8 START aaa B1",
        "9 FINISH aaa B1", "9 DONE aaa",
        "END 9", "JOB aaa DONE 9 5 2 1", "JOB bbb DONE 3 2 1 0", "MACHINE A1 6 5", "MACHINE B1 1 1",
    ]


def test_inspection_smoke_and_witnesses():
    smoke(["inspection", "fixtures", "cancel", "setups"], n_specs=20, n_workloads=15)
    found = witnessed_changes("inspection", n_specs=8)
    assert found.get("add", 0) >= 7, found

    def count(prefix):
        # The summary of a change of `every` names its new value ("Every third inspection now fails"), so its key
        # varies: sum the keys with the prefix.
        return sum(n for key, n in found.items() if key.startswith(prefix))
    # Where a failed job enters its queue only shows when the queue order matters: under FIFO, or among jobs that
    # the rule ranks equal with ties by queue order.
    for prefix, least in (("Inspections are", 6), ("A job is", 6), ("Every", 6), ("A job that failed an inspection", 3)):
        assert count(prefix) >= least, (prefix, found)
