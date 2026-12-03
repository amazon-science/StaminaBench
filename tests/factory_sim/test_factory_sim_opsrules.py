"""The operation-count rules FOPNR and MOPNR on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_fopnr_ties_by_creation():
    spec = spec_of(stations=(1, 1), rule="FOPNR", ties="CREATION", features={"opsrules": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B2,A1
        RELEASE at=0 name=bbb prio=5 route=A2,B1
        RELEASE at=0 name=ddd prio=5 route=A1,B1,A1
        RELEASE at=1 name=ccc prio=5 route=A1
    """)
    # At 0 the queue of A holds bbb (2 operations remaining) and ddd (3): bbb starts. At 2 it holds ddd (3), ccc (1,
    # queued at 1) and aaa (1, queued at 2): aaa and ccc rank equal and aaa was created first, so aaa starts, then
    # ccc at 3 and ddd at 4.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ddd", "0 QUEUE ddd A",
        "0 START bbb A1", "0 START aaa B1",
        "1 RELEASE ccc", "1 QUEUE ccc A",
        "2 FINISH bbb A1", "2 QUEUE bbb B", "2 FINISH aaa B1", "2 QUEUE aaa A", "2 START aaa A1", "2 START bbb B1",
        "3 FINISH aaa A1", "3 DONE aaa", "3 FINISH bbb B1", "3 DONE bbb", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START ddd A1",
        "5 FINISH ddd A1", "5 QUEUE ddd B", "5 START ddd B1",
        "6 FINISH ddd B1", "6 QUEUE ddd A", "6 START ddd A1",
        "7 FINISH ddd A1", "7 DONE ddd",
        "END 7", "JOB aaa DONE 3 3 0", "JOB bbb DONE 3 3 0", "JOB ddd DONE 7 3 4", "JOB ccc DONE 4 1 2",
        "MACHINE A1 6 5", "MACHINE B1 4 3",
    ]


def test_mopnr_counts_operations_only_and_keeps_queue_order():
    spec = spec_of(stations=(1,), rule="MOPNR", features={"opsrules": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A1,A1,A1
        RELEASE at=0 name=ccc prio=5 route=A1,W1,A1
    """)
    # At 0: aaa 1, bbb 3, ccc 2 operations remaining (W1 does not count): bbb starts. At 1, bbb is back in the queue
    # with 2, behind ccc with 2: they keep their queue order, so ccc starts. At 3, bbb (back again) and ccc (woke
    # after its cure) have 1, as aaa: queue order aaa, bbb, ccc.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START bbb A1",
        "1 FINISH bbb A1", "1 QUEUE bbb A", "1 START ccc A1",
        "2 FINISH ccc A1", "2 WAIT ccc CURE", "2 START bbb A1",
        "3 FINISH bbb A1", "3 QUEUE bbb A", "3 WAKE ccc", "3 QUEUE ccc A", "3 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START bbb A1",
        "5 FINISH bbb A1", "5 DONE bbb", "5 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 4 1 3", "JOB bbb DONE 5 3 2", "JOB ccc DONE 6 2 3", "MACHINE A1 6 6",
    ]


def test_opsrules_smoke_and_witnesses():
    smoke(["opsrules"], n_specs=10, n_workloads=10)
    smoke(["opsrules", "inspection", "split", "join", "reroute", "hold"], n_specs=10, n_workloads=10)
    found = witnessed_changes("opsrules", n_specs=8)
    assert found.get("add", 0) >= 7, found
