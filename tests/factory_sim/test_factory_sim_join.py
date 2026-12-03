"""Joining: lots that wait at J, the lot that goes on and the lots that merge, joins of nested lots with the sum of
their quantities, cancels of the job or of a child, a lot that reaches J alone, a J without an open split, and the
priority of a late lot, on hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes

BASIC = """
    RELEASE at=0 name=aaa prio=5 route=A1,S2,B1,J,A1
    RELEASE at=0 name=bbb prio=5 route=B2
"""


def split(first="CHILDREN"):
    return {"queue": "TAIL", "prio": "SAME", "first": first}


def test_child_waits_and_merges_when_the_job_arrives():
    spec = spec_of(stations=(1, 1), features={"split": split(), "join": {"late": "NONE"}})
    out = run(spec, BASIC)
    # aaa.1 is ahead of aaa at B and waits at J from 3. aaa reaches J at 4: the split joins at once, aaa goes on and
    # aaa.1 merges into it.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 B", "1 QUEUE aaa B",
        "2 FINISH bbb B1", "2 DONE bbb", "2 START aaa.1 B1",
        "3 FINISH aaa.1 B1", "3 WAIT aaa.1 JOIN", "3 START aaa B1",
        "4 FINISH aaa B1", "4 MERGED aaa.1", "4 QUEUE aaa A", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2", "JOB bbb DONE 2 2 0", "JOB aaa.1 MERGED 4 1 1",
        "MACHINE A1 2 2", "MACHINE B1 4 3",
    ]


def test_job_waits_and_wakes_when_the_child_merges():
    spec = spec_of(stations=(1, 1), features={"split": split(first="JOB"), "join": {"late": "NONE"}})
    out = run(spec, BASIC)
    # aaa is ahead and waits at J from 3. aaa.1 takes J at 4 and merges at once; then aaa, which waited, wakes and
    # goes on.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb B", "0 START aaa A1", "0 START bbb B1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa B", "1 QUEUE aaa.1 B",
        "2 FINISH bbb B1", "2 DONE bbb", "2 START aaa B1",
        "3 FINISH aaa B1", "3 WAIT aaa JOIN", "3 START aaa.1 B1",
        "4 FINISH aaa.1 B1", "4 MERGED aaa.1", "4 WAKE aaa", "4 QUEUE aaa A", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 1", "JOB bbb DONE 2 2 0", "JOB aaa.1 MERGED 4 1 2",
        "MACHINE A1 2 2", "MACHINE B1 4 3",
    ]


def test_nested_lots_join_their_own_split_first_and_sum_their_quantities():
    spec = spec_of(stations=(3, 3, 3), features={"lotsize": {"mode": "ADD"}, "split": split(),
                                                 "join": {"late": "NONE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B1,S3,C1,J,A1,J,B1
    """)
    # Every quantity starts at 1 (floor(1 / n) = 0 gives 1). aaa splits off aaa.1 at 1; at 2 aaa.1 splits off
    # aaa.1.1 and aaa.1.2, and aaa splits off aaa.2 and aaa.3 (its count goes on from 1). The first J of each lot is
    # for its last split: aaa.1 joins its own lots at 3 (1 + 1 + 1 = 3, so A1 takes 1 + 3 - 1 = 3 ticks) and aaa its
    # own at 4. At the second J, aaa.1 waits for aaa, which arrives at 7: 3 + 3 = 6 is more than 4, so aaa gets 4, and
    # B1 takes 4 ticks.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 B", "1 QUEUE aaa B", "1 START aaa.1 B1",
        "1 START aaa B2",
        "2 FINISH aaa.1 B1", "2 SPLIT aaa.1 aaa.1.1", "2 SPLIT aaa.1 aaa.1.2", "2 QUEUE aaa.1.1 C",
        "2 QUEUE aaa.1.2 C", "2 QUEUE aaa.1 C", "2 FINISH aaa B2", "2 SPLIT aaa aaa.2", "2 SPLIT aaa aaa.3",
        "2 QUEUE aaa.2 C", "2 QUEUE aaa.3 C", "2 QUEUE aaa C", "2 START aaa.1.1 C1", "2 START aaa.1.2 C2",
        "2 START aaa.1 C3",
        "3 FINISH aaa.1.1 C1", "3 WAIT aaa.1.1 JOIN", "3 FINISH aaa.1.2 C2", "3 WAIT aaa.1.2 JOIN",
        "3 FINISH aaa.1 C3", "3 MERGED aaa.1.1", "3 MERGED aaa.1.2", "3 QUEUE aaa.1 A", "3 START aaa.1 A1",
        "3 START aaa.2 C1", "3 START aaa.3 C2", "3 START aaa C3",
        "4 FINISH aaa.2 C1", "4 WAIT aaa.2 JOIN", "4 FINISH aaa.3 C2", "4 WAIT aaa.3 JOIN", "4 FINISH aaa C3",
        "4 MERGED aaa.2", "4 MERGED aaa.3", "4 QUEUE aaa A", "4 START aaa A2",
        "6 FINISH aaa.1 A1", "6 WAIT aaa.1 JOIN",
        "7 FINISH aaa A2", "7 MERGED aaa.1", "7 QUEUE aaa B", "7 START aaa B1",
        "11 FINISH aaa B1", "11 DONE aaa",
        "END 11", "JOB aaa DONE 11 10 1 4", "JOB aaa.1 MERGED 7 5 0 3", "JOB aaa.1.1 MERGED 3 1 0 1",
        "JOB aaa.1.2 MERGED 3 1 0 1", "JOB aaa.2 MERGED 4 1 1 1", "JOB aaa.3 MERGED 4 1 1 1",
        "MACHINE A1 4 2", "MACHINE A2 3 1", "MACHINE A3 0 0", "MACHINE B1 5 2", "MACHINE B2 1 1",
        "MACHINE B3 0 0", "MACHINE C1 2 2", "MACHINE C2 2 2", "MACHINE C3 2 2",
    ]


def test_cancels_of_a_child_and_of_the_job_while_lots_wait():
    spec = spec_of(stations=(1, 1), features={"cancel": {"mode": "NOW"}, "split": split(),
                                              "join": {"late": "NONE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S3,B2,J,A1
        CANCEL at=3 name=aaa.2
        CANCEL at=4 name=aaa
    """)
    # aaa.1 waits at J from 3. The cancel of the queued aaa.2 leaves aaa, still queued, to wait for. When aaa is
    # cancelled on B1 at 4, its clean-up finds that every lot left, aaa.1, waits at J: the split joins, and aaa.1, the
    # first child left, goes on without a merge.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 SPLIT aaa aaa.2", "1 QUEUE aaa.1 B", "1 QUEUE aaa.2 B",
        "1 QUEUE aaa B", "1 START aaa.1 B1",
        "3 FINISH aaa.1 B1", "3 WAIT aaa.1 JOIN", "3 CANCELLED aaa.2", "3 START aaa B1",
        "4 CANCELLED aaa", "4 WAKE aaa.1", "4 QUEUE aaa.1 A", "4 START aaa.1 A1",
        "5 FINISH aaa.1 A1", "5 DONE aaa.1",
        "END 5", "JOB aaa CANCELLED 4 2 2", "JOB aaa.1 DONE 5 3 0", "JOB aaa.2 CANCELLED 3 0 2",
        "MACHINE A1 2 2", "MACHINE B1 3 2",
    ]


def test_lot_alone_at_j_and_j_without_a_split():
    spec = spec_of(stations=(1, 1, 1), features={"cancel": {"mode": "NOW"}, "split": split(),
                                                 "join": {"late": "NONE"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A1,S2,B1,J,A1
        RELEASE at=0 name=bbb prio=5 route=C1,J,C1
        CANCEL at=1 name=aaa.1
    """)
    # aaa reaches J at 2 when its only other lot is cancelled: the split joins at once without a wait. bbb has no
    # open split, so its J does nothing.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb C", "0 START aaa A1", "0 START bbb C1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 B", "1 QUEUE aaa B", "1 FINISH bbb C1",
        "1 QUEUE bbb C", "1 CANCELLED aaa.1", "1 START aaa B1", "1 START bbb C1",
        "2 FINISH aaa B1", "2 QUEUE aaa A", "2 FINISH bbb C1", "2 DONE bbb", "2 START aaa A1",
        "3 FINISH aaa A1", "3 DONE aaa",
        "END 3", "JOB aaa DONE 3 3 0", "JOB bbb DONE 2 2 0", "JOB aaa.1 CANCELLED 1 0 0",
        "MACHINE A1 2 2", "MACHINE B1 1 1", "MACHINE C1 2 2",
    ]


LATE = """
    RELEASE at=0 name=aaa prio=2 route=A1,S2,B1,C1,J,A1
    RELEASE at=2 name=ddd prio=5 route=B4
"""


def test_late_lot_gets_the_most_urgent_priority_and_preempts():
    spec = spec_of(stations=(1, 1, 1), rule="PRIORITY", preempt=True, resume=True,
                   features={"split": split(), "join": {"late": "TOP"}})
    out = run(spec, LATE)
    # aaa.1 runs ahead and waits at J from 3, while aaa (2) is queued at B behind ddd (5). From then on aaa is late,
    # with the effective priority 9, and preempts ddd, which keeps its progress (3 ticks left).
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 START aaa A1",
        "1 FINISH aaa A1", "1 SPLIT aaa aaa.1", "1 QUEUE aaa.1 B", "1 QUEUE aaa B", "1 START aaa.1 B1",
        "2 FINISH aaa.1 B1", "2 QUEUE aaa.1 C", "2 RELEASE ddd", "2 QUEUE ddd B", "2 START ddd B1",
        "2 START aaa.1 C1",
        "3 FINISH aaa.1 C1", "3 WAIT aaa.1 JOIN", "3 PREEMPT ddd B1", "3 QUEUE ddd B", "3 START aaa B1",
        "4 FINISH aaa B1", "4 QUEUE aaa C", "4 START ddd B1", "4 START aaa C1",
        "5 FINISH aaa C1", "5 MERGED aaa.1", "5 QUEUE aaa A", "5 START aaa A1",
        "6 FINISH aaa A1", "6 DONE aaa",
        "7 FINISH ddd B1", "7 DONE ddd",
        "END 7", "JOB aaa DONE 6 4 2", "JOB aaa.1 MERGED 5 2 0", "JOB ddd DONE 7 4 1",
        "MACHINE A1 2 2", "MACHINE B1 6 4", "MACHINE C1 2 2",
    ]
    # Raised by 1 level, aaa (3) is still less urgent than ddd (5), and without the rule it stays at 2: no preemption.
    for late in ("RAISE", "NONE"):
        assert not any("PREEMPT" in line for line in run(spec.with_param("join", "late", late), LATE))


def test_join_smoke_and_witnesses():
    smoke(["join", "lotsize", "fixtures", "cancel", "setups"], n_specs=10, n_workloads=10)
    found = witnessed_changes("join", n_specs=10)
    assert found.get("add", 0) >= 9, found
    assert found.get("A lot that other lots wait for at a J step", 0) >= 4, found
