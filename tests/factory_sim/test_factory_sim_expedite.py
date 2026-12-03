"""Expedite: EXPEDITE on queued, busy, not yet created, unknown and terminated jobs, preemption in the dispatch step
of the same tick, the move to the head of the queue, and the RAISE check under both urgency directions, on
hand-checked workloads."""

from factory_sim_helpers import run, smoke, spec_of, witnessed_changes


def test_expedited_jobs_preempt_and_are_preempted_in_the_same_tick():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=True, urgent="LOW", preempted_to="TAIL",
                   features={"expedite": {"head": True, "allow": "ANY"}})
    out = run(spec, """
        RELEASE at=0 name=aaa prio=5 route=A3
        RELEASE at=0 name=bbb prio=6 route=A1
        EXPEDITE at=0 name=zzz prio=3
        EXPEDITE at=1 name=bbb prio=2
        EXPEDITE at=1 name=ccc prio=1
        RELEASE at=1 name=ccc prio=7 route=A1
        EXPEDITE at=3 name=bbb prio=1
        EXPEDITE at=3 name=aaa prio=9
    """)
    # A smaller number is more urgent. zzz never exists; ccc does not exist yet when its EXPEDITE comes, one line
    # before its RELEASE; bbb has terminated at 3. At 1 the queued bbb becomes 2, more urgent than aaa (5) on A1, and
    # preempts it in the dispatch step of the same tick. At 3 aaa, on A1, becomes 9, less urgent than the queued ccc
    # (7), which preempts it at once; aaa keeps its last tick left.
    assert out == [
        "0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 EXPEDITE_FAILED zzz",
        "0 START aaa A1",
        "1 EXPEDITED bbb 2", "1 EXPEDITE_FAILED ccc", "1 RELEASE ccc", "1 QUEUE ccc A", "1 PREEMPT aaa A1",
        "1 QUEUE aaa A", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "3 EXPEDITE_FAILED bbb", "3 EXPEDITED aaa 9", "3 PREEMPT aaa A1", "3 QUEUE aaa A", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc", "4 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB aaa DONE 5 3 2", "JOB bbb DONE 2 1 1", "JOB ccc DONE 4 1 2", "MACHINE A1 5 5",
    ]


FIFO = """
    RELEASE at=0 name=aaa prio=5 route=A2
    RELEASE at=0 name=bbb prio=5 route=A1
    RELEASE at=0 name=ccc prio=5 route=A1
    EXPEDITE at=1 name=bbb prio=5
    EXPEDITE at=1 name=ccc prio=6
    EXPEDITE at=1 name=aaa prio=9
"""
FIFO_START = ["0 RELEASE aaa", "0 QUEUE aaa A", "0 RELEASE bbb", "0 QUEUE bbb A", "0 RELEASE ccc", "0 QUEUE ccc A",
              "0 START aaa A1"]


def test_raise_only_moves_to_the_head_with_a_larger_number_more_urgent():
    spec = spec_of(stations=(1,), rule="FIFO", urgent="HIGH", features={"expedite": {"head": True, "allow": "RAISE"}})
    # bbb's 5 is not more urgent than its 5 and fails; ccc's 6 is more urgent than 5, so ccc moves to the head of
    # the queue, before bbb, and starts first under FIFO; aaa, on A1, becomes 9 and stays on its machine.
    assert run(spec, FIFO) == FIFO_START + [
        "1 EXPEDITE_FAILED bbb", "1 EXPEDITED ccc 6", "1 EXPEDITED aaa 9",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START ccc A1",
        "3 FINISH ccc A1", "3 DONE ccc", "3 START bbb A1",
        "4 FINISH bbb A1", "4 DONE bbb",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 4 1 3", "JOB ccc DONE 3 1 2", "MACHINE A1 4 3",
    ]
    # Without the move to the head, ccc keeps its place behind bbb.
    keep = spec_of(stations=(1,), rule="FIFO", urgent="HIGH", features={"expedite": {"head": False, "allow": "RAISE"}})
    assert run(keep, FIFO) == FIFO_START + [
        "1 EXPEDITE_FAILED bbb", "1 EXPEDITED ccc 6", "1 EXPEDITED aaa 9",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 1 2", "JOB ccc DONE 4 1 3", "MACHINE A1 4 3",
    ]


def test_raise_only_with_a_smaller_number_more_urgent():
    spec = spec_of(stations=(1,), rule="FIFO", urgent="LOW", features={"expedite": {"head": True, "allow": "RAISE"}})
    # A smaller number is more urgent: 5 is as urgent as 5, and 6 and 9 are less urgent than 5, so every command
    # fails and the queue keeps its order.
    assert run(spec, FIFO) == FIFO_START + [
        "1 EXPEDITE_FAILED bbb", "1 EXPEDITE_FAILED ccc", "1 EXPEDITE_FAILED aaa",
        "2 FINISH aaa A1", "2 DONE aaa", "2 START bbb A1",
        "3 FINISH bbb A1", "3 DONE bbb", "3 START ccc A1",
        "4 FINISH ccc A1", "4 DONE ccc",
        "END 4", "JOB aaa DONE 2 2 0", "JOB bbb DONE 3 1 2", "JOB ccc DONE 4 1 3", "MACHINE A1 4 3",
    ]


def test_raise_compares_with_the_effective_priority_of_a_promoted_job():
    spec = spec_of(stations=(1,), rule="PRIORITY", preempt=False, urgent="HIGH", features={
        "expedite": {"head": False, "allow": "RAISE"}, "promote": {"scope": "START", "mode": "SET"}})
    out = run(spec, """
        RELEASE at=0 name=bbb prio=6 route=A1,P8,A1
        RELEASE at=1 name=aaa prio=7 route=A3
        EXPEDITE at=1 name=bbb prio=7
        EXPEDITE at=1 name=bbb prio=9
    """)
    # bbb ends A1 at 1, takes P8 in the completion step and is promoted to 8 until it starts again. Its EXPEDITE to
    # 7 is more urgent than its priority 6 but not than its effective 8, and fails; 9 is, and its priority becomes 9.
    # While promoted (SET) its effective priority stays 8, still more urgent than aaa's 7, so bbb starts first.
    assert out == [
        "0 RELEASE bbb", "0 QUEUE bbb A", "0 START bbb A1",
        "1 FINISH bbb A1", "1 PROMOTED bbb 8", "1 QUEUE bbb A", "1 RELEASE aaa", "1 QUEUE aaa A",
        "1 EXPEDITE_FAILED bbb", "1 EXPEDITED bbb 9", "1 START bbb A1",
        "2 FINISH bbb A1", "2 DONE bbb", "2 START aaa A1",
        "5 FINISH aaa A1", "5 DONE aaa",
        "END 5", "JOB bbb DONE 2 2 0", "JOB aaa DONE 5 3 1", "MACHINE A1 5 3",
    ]


def test_expedite_smoke_and_witnesses():
    smoke(["expedite", "hold", "promote", "recall", "cancel", "fixtures"], n_specs=12, n_workloads=12, seed=2)
    found = witnessed_changes("expedite", n_specs=10)
    assert found.get("add", 0) >= 8, found
    assert found.get("An EXPEDITE command", 0) >= 7, found
    assert found.get("A queued job that an EXPEDITE command names", 0) >= 1, found
