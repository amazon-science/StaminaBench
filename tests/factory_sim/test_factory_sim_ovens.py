"""Ovens on hand-checked workloads: batches that start full or after the longest wait, bakes of the whole batch or
of each job, the urgency fill, a cancelled job in the oven, and a run that ends while a batch bakes."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def ovens(capacity, maxwait, bake="BATCH", fill="FIFO"):
    return {"capacity": capacity, "maxwait": maxwait, "bake": bake, "fill": fill}


def test_full_batch_then_a_batch_after_the_longest_wait():
    spec = spec_of(stations=(1, 1), features={"ovens": ovens(2, 3)})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,V2,B1
        RELEASE at=0 name=bbb prio=5 route=A1,V4,B1
        RELEASE at=0 name=ccc prio=5 route=A1,V1,B1
    """)
    # aaa joins the oven queue at 1 and bbb at 2; in the oven step of 2 the queue holds 2 jobs: batch 1 bakes for
    # max(2, 4) = 4 ticks, until 6, before the dispatch step starts ccc. ccc joins at 3 and waits while the oven
    # bakes. At 6 the jobs of batch 1 leave in batch order and the batch ends; ccc has waited 6 − 3 = 3 ticks, so
    # batch 2 starts with ccc alone, for 1 tick.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa OVEN", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb OVEN", "2 OVEN_START 1 2 4", "2 START ccc A1",
        "3 FINISH ccc A1", "3 WAIT ccc OVEN",
        "6 WAKE aaa", "6 QUEUE aaa B", "6 WAKE bbb", "6 QUEUE bbb B", "6 OVEN_END 1", "6 OVEN_START 2 1 1",
        "6 START aaa B1",
        "7 FINISH aaa B1", "7 DONE aaa", "7 WAKE ccc", "7 QUEUE ccc B", "7 OVEN_END 2", "7 START bbb B1",
        "8 FINISH bbb B1", "8 DONE bbb", "8 START ccc B1",
        "9 FINISH ccc B1", "9 DONE ccc",
        "END 9", "JOB aaa DONE 7 2 0", "JOB bbb DONE 8 2 2", "JOB ccc DONE 9 2 3", "MACHINE A1 3 3",
        "MACHINE B1 3 3", "OVEN 2 3 0",
    ]


def test_own_bakes_urgent_fill_and_cancel_in_the_oven():
    spec = spec_of(stations=(1,), urgent="HIGH", wake_first=False,
                   features={"ovens": ovens(2, 2, bake="OWN", fill="PRIORITY"), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=3 route=A1,V3,A1
        RELEASE at=0 name=bbb prio=7 route=A1,V1,A1
        RELEASE at=0 name=ccc prio=9 route=A1,V2,A1
        CANCEL at=5 name=aaa
    """)
    # Batch 1 starts at 2 with aaa and bbb; bbb (7) is more urgent and comes first in batch order. It bakes for 3
    # ticks, until 5, but bbb's own bake ends at 3. ccc joins the queue at 3 and waits while the oven bakes. At 5 the
    # commands step comes before the wakeups step: aaa is cancelled in the oven, the batch still ends at 5, and ccc,
    # which has waited 5 − 3 = 2 ticks, starts batch 2 alone.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa OVEN", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb OVEN", "2 OVEN_START 1 2 3", "2 START ccc A1",
        "3 FINISH ccc A1", "3 WAIT ccc OVEN", "3 WAKE bbb", "3 QUEUE bbb A", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "5 CANCELLED aaa", "5 OVEN_END 1", "5 OVEN_START 2 1 2",
        "7 WAKE ccc", "7 QUEUE ccc A", "7 OVEN_END 2", "7 START ccc A1",
        "8 FINISH ccc A1", "8 DONE ccc",
        "END 8", "JOB aaa CANCELLED 5 1 0", "JOB bbb DONE 4 2 1", "JOB ccc DONE 8 2 2", "MACHINE A1 5 5",
        "OVEN 2 3 0",
    ]


def test_run_ends_while_a_batch_bakes():
    spec = spec_of(stations=(1,), features={"ovens": ovens(2, 5, bake="OWN"), "cancel": {"mode": "NOW"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,V1,A1
        RELEASE at=0 name=bbb prio=5 route=A1,V6,A1
        CANCEL at=4 name=bbb
    """)
    # Batch 1 (aaa, bbb) starts at 2 and bakes until 8; aaa leaves at 3 and finishes at 4, and bbb is cancelled in
    # the oven at 4. At 5 every job has terminated: the run ends without an OVEN_END.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 WAIT aaa OVEN", "1 START bbb A1",
        "2 FINISH bbb A1", "2 WAIT bbb OVEN", "2 OVEN_START 1 2 6",
        "3 WAKE aaa", "3 QUEUE aaa A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 CANCELLED bbb",
        "END 5", "JOB aaa DONE 4 2 0", "JOB bbb CANCELLED 4 1 1", "MACHINE A1 3 3", "OVEN 1 2 0",
    ]


def test_ovens_smoke_and_witnesses():
    smoke(["ovens", "stores", "gather", "racks", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("ovens", n_specs=10)
    assert found.get("add", 0) >= 9, found
    assert found.get("A batch of the oven", 0) >= 6, found
    assert found.get("The jobs of a batch in the oven", 0) + found.get("Each job of a batch in the oven", 0) >= 6, \
        found
    assert found.get("The oven", 0) >= 10, found
