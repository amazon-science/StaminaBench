"""The work rules MWKR and LWKR on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_mwkr_counts_later_operations_and_skips_cures():
    spec = spec_of(stations=(1, 1, 1), rule="MWKR", features={"workrules": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,B1
        RELEASE at=0 name=bbb prio=5 route=A1,W2,C3
        RELEASE at=0 name=ccc prio=5 route=A2
        RELEASE at=0 name=ddd prio=5 route=A1,B1,C1
    """)
    # Work remaining at 0 in the queue of A: aaa 1 + 1 = 2, bbb 1 + 3 = 4 (W2 adds nothing), ccc 2, ddd 1 + 1 + 1 = 3:
    # bbb starts, then ddd at 1. At 2, aaa and ccc both have 2 and keep their queue order: aaa starts. At 3, the
    # queue of C holds ddd (1 left, no later operation: 1) and bbb, which woke after its cure (3): bbb starts first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 RELEASE ddd", "0 QUEUE ddd A", "0 START bbb A1",
        "1 FINISH bbb A1", "1 WAIT bbb CURE", "1 START ddd A1",
        "2 FINISH ddd A1", "2 QUEUE ddd B", "2 START aaa A1", "2 START ddd B1",
        "3 FINISH aaa A1", "3 QUEUE aaa B", "3 FINISH ddd B1", "3 QUEUE ddd C", "3 WAKE bbb", "3 QUEUE bbb C",
        "3 START ccc A1", "3 START aaa B1", "3 START bbb C1",
        "4 FINISH aaa B1", "4 DONE aaa",
        "5 FINISH ccc A1", "5 DONE ccc",
        "6 FINISH bbb C1", "6 DONE bbb", "6 START ddd C1",
        "7 FINISH ddd C1", "7 DONE ddd",
        "END 7", "JOB aaa DONE 4 2 2", "JOB bbb DONE 6 4 0", "JOB ccc DONE 5 2 3", "JOB ddd DONE 7 3 4",
        "MACHINE A1 5 4", "MACHINE B1 2 2", "MACHINE C1 4 2",
    ]


def test_lwkr_counts_later_operations_for_the_quantity():
    spec = spec_of(stations=(1, 1), rule="LWKR", features={"lotsize": {"mode": "MUL"}, "workrules": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1
        RELEASE at=0 name=bbb prio=5 route=A1,B2 qty=2
        RELEASE at=0 name=ccc prio=5 route=A3,B2
    """)
    # With n × q ticks, bbb has 1 × 2 = 2 ticks left and its later B2 counts 2 × 2 = 4: work remaining 6. ccc has
    # 3 + 2 = 5 and aaa 1. LWKR starts aaa at 0, then ccc (5) before bbb (6) at 1. Counting B2 as 2 ticks would have
    # given bbb 4 and started it first.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 DONE aaa", "1 START ccc A1",
        "4 FINISH ccc A1", "4 QUEUE ccc B", "4 START bbb A1", "4 START ccc B1",
        "6 FINISH bbb A1", "6 QUEUE bbb B", "6 FINISH ccc B1", "6 DONE ccc", "6 START bbb B1",
        "10 FINISH bbb B1", "10 DONE bbb",
        "END 10", "JOB aaa DONE 1 1 0 1", "JOB bbb DONE 10 6 4 2", "JOB ccc DONE 6 5 1 1",
        "MACHINE A1 6 3", "MACHINE B1 6 2",
    ]


def test_lwkr_ties_by_creation():
    spec = spec_of(stations=(1, 1), rule="LWKR", ties="CREATION", features={"workrules": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=B2,A2
        RELEASE at=0 name=bbb prio=5 route=A2
        RELEASE at=1 name=ccc prio=5 route=A2
    """)
    # bbb holds A1 until 2. At 2, the queue of A holds ccc (queued at 1) and aaa (queued at 2), both with work
    # remaining 2: aaa was created first and starts first, whatever the queue order.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa B", "0 RELEASE bbb", "0 QUEUE bbb A", "0 START bbb A1", "0 START aaa B1",
        "1 RELEASE ccc", "1 QUEUE ccc A",
        "2 FINISH bbb A1", "2 DONE bbb", "2 FINISH aaa B1", "2 QUEUE aaa A", "2 START aaa A1",
        "4 FINISH aaa A1", "4 DONE aaa", "4 START ccc A1",
        "6 FINISH ccc A1", "6 DONE ccc",
        "END 6", "JOB aaa DONE 4 4 0", "JOB bbb DONE 2 2 0", "JOB ccc DONE 6 2 3",
        "MACHINE A1 6 3", "MACHINE B1 2 1",
    ]


def test_lwkr_after_a_failed_inspection():
    spec = spec_of(stations=(1, 1), rule="LWKR", features={
        "inspection": {"every": 2, "retries": 1, "counter": "FACTORY", "rework": "TAIL"}, "workrules": {}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,Q,B1
        RELEASE at=0 name=bbb prio=5 route=A1,Q,B2
        RELEASE at=0 name=ccc prio=5 route=A4
    """)
    # Work remaining at 0: aaa 2, bbb 3, ccc 4. The second inspection of the factory, bbb's at 2, fails: bbb is at
    # the step A1 again, and its later operations are those after that step, so its work remaining is 1 + 2 = 3 (the
    # Q step adds nothing): it starts before ccc (4), although it entered the queue behind it.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
        "0 START aaa A1",
        "1 FINISH aaa A1", "1 PASS aaa", "1 QUEUE aaa B", "1 START bbb A1", "1 START aaa B1",
        "2 FINISH bbb A1", "2 FAIL bbb", "2 QUEUE bbb A", "2 FINISH aaa B1", "2 DONE aaa", "2 START bbb A1",
        "3 FINISH bbb A1", "3 PASS bbb", "3 QUEUE bbb B", "3 START ccc A1", "3 START bbb B1",
        "5 FINISH bbb B1", "5 DONE bbb",
        "7 FINISH ccc A1", "7 DONE ccc",
        "END 7", "JOB aaa DONE 2 2 0 0", "JOB bbb DONE 5 4 1 1", "JOB ccc DONE 7 4 3 0",
        "MACHINE A1 7 4", "MACHINE B1 3 2",
    ]


def test_workrules_smoke_and_witnesses():
    smoke(["workrules"], n_specs=10, n_workloads=10)
    smoke(["workrules", "lotsize", "alternates", "inspection", "split", "reroute", "hold"], n_specs=10, n_workloads=10)
    found = witnessed_changes("workrules", n_specs=8)
    assert found.get("add", 0) >= 7, found
